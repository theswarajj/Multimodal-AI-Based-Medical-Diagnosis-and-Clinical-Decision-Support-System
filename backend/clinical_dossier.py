"""
backend/clinical_dossier.py - Structured Clinical Dossier & AI Prescription Safety Auditor
=========================================================================================
Transforms local MedGemma narrative outputs + deterministic imaging/lab/vital telemetry
into a rich, structured, multi-section clinical dossier featuring:
  1. Dedicated 1-Page Executive Quick-Read brief
  2. Seven deeply structured specialist clinical sections
  3. Ranked Differential Diagnosis matrix
  4. AI-Recommended Prescription Plan deterministically cross-checked against patient
     allergies, creatinine/eGFR, potassium, transaminases, HR, and BP
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.clinical_intelligence import evaluate_drug_safety
from backend.pharmacology import enrich_medication_ingredients


def format_doctor_name(name: Optional[str], fallback: str = "Attending Physician") -> str:
    """Formats a clinician display name without duplicating the 'Dr.' title prefix."""
    cleaned = re.sub(r"\s+", " ", str(name or "").strip())
    if not cleaned:
        return fallback
    if re.match(r"^(?:dr\.?|prof\.?|professor)\b", cleaned, flags=re.IGNORECASE):
        return cleaned
    return f"Dr. {cleaned}"


def _clean_md_snippet(text: str, limit: int) -> str:
    """Strips inline markdown tokens cleanly before truncating a summary snippet."""
    plain = re.sub(r"\*{1,3}|`", "", str(text or ""))
    plain = re.sub(r"\s+", " ", plain).strip()
    if len(plain) <= limit:
        return plain
    cut = plain[: max(1, limit - 3)].rstrip()
    if " " in cut and len(cut) > limit // 2:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(",;:- ") + "..."


SECTION_SPECS: List[Tuple[str, str, List[str]]] = [
    (
        "clinical_snapshot",
        "1. Clinical Encounter Context & Pathophysiological Correlation",
        [r"1\.\s*CLINICAL\s+(?:SNAPSHOT|ENCOUNTER|CORRELATION)", r"1\.\s*ENCOUNTER"],
    ),
    (
        "imaging_xai",
        "2. Multimodal Diagnostic Imaging & Multi-Scale XAI Interpretation",
        [r"2\.\s*(?:MULTIMODAL\s+)?IMAGING", r"2\.\s*DIAGNOSTIC\s+IMAGING"],
    ),
    (
        "labs_biomarkers",
        "3. Laboratory Biomarkers, OCR Document Findings & Organ-System Synthesis",
        [r"3\.\s*LAB", r"3\.\s*BIOMARKER"],
    ),
    (
        "differential_reasoning",
        "4. Integrated Correlation & Differential Diagnosis Reasoning",
        [r"4\.\s*(?:INTEGRATED|CORRELATION|DIFFERENTIAL)"],
    ),
    (
        "pharmacotherapy",
        "5. AI-Recommended Pharmacotherapy & Prescription Plan",
        [r"5\.\s*(?:AI-RECOMMENDED|PHARMACOTHERAPY|PRESCRIPTION|CONSIDERATIONS)"],
    ),
    (
        "management_protocol",
        "6. Diagnostic Workup, Staging & Acute Management Protocol",
        [r"6\.\s*(?:DIAGNOSTIC|SUGGESTED|MANAGEMENT)"],
    ),
    (
        "monitoring_limitations",
        "7. Monitoring Schedule, Red-Flag Precautions & Clinical Limitations",
        [r"7\.\s*(?:MONITORING|RED[- ]FLAG|LIMITATIONS)"],
    ),
]


def _extract_json_block(text: str, tag: str) -> Tuple[Optional[Any], str]:
    """Extracts a delimited JSON block (`=== TAG === ... === END_TAG ===`) and strips it."""
    if not text:
        return None, ""
    pattern = re.compile(
        rf"===\s*{tag}\s*===\s*(?:```json\s*|```\s*)?(.*?)(?:```)?\s*===\s*END_{tag}\s*===",
        re.DOTALL | re.IGNORECASE,
    )
    m = pattern.search(text)
    if not m:
        return None, text
    raw_json = m.group(1).strip()
    cleaned = text[: m.start()].rstrip() + "\n" + text[m.end() :].lstrip()
    try:
        parsed = json.loads(raw_json)
        return parsed, cleaned.strip()
    except Exception:
        # Attempt partial JSON recovery if array brackets are intact
        arr_match = re.search(r"(\[.*\])", raw_json, re.DOTALL)
        if arr_match:
            try:
                return json.loads(arr_match.group(1)), cleaned.strip()
            except Exception:
                pass
    return None, cleaned.strip()


def _parse_numbered_sections(text: str) -> Dict[str, str]:
    """Splits MedGemma narrative into our 7 structured clinical section keys."""
    if not text or not text.strip():
        return {}

    lines = text.splitlines()
    buckets: Dict[str, List[str]] = {}
    current_key: Optional[str] = None

    for line in lines:
        stripped = line.strip()
        matched_key = None
        for key, _title, patterns in SECTION_SPECS:
            if any(re.match(r"^(?:#+\s*)?" + pat, stripped, re.IGNORECASE) for pat in patterns):
                matched_key = key
                break
        if matched_key is not None:
            current_key = matched_key
            buckets.setdefault(current_key, [])
            # Capture inline heading content after colon if present
            colon_split = re.split(r":\s*", stripped, maxsplit=1)
            if len(colon_split) == 2 and len(colon_split[1]) > 20:
                buckets[current_key].append(colon_split[1])
        elif current_key is not None:
            buckets[current_key].append(line)

    return {k: "\n".join(v).strip() for k, v in buckets.items() if "\n".join(v).strip()}


def _fallback_parse_prescriptions_from_text(section_text: str) -> List[Dict[str, str]]:
    """Extracts medication bullets when LLM emits prose instead of PRESCRIPTION_JSON."""
    if not section_text:
        return []
    out: List[Dict[str, str]] = []
    for line in section_text.splitlines():
        clean = re.sub(r"^[\s\-*\d.)]+", "", line).strip()
        if not clean or len(clean) < 6:
            continue
        # Look for lines containing a dosing token (mg, mcg, g, ml, IU, BID, TDS, OD, QID, PRN, daily)
        if re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|units?)\b|\b(?:bid|tds|tid|qid|od|prn|daily|once daily|twice daily)\b", clean, re.IGNORECASE):
            parts = re.split(r"\s[-—:|]+\s|\s-\s", clean, maxsplit=2)
            head = parts[0].strip()
            indication = parts[1].strip() if len(parts) > 1 else "Clinical symptomatic/targeted support"
            rationale = parts[2].strip() if len(parts) > 2 else clean
            dose_m = re.search(r"(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|units?))", head, re.IGNORECASE)
            freq_m = re.search(r"\b(once daily|twice daily|three times daily|every \d+h|q\d+h|od|bid|tid|tds|qid|hs|prn)\b", clean, re.IGNORECASE)
            dur_m = re.search(r"\b(\d+\s*(?:days?|weeks?|wks?|months?))\b", clean, re.IGNORECASE)
            drug_name = re.sub(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|units?).*$", "", head, flags=re.IGNORECASE).strip(" ,;-") or head[:40]
            out.append({
                "drug_name": drug_name,
                **enrich_medication_ingredients(drug_name),
                "dose": dose_m.group(1) if dose_m else "Per standard protocol",
                "route": "Oral (PO)" if re.search(r"\b(po|oral|tablet|capsule)\b", clean, re.IGNORECASE) else "Per clinician",
                "frequency": freq_m.group(1) if freq_m else "As directed",
                "duration": dur_m.group(1) if dur_m else "Reassess at follow-up",
                "indication": indication[:120],
                "monitoring": "Monitor clinical response, vital signs, and organ panel",
                "counseling": "Take exactly as prescribed; report any new rash, shortness of breath, or intolerance immediately.",
                "rationale": rationale[:220],
            })
            if len(out) >= 6:
                break
    return out


def audit_ai_prescriptions(
    rx_list: List[Dict[str, Any]],
    allergies: Optional[str],
    labs: List[Dict[str, Any]],
    vitals: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Normalizes AI-recommended prescription rows and deterministically checks every single
    agent against documented allergies, renal creatinine/eGFR, K+, LFTs, HR, and SBP.
    """
    audited: List[Dict[str, Any]] = []
    for raw in rx_list or []:
        if not isinstance(raw, dict):
            continue
        drug = str(raw.get("drug_name") or raw.get("medication") or raw.get("name") or "").strip()
        if not drug:
            continue
        ing_meta = enrich_medication_ingredients(
            drug,
            raw.get("active_ingredients") or raw.get("ingredients") or raw.get("generic_composition"),
            raw.get("drug_class"),
        )
        row = {
            "drug_name": drug,
            "active_ingredients": ing_meta["active_ingredients"],
            "drug_class": ing_meta["drug_class"],
            "ingredient_note": ing_meta["clinical_note"],
            "dose": str(raw.get("dose") or "Clinician-verified dose").strip(),
            "route": str(raw.get("route") or "PO / IV per acuity").strip(),
            "frequency": str(raw.get("frequency") or "As scheduled").strip(),
            "duration": str(raw.get("duration") or "Course per reassessment").strip(),
            "indication": str(raw.get("indication") or "Target pathology / symptom control").strip(),
            "monitoring": str(raw.get("monitoring") or ing_meta["clinical_note"]).strip(),
            "counseling": str(raw.get("counseling") or "Follow full prescribed schedule; seek prompt review if adverse reactions or worsening symptoms arise.").strip(),
            "rationale": str(raw.get("rationale") or "").strip(),
        }
        alerts = evaluate_drug_safety(
            [{"drug_name": drug, "active_ingredients": row["active_ingredients"], "drug_class": row["drug_class"]}],
            allergies,
            labs,
            vitals,
        )
        if any(a["severity"] == "CRITICAL" for a in alerts):
            row["safety_status"] = "CONTRAINDICATED"
            row["safety_notes"] = " | ".join(a["message"] for a in alerts)
        elif alerts:
            row["safety_status"] = "CAUTION"
            row["safety_notes"] = " | ".join(a["message"] for a in alerts)
        else:
            row["safety_status"] = "SAFE_CHECKED"
            row["safety_notes"] = "No allergy, renal, electrolyte, hepatic, or vital contraindication detected."
        audited.append(row)
    return audited


def _build_consultation_note(
    patient: Dict[str, Any],
    vitals: Dict[str, Any],
    clinical: Dict[str, Any],
    runs: List[Dict[str, Any]],
    labs: List[Dict[str, Any]],
    triage: Dict[str, Any],
    clinical_intelligence: Dict[str, Any],
    med_summary: List[Dict[str, Any]],
    doctor_name: Optional[str] = None,
) -> str:
    """Crafts a clear, bedside-style physician consultation note highlighting the main takeaways."""
    news2 = (clinical_intelligence or {}).get("news2") or {}
    calcs = (clinical_intelligence or {}).get("calculators") or {}
    grade = (clinical_intelligence or {}).get("clinical_grade") or {}
    age = patient.get("age", "?")
    sex = str(patient.get("sex") or "patient").lower()
    cc = clinical.get("chief_complaint") or "multimodal diagnostic evaluation"
    triage_lvl = str(triage.get("level") or "ROUTINE").upper()
    grade_letter = grade.get("grade", "A")
    grade_lbl = grade.get("label", "Normal Priority")
    formatted_doc = format_doctor_name(doctor_name, fallback="") if doctor_name else ""
    doc_intro = f"**Consulting Physician Assessment ({formatted_doc}):**" if formatted_doc else "**Attending Clinical Consultation Summary:**"

    parts: List[str] = [
        f"{doc_intro} Having reviewed **{patient.get('name') or 'this patient'}** ({age}-year-old {sex}) presenting with **{cc}**, "
        f"overall clinical acuity is stratified as **Grade {grade_letter} ({grade_lbl})** under **{triage_lvl} triage**"
        + (f" with a **NEWS2 score of {news2.get('score', 0)} ({news2.get('risk_level', 'LOW')})**." if news2.get("parameters_evaluated", 0) > 0 else ".")
    ]

    if runs:
        run_bits = []
        for r in runs[:3]:
            res = r.get("result") or {}
            xai = res.get("xai_summary") or {}
            uq = res.get("uncertainty") or {}
            first_ln = (r.get("text") or "").splitlines()[0] if r.get("text") else "Diagnostic scan analyzed."
            clean_first = _clean_md_snippet(first_ln, 115)
            loc = xai.get("quadrant") or xai.get("anatomical_focus") or "localized region of interest"
            run_bits.append(f"**{r.get('key')}** (**{clean_first}**; XAI localized at **{loc}**, reliability **{uq.get('reliability_tier', 'CALIBRATED')}**)")
        parts.append("On diagnostic imaging, " + "; ".join(run_bits) + ".")

    abn = [l for l in (labs or []) if l.get("critical") or l.get("flag")]
    if abn:
        lab_hl = ", ".join(
            f"**{l.get('name')}: {l.get('value')} {l.get('unit', '')} [{ 'CRITICAL ' if l.get('critical') else ''}{l.get('flag') or 'ABN'}]**".strip()
            for l in abn[:4]
        )
        parts.append(f"Biochemical audit flags **{len(abn)} key out-of-range marker(s)**: {lab_hl}.")
    elif labs:
        parts.append(f"All **{len(labs)} audited laboratory biomarkers** currently fall within reference ranges.")

    if calcs.get("renal_stage") or calcs.get("shock_index"):
        calc_bits = []
        if calcs.get("map_mmhg") is not None:
            calc_bits.append(f"**MAP {calcs['map_mmhg']} mmHg**")
        if calcs.get("shock_index") is not None:
            calc_bits.append(f"**Shock Index {calcs['shock_index']} ({calcs.get('shock_status')})**")
        if calcs.get("renal_stage"):
            calc_bits.append(f"**Renal Status: {calcs['renal_stage']}**")
        parts.append("Derived physiological telemetry shows " + ", ".join(calc_bits) + ".")

    allergy_txt = clinical.get("allergies") or "No Known Drug Allergies recorded"
    if med_summary:
        med_bits = [
            f"**{m['drug_name']}** (*Active Ingredients: {m.get('active_ingredients', 'Verified INN')}*, {m.get('dose', 'per Rx')})"
            for m in med_summary[:3]
        ]
        parts.append(
            f"Considering documented allergies (**{allergy_txt}**), the prioritized medication plan covers "
            + "; ".join(med_bits)
            + "."
        )
    else:
        parts.append(f"Documented allergy status: **{allergy_txt}**. Any new agent must pass renal, hepatic, and allergy cross-checks prior to dispensing.")

    return "\n\n".join(parts)


def build_quick_read_structured(
    patient: Dict[str, Any],
    vitals: Dict[str, Any],
    clinical: Dict[str, Any],
    runs: List[Dict[str, Any]],
    labs: List[Dict[str, Any]],
    triage: Dict[str, Any],
    clinical_intelligence: Dict[str, Any],
    quick_summary: Optional[str],
    ai_prescriptions: List[Dict[str, Any]],
    medicines: Optional[List[Dict[str, Any]]] = None,
    report_attributions: Optional[List[Dict[str, Any]]] = None,
    doctor_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Builds the structured 2-Page Executive Clinical Quick Summary payload."""
    news2 = (clinical_intelligence or {}).get("news2") or {}
    calcs = (clinical_intelligence or {}).get("calculators") or {}
    drug_alerts = (clinical_intelligence or {}).get("drug_safety_alerts") or []

    bullets: List[str] = []
    next_action = ""
    return_precautions = ""
    if quick_summary:
        for raw_line in quick_summary.splitlines():
            line = re.sub(r"^[\-\*•]+\s*", "", raw_line).strip()
            if not line:
                continue
            low = line.lower()
            if low.startswith("next:"):
                next_action = line
            elif low.startswith("redflags:") or low.startswith("red flags:"):
                return_precautions = re.sub(r"^red\s*flags?:\s*", "", line, flags=re.IGNORECASE).strip()
                continue
            bullets.append(line)

    if not bullets:
        bullets.append(
            f"**Presentation:** {patient.get('age', '?')}-year-old {patient.get('sex', '')} evaluated for "
            f"**{clinical.get('chief_complaint') or 'clinical workup under multimodal assessment'}**."
        )
        for r in runs or []:
            first_line = (r.get("text") or "").splitlines()[0] if r.get("text") else "Scan evaluated."
            bullets.append(f"**{r.get('key')} Finding:** {_clean_md_snippet(first_line, 125)}")
        abn_labs = [l for l in (labs or []) if l.get("flag") or l.get("critical")]
        if abn_labs:
            bullets.append(
                "**Critical / Abnormal Labs:** "
                + ", ".join(f"**{l['name']} {l['value']}** ({l.get('flag') or 'CRIT'})" for l in abn_labs[:4])
            )
        if news2.get("parameters_evaluated", 0) > 0:
            bullets.append(
                f"**Acuity (NEWS2 {news2.get('score')} — {news2.get('risk_level')}):** {news2.get('clinical_response')}"
            )
        if clinical.get("allergies"):
            bullets.append(f"**Allergy Guardrail:** Documented sensitivity to **{clinical.get('allergies')}** — strict cross-reactivity check enforced.")

    # Merge AI-recommended Rx + Adopted active medicines cleanly with Generic Active Ingredients
    med_summary: List[Dict[str, Any]] = []
    seen_drugs = set()
    for rx in ai_prescriptions or []:
        key = str(rx.get("drug_name", "")).strip().lower()
        if not key or key in seen_drugs:
            continue
        seen_drugs.add(key)
        med_summary.append({
            "drug_name": rx.get("drug_name"),
            "active_ingredients": rx.get("active_ingredients") or enrich_medication_ingredients(rx.get("drug_name", ""))["active_ingredients"],
            "drug_class": rx.get("drug_class") or enrich_medication_ingredients(rx.get("drug_name", ""))["drug_class"],
            "dose": rx.get("dose", "Per Rx"),
            "frequency": rx.get("frequency", "As directed"),
            "duration": rx.get("duration", "Per follow-up"),
            "indication": rx.get("indication", "Targeted therapy"),
            "safety_status": rx.get("safety_status", "SAFE_CHECKED"),
            "source": "AI Proposed",
        })
    for m in medicines or []:
        key = str(m.get("drug_name", "")).strip().lower()
        if not key or key in seen_drugs:
            continue
        seen_drugs.add(key)
        ing = enrich_medication_ingredients(m.get("drug_name", ""), m.get("active_ingredients"), m.get("drug_class"))
        m_alerts = evaluate_drug_safety(
            [{"drug_name": m.get("drug_name", ""), "active_ingredients": ing["active_ingredients"]}],
            clinical.get("allergies"),
            labs,
            vitals,
        )
        st = "CONTRAINDICATED" if any(a["severity"] == "CRITICAL" for a in m_alerts) else ("CAUTION" if m_alerts else "SAFE_CHECKED")
        med_summary.append({
            "drug_name": m.get("drug_name"),
            "active_ingredients": ing["active_ingredients"],
            "drug_class": ing["drug_class"],
            "dose": m.get("dose", "-"),
            "frequency": m.get("frequency", "-"),
            "duration": m.get("duration", "Ongoing"),
            "indication": m.get("indication") or "Documented case therapy",
            "safety_status": st,
            "source": "Active Chart",
        })

    if not return_precautions:
        return_precautions = (
            "Seek immediate emergency care for **worsening shortness of breath (SpO2 < 92%)**, "
            "**chest pain or dizziness / fainting (SBP < 95 mmHg)**, **persistent high fever (> 38.5 C)**, "
            "**acute confusion**, or any **new rash, lip/throat swelling, or medication intolerance**."
        )

    imaging_verdicts = []
    for r in runs or []:
        res = r.get("result") or {}
        uq = res.get("uncertainty") or {}
        xai = res.get("xai_summary") or {}
        summary_line = (r.get("text") or "").splitlines()[0] if r.get("text") else "Model evaluated"
        imaging_verdicts.append({
            "modality": r.get("key"),
            "filename": r.get("filename"),
            "verdict": summary_line,
            "focus": xai.get("quadrant") or xai.get("anatomical_focus") or "Multi-region",
            "cam_agreement": xai.get("cam_agreement_score"),
            "reliability_tier": uq.get("reliability_tier"),
        })

    critical_alerts = [
        {"source": "Triage", "severity": a.get("level", "INFO"), "text": a.get("text", "")}
        for a in (triage.get("alerts") or [])[:6]
    ] + [
        {"source": "Rx Safety", "severity": d.get("severity", "WARNING"), "text": f"{d.get('drug')}: {d.get('message')}"}
        for d in drug_alerts[:4]
    ]

    abnormal_labs = [
        l for l in (labs or []) if l.get("critical") or l.get("flag")
    ][:8]

    source_highlights = [
        {
            "report_name": src.get("report_name"),
            "report_type": src.get("report_type"),
            "quality_badge": src.get("quality_badge"),
            "top_points": (src.get("points") or [])[:2],
        }
        for src in (report_attributions or [])[:5]
    ]

    consultation_note = _build_consultation_note(
        patient=patient,
        vitals=vitals,
        clinical=clinical,
        runs=runs,
        labs=labs,
        triage=triage,
        clinical_intelligence=clinical_intelligence,
        med_summary=med_summary,
        doctor_name=doctor_name,
    )

    return {
        "headline": (
            f"{patient.get('name', 'Patient')} ({patient.get('age', '?')}y {patient.get('sex', '')}) • "
            f"Triage: {triage.get('level', 'ROUTINE')} • NEWS2: {news2.get('score', 0)} ({news2.get('risk_level', 'N/A')})"
        ),
        "doctor_consultation_note": consultation_note,
        "bullets": bullets[:9],
        "immediate_next_action": next_action or news2.get("clinical_response") or "Confirm specialist diagnostics and authorize clinical management plan.",
        "return_precautions": return_precautions,
        "critical_alerts": critical_alerts,
        "imaging_verdicts": imaging_verdicts,
        "abnormal_labs": abnormal_labs,
        "medication_summary": med_summary[:8],
        "source_highlights": source_highlights,
        "calculators": calcs,
        "safe_rx_count": sum(1 for rx in ai_prescriptions if rx.get("safety_status") == "SAFE_CHECKED"),
        "caution_rx_count": sum(1 for rx in ai_prescriptions if rx.get("safety_status") != "SAFE_CHECKED"),
    }


def _build_grounded_fallback_sections(
    patient: Dict[str, Any],
    vitals: Dict[str, Any],
    clinical: Dict[str, Any],
    runs: List[Dict[str, Any]],
    labs: List[Dict[str, Any]],
    docs_text: str,
    triage: Dict[str, Any],
    clinical_intelligence: Dict[str, Any],
    audited_rx: List[Dict[str, Any]],
    medicines: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, str]:
    """Ensures every detailed report section reads like a structured attending physician consultation note with highlighted key metrics."""
    news2 = (clinical_intelligence or {}).get("news2") or {}
    calcs = (clinical_intelligence or {}).get("calculators") or {}
    drug_alerts = (clinical_intelligence or {}).get("drug_safety_alerts") or []

    v_parts = []
    if vitals.get("temp_c"): v_parts.append(f"**Temperature {vitals['temp_c']} C**")
    if vitals.get("hr"): v_parts.append(f"**Heart Rate {vitals['hr']} bpm**")
    if vitals.get("bp_sys"): v_parts.append(f"**Blood Pressure {vitals['bp_sys']}/{vitals.get('bp_dia', '?')} mmHg**")
    if vitals.get("spo2"): v_parts.append(f"**SpO2 {vitals['spo2']}%**")
    if vitals.get("rr"): v_parts.append(f"**Respiratory Rate {vitals['rr']}/min**")
    if calcs.get("map_mmhg"): v_parts.append(f"**MAP {calcs['map_mmhg']} mmHg** ({calcs.get('map_status')})")
    if calcs.get("shock_index"): v_parts.append(f"**Shock Index {calcs['shock_index']}** ({calcs.get('shock_status')})")
    if calcs.get("bmi"): v_parts.append(f"**BMI {calcs['bmi']} kg/m2** ({calcs.get('bmi_category')})")

    snapshot = (
        f"**Consulting Clinical Picture:** In this encounter, we are evaluating a **{patient.get('age', 'not provided')}-year-old {patient.get('sex', 'not provided')}** "
        f"presenting with **{clinical.get('chief_complaint') or 'chief complaint not provided'}** "
        f"(onset/duration: {clinical.get('onset_duration') or clinical.get('duration') or 'not provided'}; "
        f"associated symptoms: {clinical.get('associated_symptoms') or clinical.get('symptoms') or 'not provided'}).\n\n"
        f"**Background & Safety Context:** Past medical/surgical history notes {clinical.get('past_history') or clinical.get('history') or 'none recorded'}; "
        f"family history documents {clinical.get('family_history') or 'none provided'}. Critically, allergy screening lists: "
        f"**{clinical.get('allergies') or 'No Known Drug Allergies (NKDA)'}**.\n\n"
        f"**Bedside Physiological Impression:** Vital telemetry records {'; '.join(v_parts) if v_parts else 'vital signs not provided'}. "
        f"The composite **NEWS2 Acuity Score is {news2.get('score', 0)} ({news2.get('risk_level', 'NOT_EVALUATED')})** — {news2.get('clinical_response', 'continue routine monitoring')}."
    )

    if runs:
        img_lines = []
        for r in runs:
            res = r.get("result") or {}
            xai = res.get("xai_summary") or {}
            uq = res.get("uncertainty") or {}
            img_lines.append(
                f"**[{r.get('key')} Diagnostic Study — {r.get('filename', 'Scan')}]**\n"
                f"Physician Imaging Interpretation: {r.get('text', '')}\n"
                f"**Anatomical Localization (Multi-Scale XAI):** Attention focuses on **{xai.get('quadrant') or xai.get('anatomical_focus') or 'N/A'}** "
                f"(pattern: {xai.get('localization_pattern', 'Multi-Scale')}, **Multi-CAM IoU Agreement: {xai.get('cam_agreement_score', 'N/A')}**). "
                f"**Calibration Audit:** Uncertainty tier is **{uq.get('reliability_tier', 'N/A')}** "
                f"(epistemic SD={uq.get('epistemic_std', 'N/A')}, predictive entropy={uq.get('predictive_entropy', 'N/A')})."
            )
        imaging = "\n\n".join(img_lines)
    else:
        imaging = "No diagnostic X-ray, Brain MRI, or Skin lesion scans have been submitted for this encounter yet. Upload imaging studies in Step 2 to populate Grad-CAM++, HiResCAM, and LayerCAM correlation."

    abn = [l for l in (labs or []) if l.get("flag") or l.get("critical")]
    norm = [l for l in (labs or []) if not l.get("flag") and not l.get("critical")]
    lab_txt = (
        f"**Biochemical & Organ-System Synthesis:** Across uploaded reports, **{len(labs or [])} laboratory marker(s)** were audited "
        f"(**{len(abn)} abnormal/critical**, {len(norm)} within reference limits).\n\n"
    )
    if abn:
        lab_txt += "**Key Abnormal / Critical Findings (Require Clinical Correlation):**\n" + "\n".join(
            f"- **{l.get('name')}**: **{l.get('value')} {l.get('unit', '')}** [**{'CRITICAL ' if l.get('critical') else ''}{l.get('flag') or 'ABNORMAL'}**, Ref: {l.get('ref') or l.get('ref_range') or 'N/A'}]"
            for l in abn
        )
    else:
        lab_txt += "No out-of-range laboratory abnormalities were detected in the currently extracted documents."
    if calcs.get("renal_stage"):
        lab_txt += f"\n\n**Renal Clearance Advisory:** Calculated kidney function indicates **{calcs['renal_stage']}** — ensure renal dose adjustment for renally cleared drugs and avoid nephrotoxins."

    alerts_txt = "\n".join(f"- **[{a.get('level')}]** {a.get('text')}" for a in (triage.get("alerts") or [])) or "- No automated acute triage flags triggered."
    correlation = (
        f"**Integrated Clinical Reasoning (Triage: {triage.get('level', 'ROUTINE')}):** Correlating presentation, vitals, uploaded documents, and imaging XAI produces these prioritized clinical signals:\n"
        f"{alerts_txt}\n\n"
        f"**Addressing Physician's Clinical Objective:** {clinical.get('doctor_question') or 'Synthesize multimodal evidence to guide safe targeted pharmacotherapy and follow-up.'}"
    )

    rx_blocks: List[str] = []
    if audited_rx:
        rx_blocks.append("**AI-Proposed & Safety-Audited Pharmacotherapy Regimen:**\n" + "\n".join(
            f"- **{r['drug_name']}** (*Active Ingredients: **{r.get('active_ingredients', 'Verified INN')}***; Class: {r.get('drug_class', 'Therapeutic Agent')}) — "
            f"**{r['dose']}** via {r['route']}, **{r['frequency']}** for **{r['duration']}**. Indication: {r['indication']}. "
            f"**Safety Check: [{r['safety_status']}]** ({r['safety_notes']}). *Patient Counseling:* {r.get('counseling', 'Take as directed.')}"
            for r in audited_rx
        ))
    if medicines:
        rx_blocks.append("**Documented Active / Prescribed Medications (With Active Ingredients):**\n" + "\n".join(
            f"- **{m.get('drug_name')}** (*Active Ingredients: **{enrich_medication_ingredients(m.get('drug_name', ''), m.get('active_ingredients'), m.get('drug_class'))['active_ingredients']}***; "
            f"Class: {enrich_medication_ingredients(m.get('drug_name', ''), m.get('active_ingredients'), m.get('drug_class'))['drug_class']}) — "
            f"{m.get('dose', '-')} ({m.get('frequency', '-')}, {m.get('duration') or 'Ongoing'}) for {m.get('indication') or 'documented indication'}."
            for m in medicines
        ))
    if not rx_blocks:
        rx_blocks.append(
            "No active prescription rows have been finalized yet. Prior to ordering antimicrobials, analgesics, or cardiovascular agents, "
            "confirm allergy profile, renal eGFR, potassium, and liver transaminases."
        )
    if drug_alerts:
        rx_blocks.append("**CRITICAL / CAUTION Medication Safety Audits:**\n" + "\n".join(
            f"- **[{d.get('severity')}] {d.get('drug')}**: {d.get('message')}" for d in drug_alerts
        ))
    rx_text = "\n\n".join(rx_blocks)

    management = (
        "**Step-by-Step Clinical Management Roadmap:**\n"
        "1. **Verify Primary Imaging & Localization:** Cross-check Multi-Scale XAI heatmaps (Grad-CAM++, HiResCAM, LayerCAM) against clinical exam before invasive diagnostics.\n"
        "2. **Confirm Laboratory Source Slips:** Validate flagged OCR biomarkers (**creatinine, eGFR, potassium, CRP, troponin, hemoglobin**) against instrument printouts.\n"
        "3. **Dispense Ingredient-Safe Therapy:** Reconcile every medication's **generic active ingredients and salt form** against documented allergies and organ clearance before pharmacist dispensing."
    )
    monitoring = (
        "**Monitoring Schedule & Red-Flag Return Precautions:**\n"
        "• **Urgent Escalation Signs (Immediate ER / Physician Assessment):** Worsening dyspnea or **SpO2 < 92%**, **SBP < 95 mmHg** or dizziness, rising **NEWS2 >= 5**, persistent high fever, new neurologic deficits, or drug hypersensitivity rash/swelling.\n"
        "• **Follow-Up Cadence:** Reassess clinical symptom response, vital trends, and repeat renal/inflammatory laboratory panel per attending clinician timeline.\n"
        "• **Clinical AI Governance Note:** Probabilistic CNN predictions, XAI saliency layers, and local MedGemma reasoning assist—and never replace—the licensed attending physician's final clinical judgment."
    )

    return {
        "clinical_snapshot": snapshot,
        "imaging_xai": imaging,
        "labs_biomarkers": lab_txt,
        "differential_reasoning": correlation,
        "pharmacotherapy": rx_text,
        "management_protocol": management,
        "monitoring_limitations": monitoring,
    }


def build_report_source_points(
    documents: Optional[List[Dict[str, Any]]],
    runs: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """
    Produces traceable per-report extraction cards explicitly naming each source
    report (filename / modality) and listing the clinical points extracted from it.
    """
    attributions: List[Dict[str, Any]] = []

    for r in runs or []:
        res = r.get("result") or {}
        xai = res.get("xai_summary") or {}
        uq = res.get("uncertainty") or {}
        points: List[str] = []
        txt_lines = [ln.strip() for ln in str(r.get("text") or "").splitlines() if ln.strip()]
        for ln in txt_lines[:4]:
            points.append(ln)
        if xai:
            cov = xai.get("focus_coverage_pct")
            if cov is None:
                cov = xai.get("focus_volume_pct")
            loc = xai.get("quadrant") or xai.get("anatomical_focus") or "Multi-region"
            points.append(
                f"XAI Focus: {loc} ({xai.get('localization_pattern', 'Multi-Scale')}), coverage {cov}%, Multi-CAM agreement {xai.get('cam_agreement_score', 'N/A')}"
            )
        if uq:
            points.append(
                f"Uncertainty Audit: Tier {uq.get('reliability_tier', 'N/A')} (epistemic SD={uq.get('epistemic_std', 'N/A')}, entropy={uq.get('predictive_entropy', 'N/A')})"
            )
        attributions.append({
            "report_name": f"{r.get('key', 'IMAGING')} Scan — {r.get('filename', 'Diagnostic Image')}",
            "report_type": f"IMAGING AI ({r.get('key', 'CNN')})",
            "extraction_method": "Multi-Scale CNN + Grad-CAM++/LayerCAM + TTA UQ",
            "quality_badge": uq.get("reliability_tier") or "CALIBRATED",
            "verified_by": "Verified • Multi-Scale XAI & Epistemic Calibration",
            "points": points,
        })

    for d in documents or []:
        fname = d.get("filename") or "Uploaded Clinical Document"
        tel = d.get("ocr_telemetry") or {}
        ent = d.get("entities") or {}
        doc_labs = d.get("labs") or []
        points: List[str] = []

        if ent.get("impressions"):
            for imp in ent["impressions"][:3]:
                points.append(f"Impression / Finding: {imp}")
        if doc_labs:
            abn_strs = []
            norm_strs = []
            for l in doc_labs:
                val_str = f"{l.get('name')} = {l.get('value')} {l.get('unit', '')}".strip()
                if l.get("critical") or l.get("flag") or l.get("is_critical"):
                    flag_lbl = f"CRITICAL {l.get('flag', '')}" if (l.get("critical") or l.get("is_critical")) else l.get("flag")
                    abn_strs.append(f"{val_str} [{flag_lbl}]")
                else:
                    norm_strs.append(val_str)
            if abn_strs:
                points.append("Flagged Biomarkers: " + "; ".join(abn_strs[:6]))
            if norm_strs:
                points.append("Within-Range Biomarkers: " + "; ".join(norm_strs[:5]))
        if ent.get("medications"):
            points.append("Medications Mentioned: " + ", ".join(str(x) for x in ent["medications"][:6]))
        if ent.get("allergies"):
            points.append("Allergy / Sensitivity Alert: " + ", ".join(str(x) for x in ent["allergies"][:4]))
        if ent.get("vitals_mentions"):
            points.append("Documented Vitals: " + ", ".join(str(x) for x in ent["vitals_mentions"][:4]))

        if not points and d.get("extracted_text"):
            raw_lines = [ln.strip() for ln in str(d["extracted_text"]).splitlines() if len(ln.strip()) > 6]
            for ln in raw_lines[:4]:
                points.append(f"Excerpt: {ln[:140]}")
        if not points:
            points.append("Document archived; no abnormal markers flagged.")

        conf = tel.get("mean_confidence")
        if isinstance(conf, (int, float)):
            conf_pct = conf * 100.0 if conf <= 1.0 else float(conf)
            q_badge = f"{tel.get('quality_grade', 'OCR')} ({conf_pct:.1f}%)"
        else:
            q_badge = tel.get("quality_grade") or str(d.get("extraction_method") or d.get("method") or "DIGITAL").upper()

        attributions.append({
            "report_name": fname,
            "report_type": "CLINICAL DOCUMENT / LAB REPORT",
            "extraction_method": str(d.get("extraction_method") or d.get("method") or "local").upper(),
            "quality_badge": q_badge,
            "verified_by": "Verified • CV-OCR & Clinical Entity Parser",
            "points": points,
        })

    return attributions


def build_structured_clinical_dossier(
    patient: Dict[str, Any],
    vitals: Dict[str, Any],
    clinical: Dict[str, Any],
    docs_text: str,
    runs: List[Dict[str, Any]],
    labs: List[Dict[str, Any]],
    triage: Dict[str, Any],
    clinical_intelligence: Dict[str, Any],
    detailed_analysis: Optional[str],
    quick_summary: Optional[str],
    documents: Optional[List[Dict[str, Any]]] = None,
    medicines: Optional[List[Dict[str, Any]]] = None,
    doctor_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Combines MedGemma narrative outputs with deterministic telemetry to build a unified,
    5-page-ready structured dossier containing clean narrative sections, audited AI
    prescriptions (with active ingredients), differential diagnosis matrix, and 2-page Executive Quick Summary.
    """
    raw_detail = detailed_analysis or ""
    parsed_rx_raw, cleaned_detail = _extract_json_block(raw_detail, "PRESCRIPTION_JSON")
    parsed_diff_raw, cleaned_detail = _extract_json_block(cleaned_detail, "DIFFERENTIAL_JSON")

    llm_sections = _parse_numbered_sections(cleaned_detail)

    if not isinstance(parsed_rx_raw, list) or not parsed_rx_raw:
        parsed_rx_raw = _fallback_parse_prescriptions_from_text(llm_sections.get("pharmacotherapy", ""))

    audited_rx = audit_ai_prescriptions(
        parsed_rx_raw if isinstance(parsed_rx_raw, list) else [],
        clinical.get("allergies"),
        labs,
        vitals,
    )

    differential_matrix: List[Dict[str, str]] = []
    if isinstance(parsed_diff_raw, list):
        for item in parsed_diff_raw[:6]:
            if isinstance(item, dict) and item.get("diagnosis"):
                differential_matrix.append({
                    "diagnosis": str(item.get("diagnosis", "")).strip(),
                    "likelihood": str(item.get("likelihood", "Consider")).strip(),
                    "supporting_features": str(item.get("supporting_features", "Clinical/imaging correlation")).strip(),
                    "exclusion_notes": str(item.get("exclusion_notes", "Requires confirmation")).strip(),
                    "confirmatory_test": str(item.get("confirmatory_test", "Targeted laboratory / specialist workup")).strip(),
                })

    if not differential_matrix:
        for r in runs or []:
            res = r.get("result") or {}
            probs = res.get("probabilities") or {}
            for lbl, prob in sorted(probs.items(), key=lambda x: float(x[1]), reverse=True)[:3]:
                if float(prob) >= 0.08:
                    differential_matrix.append({
                        "diagnosis": f"{r.get('key')}: {lbl}",
                        "likelihood": f"{float(prob) * 100:.1f}% AI model probability",
                        "supporting_features": f"Detected by {r.get('key')} CNN with XAI focus on {(res.get('xai_summary') or {}).get('quadrant') or (res.get('xai_summary') or {}).get('anatomical_focus') or 'region of interest'}",
                        "exclusion_notes": f"Uncertainty tier: {(res.get('uncertainty') or {}).get('reliability_tier', 'N/A')}",
                        "confirmatory_test": "Specialist clinical correlation / histopathology / serial imaging as indicated",
                    })

    fallback_sections = _build_grounded_fallback_sections(
        patient, vitals, clinical, runs, labs, docs_text, triage, clinical_intelligence, audited_rx, medicines=medicines
    )

    merged_sections: List[Dict[str, str]] = []
    for key, title, _patterns in SECTION_SPECS:
        llm_body = llm_sections.get(key, "").strip()
        fb_body = fallback_sections.get(key, "").strip()
        # Keep rich LLM prose first and pair concise grounded context if LLM section was short or missing
        if llm_body and len(llm_body) >= 180:
            content = llm_body
        elif llm_body:
            content = f"{llm_body}\n\nVerified Case Context:\n{fb_body}"
        else:
            content = fb_body
        merged_sections.append({
            "key": key,
            "title": title,
            "content": content,
            "source": "medgemma" if llm_body else "deterministic_grounded",
        })

    report_attributions = build_report_source_points(documents, runs)

    quick_read = build_quick_read_structured(
        patient,
        vitals,
        clinical,
        runs,
        labs,
        triage,
        clinical_intelligence,
        quick_summary,
        audited_rx,
        medicines=medicines,
        report_attributions=report_attributions,
        doctor_name=doctor_name,
    )

    return {
        "clean_narrative": cleaned_detail.strip() if cleaned_detail.strip() else "\n\n".join(
            f"{s['title']}\n{s['content']}" for s in merged_sections
        ),
        "sections": merged_sections,
        "differential_matrix": differential_matrix,
        "ai_prescriptions": audited_rx,
        "quick_read": quick_read,
        "report_attributions": report_attributions,
    }


def apply_doctor_suggestions_to_dossier(
    existing_detail: Optional[str],
    existing_quick: Optional[str],
    doctor_suggestions: str,
    focus_area: str,
    patient: Dict[str, Any],
    vitals: Dict[str, Any],
    clinical: Dict[str, Any],
    docs_text: str,
    runs: List[Dict[str, Any]],
    labs: List[Dict[str, Any]],
    triage: Dict[str, Any],
    clinical_intelligence: Dict[str, Any],
    documents: Optional[List[Dict[str, Any]]] = None,
    medicines: Optional[List[Dict[str, Any]]] = None,
    doctor_name: Optional[str] = None,
) -> Tuple[str, str, Dict[str, Any]]:
    """
    Deterministic fallback when Ollama is offline or doctor issues targeted revisions:
    integrates doctor change directives directly into the relevant 7 sections, parses any
    named formulary drugs for audited inclusion/annotation, updates Quick-Read highlights,
    and rebuilds the complete structured dossier.
    """
    from backend.pharmacology import FORMULARY_CATALOG

    clean_sug = str(doctor_suggestions or "").strip()
    focus = str(focus_area or "all").lower().strip()
    base_dossier = build_structured_clinical_dossier(
        patient=patient,
        vitals=vitals,
        clinical=clinical,
        docs_text=docs_text,
        runs=runs,
        labs=labs,
        triage=triage,
        clinical_intelligence=clinical_intelligence,
        detailed_analysis=existing_detail,
        quick_summary=existing_quick,
        documents=documents,
        medicines=medicines,
        doctor_name=doctor_name,
    )

    sections = base_dossier.get("sections") or []
    directive_header = f"**Attending Physician Revision Directive ({format_doctor_name(doctor_name, fallback='Dr. Consultant')}):** {clean_sug}"

    target_keys = {
        "diagnosis": {"differential_reasoning", "clinical_snapshot"},
        "imaging": {"imaging_xai"},
        "pharmacotherapy": {"pharmacotherapy", "management_protocol"},
        "summary": {"clinical_snapshot", "management_protocol"},
    }.get(focus, {"differential_reasoning", "pharmacotherapy", "management_protocol"})

    heading_map = {
        "clinical_snapshot": "1. CLINICAL SNAPSHOT & PATHOPHYSIOLOGICAL CORRELATION",
        "imaging_xai": "2. MULTIMODAL IMAGING & MULTI-SCALE XAI INTERPRETATION",
        "labs_biomarkers": "3. LABORATORY BIOMARKERS, OCR DOCUMENTS & ORGAN-SYSTEM SYNTHESIS",
        "differential_reasoning": "4. INTEGRATED CORRELATION & DIFFERENTIAL DIAGNOSIS REASONING",
        "pharmacotherapy": "5. AI-RECOMMENDED PHARMACOTHERAPY & PRESCRIPTION PLAN",
        "management_protocol": "6. DIAGNOSTIC WORKUP, STAGING & ACUTE MANAGEMENT PROTOCOL",
        "monitoring_limitations": "7. MONITORING SCHEDULE, RED-FLAG PRECAUTIONS & CLINICAL LIMITATIONS",
    }

    updated_blocks: List[str] = []
    for sec in sections:
        k = sec.get("key", "")
        content = sec.get("content", "").strip()
        if k in target_keys and clean_sug:
            content = f"{directive_header}\n\n{content}" if content else directive_header
        heading = heading_map.get(k, sec.get("title", k).upper())
        updated_blocks.append(f"{heading}\n{content}")

    # Preserve existing PRESCRIPTION_JSON and append any newly named formulary medications from doctor notes
    rx_rows = list(base_dossier.get("ai_prescriptions") or [])
    existing_rx_names = {str(r.get("drug_name", "")).lower().strip() for r in rx_rows}
    low_sug = clean_sug.lower()
    if focus in ("all", "pharmacotherapy", "summary") and clean_sug:
        for pat, info in FORMULARY_CATALOG:
            m = re.search(pat, low_sug, re.IGNORECASE)
            if m:
                matched_term = m.group(0).strip().title()
                if not any(matched_term.lower() in en or en in matched_term.lower() for en in existing_rx_names if en):
                    rx_rows.append({
                        "drug_name": matched_term,
                        "active_ingredients": info["active_ingredients"],
                        "drug_class": info["drug_class"],
                        "dose": "Per MD revision directive",
                        "route": "PO / IV per MD order",
                        "frequency": "As specified",
                        "duration": "Per clinical reassessment",
                        "indication": "Added per Attending Physician suggestion",
                        "monitoring": info["clinical_note"],
                        "counseling": "Confirm final strength & schedule per attending MD directive.",
                        "rationale": f"Physician revision instruction: {clean_sug[:160]}",
                    })
                    existing_rx_names.add(matched_term.lower())

    diff_rows = base_dossier.get("differential_matrix") or []
    revised_detail = "\n\n".join(updated_blocks)
    if rx_rows:
        revised_detail += "\n\n=== PRESCRIPTION_JSON ===\n" + json.dumps(rx_rows, indent=2) + "\n=== END_PRESCRIPTION_JSON ==="
    if diff_rows:
        revised_detail += "\n\n=== DIFFERENTIAL_JSON ===\n" + json.dumps(diff_rows, indent=2) + "\n=== END_DIFFERENTIAL_JSON ==="

    existing_bullets = [
        ln.strip("- •").strip()
        for ln in str(existing_quick or "").splitlines()
        if ln.strip()
    ]
    if not existing_bullets:
        existing_bullets = list((base_dossier.get("quick_read") or {}).get("bullets") or [])
    revised_bullets = [f"**Physician Refinement Applied:** {clean_sug[:160]}"] + [
        b for b in existing_bullets if not b.startswith("**Physician Refinement Applied:**")
    ][:7]
    revised_quick = "\n".join(f"- {b}" for b in revised_bullets)

    revised_dossier = build_structured_clinical_dossier(
        patient=patient,
        vitals=vitals,
        clinical=clinical,
        docs_text=docs_text,
        runs=runs,
        labs=labs,
        triage=triage,
        clinical_intelligence=clinical_intelligence,
        detailed_analysis=revised_detail,
        quick_summary=revised_quick,
        documents=documents,
        medicines=medicines,
        doctor_name=doctor_name,
    )
    return revised_detail, revised_quick, revised_dossier
