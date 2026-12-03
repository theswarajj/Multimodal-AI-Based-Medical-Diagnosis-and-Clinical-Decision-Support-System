"""
backend/clinical_intelligence.py - Deterministic Clinical Safety & Acuity Engine
================================================================================
Computes auditable, zero-hallucination clinical intelligence alongside imaging XAI:
  - NEWS2 (National Early Warning Score 2) bedside acuity scoring
  - Drug-Allergy, Drug-Renal/Hepatic Lab, and Drug-Vital contraindication checks
  - Multimodal AI Uncertainty & OCR Quality synthesis for MedGemma & PDF reports
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional

from backend.pharmacology import enrich_medication_ingredients


def compute_news2_score(vitals: Dict[str, Any]) -> Dict[str, Any]:
    """Computes Royal College of Physicians NEWS2 score from recorded bedside vitals."""
    if not vitals:
        return {
            "score": 0,
            "parameters_evaluated": 0,
            "risk_level": "NOT_EVALUATED",
            "clinical_response": "No vital signs recorded for NEWS2 scoring.",
            "breakdown": [],
        }

    breakdown: List[Dict[str, Any]] = []
    total = 0
    any_red_score_3 = False

    def _num(val):
        try:
            return float(val) if val is not None and val != "" else None
        except (TypeError, ValueError):
            return None

    rr = _num(vitals.get("rr"))
    if rr is not None:
        pts = 3 if (rr <= 8 or rr >= 25) else 2 if (21 <= rr <= 24) else 1 if (9 <= rr <= 11) else 0
        total += pts
        any_red_score_3 = any_red_score_3 or (pts == 3)
        breakdown.append({"vital": "Resp. Rate", "value": f"{int(rr)} /min", "score": pts})

    spo2 = _num(vitals.get("spo2"))
    if spo2 is not None:
        pts = 3 if spo2 <= 91 else 2 if spo2 <= 93 else 1 if spo2 <= 95 else 0
        total += pts
        any_red_score_3 = any_red_score_3 or (pts == 3)
        breakdown.append({"vital": "SpO2", "value": f"{int(spo2)}%", "score": pts})

    sbp = _num(vitals.get("bp_sys"))
    if sbp is not None:
        pts = 3 if (sbp <= 90 or sbp >= 220) else 2 if (91 <= sbp <= 100) else 1 if (101 <= sbp <= 110) else 0
        total += pts
        any_red_score_3 = any_red_score_3 or (pts == 3)
        breakdown.append({"vital": "Systolic BP", "value": f"{int(sbp)} mmHg", "score": pts})

    hr = _num(vitals.get("hr"))
    if hr is not None:
        pts = 3 if (hr <= 40 or hr >= 131) else 2 if (111 <= hr <= 130) else 1 if (41 <= hr <= 50 or 91 <= hr <= 110) else 0
        total += pts
        any_red_score_3 = any_red_score_3 or (pts == 3)
        breakdown.append({"vital": "Heart Rate", "value": f"{int(hr)} bpm", "score": pts})

    temp = _num(vitals.get("temp_c"))
    if temp is not None:
        pts = 3 if temp <= 35.0 else 2 if temp >= 39.1 else 1 if (35.1 <= temp <= 36.0 or 38.1 <= temp <= 39.0) else 0
        total += pts
        any_red_score_3 = any_red_score_3 or (pts == 3)
        breakdown.append({"vital": "Temperature", "value": f"{temp:.1f} °C", "score": pts})

    if not breakdown:
        return {
            "score": 0,
            "parameters_evaluated": 0,
            "risk_level": "NOT_EVALUATED",
            "clinical_response": "No vital signs recorded for NEWS2 scoring.",
            "breakdown": [],
        }

    if total >= 7:
        risk = "HIGH"
        resp = "Emergency clinical assessment by critical care / senior team."
    elif total >= 5:
        risk = "MEDIUM"
        resp = "Urgent review by acute clinician; consider continuous monitoring."
    elif any_red_score_3:
        risk = "LOW-MEDIUM"
        resp = "Single-parameter extreme deviation (score 3): prompt physician review."
    else:
        risk = "LOW"
        resp = "Routine ward/outpatient monitoring cadence."

    return {
        "score": total,
        "parameters_evaluated": len(breakdown),
        "risk_level": risk,
        "clinical_response": resp,
        "breakdown": breakdown,
    }


def evaluate_drug_safety(
    medicines: List[Dict[str, Any]],
    allergies: Optional[str],
    labs: List[Dict[str, Any]],
    vitals: Dict[str, Any],
) -> List[Dict[str, str]]:
    """Checks prescribed medications against documented allergies, organ labs, and vitals."""
    alerts: List[Dict[str, str]] = []
    if not medicines:
        return alerts

    allergy_txt = (allergies or "").lower()
    lab_map: Dict[str, float] = {}
    for l in labs or []:
        name = str(l.get("name", "")).lower().strip()
        try:
            lab_map[name] = float(l.get("value"))
        except (TypeError, ValueError):
            pass

    def _find_lab(pattern: str) -> Optional[float]:
        for k, v in lab_map.items():
            if re.search(pattern, k):
                return v
        return None

    creat = _find_lab(r"creatinine")
    egfr = _find_lab(r"egfr")
    potassium = _find_lab(r"potassium|^k\b")
    alt = _find_lab(r"\balt\b|sgpt")
    ast = _find_lab(r"\bast\b|sgot")

    try:
        hr = float(vitals["hr"]) if vitals.get("hr") is not None else None
    except (TypeError, ValueError):
        hr = None
    try:
        sbp = float(vitals["bp_sys"]) if vitals.get("bp_sys") is not None else None
    except (TypeError, ValueError):
        sbp = None

    allergy_classes = [
        (r"penicillin|amoxicil|ampicil|augmentin|beta[- ]?lactam",
         r"amoxicil|ampicil|augmentin|penicillin|piperacillin|tazobactam|clavulan"),
        (r"sulfa|sulfonamide|cotrimoxazole|bactrim",
         r"sulfamethoxazole|trimethoprim|bactrim|sulfasalazine|furosemide"),
        (r"nsaid|ibuprofen|aspirin|naproxen|diclofenac",
         r"ibuprofen|naproxen|diclofenac|ketorolac|aspirin|indomethacin|celecoxib"),
        (r"cephalosporin|ceftriaxone|cefixime",
         r"ceftriaxone|cefixime|cephalexin|cefuroxime|cefepime"),
    ]

    for m in medicines:
        drug = str(m.get("drug_name", "")).strip()
        if not drug:
            continue
        ing_info = enrich_medication_ingredients(drug, m.get("active_ingredients"), m.get("drug_class"))
        dl = f"{drug} {ing_info['active_ingredients']}".lower()

        # 1. Allergy cross-check
        if allergy_txt and "no known" not in allergy_txt and "nkda" not in allergy_txt:
            if dl in allergy_txt:
                alerts.append({
                    "severity": "CRITICAL",
                    "category": "Allergy Match",
                    "drug": drug,
                    "message": f"Documented allergy directly references '{drug}' — verify immediately before dosing.",
                })
            else:
                for a_pat, d_pat in allergy_classes:
                    if re.search(a_pat, allergy_txt) and re.search(d_pat, dl):
                        alerts.append({
                            "severity": "CRITICAL",
                            "category": "Allergy Cross-Reactivity",
                            "drug": drug,
                            "message": f"Potential drug-class cross-reactivity between '{drug}' and recorded allergy ('{allergies}').",
                        })

        # 2. Renal impairment checks
        renal_impaired = (creat is not None and creat >= 1.5) or (egfr is not None and egfr < 35)
        if renal_impaired:
            if re.search(r"metformin", dl):
                alerts.append({
                    "severity": "CRITICAL",
                    "category": "Renal Contraindication",
                    "drug": drug,
                    "message": f"Metformin caution/contraindication with impaired renal marker (Creatinine={creat}, eGFR={egfr}): lactic acidosis risk.",
                })
            if re.search(r"ibuprofen|naproxen|diclofenac|ketorolac|gentamicin|vancomycin", dl):
                alerts.append({
                    "severity": "WARNING",
                    "category": "Nephrotoxicity Risk",
                    "drug": drug,
                    "message": f"Nephrotoxic agent '{drug}' flagged alongside abnormal renal function (Creatinine={creat}).",
                })

        # 3. Hyperkalemia checks
        if potassium is not None and potassium >= 5.2:
            if re.search(r"spironolactone|lisinopril|enalapril|ramipril|losartan|valsartan|telmisartan|potassium", dl):
                alerts.append({
                    "severity": "CRITICAL",
                    "category": "Electrolyte Interaction",
                    "drug": drug,
                    "message": f"Hyperkalemia (K+ {potassium} mmol/L) concurrent with potassium-retaining agent '{drug}'.",
                })

        # 4. Hepatic transaminase checks
        hepatic_elevated = (alt is not None and alt >= 120) or (ast is not None and ast >= 120)
        if hepatic_elevated and re.search(r"acetaminophen|paracetamol|atorvastatin|rosuvastatin|isoniazid|methotrexate", dl):
            alerts.append({
                "severity": "WARNING",
                "category": "Hepatic Caution",
                "drug": drug,
                "message": f"Elevated transaminases (ALT={alt}, AST={ast} U/L) with hepatically metabolized '{drug}'.",
            })

        # 5. Hemodynamic vital checks
        if re.search(r"metoprolol|atenolol|propranolol|bisoprolol|carvedilol|digoxin|diltiazem|verapamil", dl):
            if hr is not None and hr < 52:
                alerts.append({
                    "severity": "WARNING",
                    "category": "Bradycardia Precaution",
                    "drug": drug,
                    "message": f"Heart rate {int(hr)} bpm is bradycardic alongside nodal-blocking agent '{drug}'.",
                })
        if re.search(r"amlodipine|lisinopril|losartan|furosemide|nitroglycerin|metoprolol", dl):
            if sbp is not None and sbp < 95:
                alerts.append({
                    "severity": "WARNING",
                    "category": "Hypotension Precaution",
                    "drug": drug,
                    "message": f"Systolic BP {int(sbp)} mmHg is borderline hypotensive with antihypertensive/vasodilator '{drug}'.",
                })

    return alerts


def compute_clinical_calculators(
    patient: Optional[Dict[str, Any]],
    vitals: Dict[str, Any],
    labs: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Computes deterministic physiological indices: BMI, BSA, MAP, Shock Index, and qSOFA screen."""
    pat = patient or {}
    v = vitals or {}

    def _num(x):
        try:
            return float(x) if x is not None and x != "" else None
        except (TypeError, ValueError):
            return None

    h_cm = _num(pat.get("height_cm"))
    w_kg = _num(pat.get("weight_kg"))
    bmi = None
    bmi_cat = None
    bsa_m2 = None
    if h_cm and w_kg and h_cm > 40 and w_kg > 2:
        h_m = h_cm / 100.0
        bmi = round(w_kg / (h_m * h_m), 1)
        bmi_cat = (
            "Underweight" if bmi < 18.5 else
            "Normal" if bmi < 25.0 else
            "Overweight" if bmi < 30.0 else
            "Obese"
        )
        bsa_m2 = round(math.sqrt((h_cm * w_kg) / 3600.0), 2)

    sbp = _num(v.get("bp_sys"))
    dbp = _num(v.get("bp_dia"))
    hr = _num(v.get("hr"))
    rr = _num(v.get("rr"))

    map_mmhg = None
    map_status = None
    if sbp is not None and dbp is not None and sbp > 0 and dbp > 0:
        map_mmhg = round((sbp + 2.0 * dbp) / 3.0, 1)
        map_status = "LOW_PERFUSION" if map_mmhg < 65.0 else "HYPERTENSIVE" if map_mmhg > 105.0 else "NORMAL"

    shock_index = None
    shock_status = None
    if hr is not None and sbp is not None and sbp > 0:
        shock_index = round(hr / sbp, 2)
        shock_status = "ELEVATED_SHOCK_RISK" if shock_index >= 0.9 else "BORDERLINE" if shock_index >= 0.7 else "NORMAL"

    qsofa_points = 0
    if rr is not None and rr >= 22:
        qsofa_points += 1
    if sbp is not None and sbp <= 100:
        qsofa_points += 1

    # Check lab renal marker
    egfr = None
    creat = None
    for l in labs or []:
        lname = str(l.get("name", "")).lower()
        try:
            lval = float(l.get("value"))
        except (TypeError, ValueError):
            continue
        if "egfr" in lname:
            egfr = lval
        elif "creatinine" in lname:
            creat = lval

    renal_stage = None
    if egfr is not None:
        if egfr >= 90:
            renal_stage = "G1 Normal/High"
        elif egfr >= 60:
            renal_stage = "G2 Mildly Decreased"
        elif egfr >= 45:
            renal_stage = "G3a Mild-Moderate CKD"
        elif egfr >= 30:
            renal_stage = "G3b Moderate-Severe CKD"
        elif egfr >= 15:
            renal_stage = "G4 Severely Decreased"
        else:
            renal_stage = "G5 Kidney Failure"
    elif creat is not None and creat >= 1.5:
        renal_stage = f"Azotemia Alert (Cr {creat} mg/dL)"

    return {
        "bmi": bmi,
        "bmi_category": bmi_cat,
        "bsa_m2": bsa_m2,
        "map_mmhg": map_mmhg,
        "map_status": map_status,
        "shock_index": shock_index,
        "shock_status": shock_status,
        "qsofa_partial": qsofa_points,
        "renal_stage": renal_stage,
    }


GRADE_SCALE_DEFS = [
    {"grade": "A", "label": "Normal Priority", "color_hex": "#15803D", "bg_hex": "#ECFDF5", "border_hex": "#86EFAC"},
    {"grade": "B", "label": "Low Concern", "color_hex": "#0D9488", "bg_hex": "#F0FDFA", "border_hex": "#99F6E4"},
    {"grade": "C", "label": "Moderate Concern", "color_hex": "#CA8A04", "bg_hex": "#FEFCE8", "border_hex": "#FDE047"},
    {"grade": "D", "label": "Elevated Priority", "color_hex": "#EA580C", "bg_hex": "#FFF7ED", "border_hex": "#FDBA74"},
    {"grade": "E", "label": "Urgent Condition", "color_hex": "#DC2626", "bg_hex": "#FEF2F2", "border_hex": "#FCA5A5"},
    {"grade": "F", "label": "Severe / Critical", "color_hex": "#881337", "bg_hex": "#FFE4E6", "border_hex": "#FDA4AF"},
]


def compute_clinical_grade(
    news2: Dict[str, Any],
    calculators: Dict[str, Any],
    drug_alerts: List[Dict[str, str]],
    labs: List[Dict[str, Any]],
    runs: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Computes an unambiguous clinical acuity & severity grade on an A..F scale:
      A = Normal Priority / Optimal Baseline
      B = Low Concern / Mild Variation
      C = Moderate Concern
      D = Elevated Priority / Specialist Review
      E = Urgent Condition
      F = Severe / Critical Decompensation
    """
    score = int((news2 or {}).get("score") or 0)
    risk = str((news2 or {}).get("risk_level") or "LOW")
    si = (calculators or {}).get("shock_index")
    map_val = (calculators or {}).get("map_mmhg")

    crit_labs = [l for l in (labs or []) if l.get("critical")]
    abn_labs = [l for l in (labs or []) if l.get("flag") and not l.get("critical")]
    crit_drugs = [a for a in (drug_alerts or []) if a.get("severity") == "CRITICAL"]
    warn_drugs = [a for a in (drug_alerts or []) if a.get("severity") != "CRITICAL"]

    urgent_imaging = False
    priority_imaging = False
    for r in runs or []:
        res = r.get("result") or {}
        if r.get("key") == "MRI" and res.get("predicted_label") == "POSITIVE":
            urgent_imaging = True
        elif r.get("key") == "SKIN":
            pred = str(res.get("predicted_class", "")).lower()
            if any(w in pred for w in ("melanoma", "carcinoma", "bcc")):
                if float(res.get("confidence", 0)) >= 0.65:
                    urgent_imaging = True
                else:
                    priority_imaging = True
        elif r.get("key") == "XRAY":
            for pf in res.get("positive_findings") or []:
                if pf.get("urgent") or pf.get("severity") == "CRITICAL":
                    urgent_imaging = True
                elif pf.get("severity") in ("HIGH", "MODERATE"):
                    priority_imaging = True

    reasons: List[str] = []
    idx = 0  # 0=A .. 5=F

    if score >= 7 or (si is not None and si >= 1.0) or (map_val is not None and map_val < 65) or (urgent_imaging and (score >= 4 or len(crit_labs) >= 1)):
        idx = 5
        reasons.append("Critical multi-system instability / high-acuity NEWS2 or shock marker")
    elif score >= 5 or urgent_imaging or len(crit_labs) >= 1 or len(crit_drugs) >= 1:
        idx = 4
        if score >= 5:
            reasons.append(f"NEWS2 {score} ({risk})")
        if urgent_imaging:
            reasons.append("High-severity imaging finding")
        if crit_labs:
            reasons.append(f"{len(crit_labs)} critical laboratory biomarker(s)")
        if crit_drugs:
            reasons.append(f"{len(crit_drugs)} critical medication safety conflict(s)")
    elif risk == "LOW-MEDIUM" or priority_imaging or len(warn_drugs) >= 1:
        idx = 3
        if risk == "LOW-MEDIUM":
            reasons.append("Single extreme bedside vital parameter")
        if priority_imaging:
            reasons.append("Priority imaging pathology flagged")
        if warn_drugs:
            reasons.append("Drug-organ precaution triggered")
    elif score >= 3 or len(abn_labs) >= 3:
        idx = 2
        reasons.append(f"Moderate abnormality burden (NEWS2 {score}, {len(abn_labs)} abnormal labs)")
    elif score >= 1 or len(abn_labs) >= 1:
        idx = 1
        reasons.append(f"Minor vital/laboratory deviation (NEWS2 {score}, {len(abn_labs)} mild lab flag(s))")
    else:
        idx = 0
        reasons.append("All evaluated baseline vitals, biomarkers, and safety checks within normal priority")

    selected = GRADE_SCALE_DEFS[idx]
    return {
        **selected,
        "rationale": "; ".join(reasons),
        "scale": GRADE_SCALE_DEFS,
    }


def build_clinical_intelligence_bundle(
    vitals: Dict[str, Any],
    medicines: List[Dict[str, Any]],
    allergies: Optional[str],
    labs: List[Dict[str, Any]],
    runs: List[Dict[str, Any]],
    docs_meta: Optional[List[Dict[str, Any]]] = None,
    patient: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Combines NEWS2, A-F grade, drug safety alerts, physiological calculators, XAI/UQ consensus, and OCR fidelity."""
    news2 = compute_news2_score(vitals)
    drug_alerts = evaluate_drug_safety(medicines, allergies, labs, vitals)
    calculators = compute_clinical_calculators(patient, vitals, labs)
    clinical_grade = compute_clinical_grade(news2, calculators, drug_alerts, labs, runs)

    # Summarize XAI & Uncertainty across CNN runs
    cam_agreements: List[float] = []
    tiers: List[str] = []
    for r in runs or []:
        res = r.get("result") or {}
        xai = res.get("xai_summary") or {}
        uq = res.get("uncertainty") or {}
        if xai.get("cam_agreement_score") is not None:
            cam_agreements.append(float(xai["cam_agreement_score"]))
        if uq.get("reliability_tier"):
            tiers.append(uq["reliability_tier"])

    worst_tier = "HIGH_RELIABILITY"
    if "HIGH_UNCERTAINTY_REVIEW" in tiers:
        worst_tier = "HIGH_UNCERTAINTY_REVIEW"
    elif "MODERATE_CAUTION" in tiers:
        worst_tier = "MODERATE_CAUTION"

    # Summarize OCR quality across documents
    ocr_confs: List[float] = []
    ocr_grades: List[str] = []
    for dm in docs_meta or []:
        tel = (dm or {}).get("ocr_telemetry") or {}
        if tel.get("mean_confidence") is not None:
            ocr_confs.append(float(tel["mean_confidence"]))
        if tel.get("quality_grade"):
            ocr_grades.append(tel["quality_grade"])

    ocr_grade = "HIGH_FIDELITY"
    if "LOW_QUALITY_REVIEW" in ocr_grades:
        ocr_grade = "LOW_QUALITY_REVIEW"
    elif "MODERATE" in ocr_grades:
        ocr_grade = "MODERATE"

    return {
        "news2": news2,
        "clinical_grade": clinical_grade,
        "calculators": calculators,
        "drug_safety_alerts": drug_alerts,
        "xai_reliability": {
            "mean_cam_agreement": round(sum(cam_agreements) / len(cam_agreements), 4) if cam_agreements else None,
            "worst_uncertainty_tier": worst_tier if tiers else None,
            "models_evaluated": len(runs or []),
        },
        "ocr_fidelity": {
            "mean_confidence": round(sum(ocr_confs) / len(ocr_confs), 3) if ocr_confs else None,
            "quality_grade": ocr_grade if ocr_grades else None,
            "documents_scanned": len(docs_meta or []),
        },
    }
