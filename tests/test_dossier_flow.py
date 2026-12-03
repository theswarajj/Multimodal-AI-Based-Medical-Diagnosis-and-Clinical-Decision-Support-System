import io
import os
import sys
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.clinical_intelligence import compute_clinical_calculators, compute_clinical_grade, evaluate_drug_safety
from backend.clinical_dossier import build_structured_clinical_dossier
from backend.pharmacology import enrich_medication_ingredients
from backend.config import ADMIN_EMAIL, ADMIN_PASSWORD
from backend.main import app


client = TestClient(app)


def _doctor_headers():
    res = client.post(
        "/api/auth/doctor/login",
        json={"reg_number": "MC-2015-88412", "password": "DoctorSecure#1"},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_calculators_and_structured_dossier_parser():
    calcs = compute_clinical_calculators(
        patient={"height_cm": 170, "weight_kg": 75},
        vitals={"hr": 110, "bp_sys": 100, "bp_dia": 62, "rr": 24},
        labs=[{"name": "eGFR", "value": 28}],
    )
    assert calcs["bmi"] == 26.0
    assert calcs["bmi_category"] == "Overweight"
    assert calcs["bsa_m2"] is not None
    assert calcs["map_mmhg"] == 74.7
    assert calcs["shock_index"] == 1.1
    assert calcs["shock_status"] == "ELEVATED_SHOCK_RISK"
    assert "G4" in calcs["renal_stage"]

    mock_llm_detail = """
1. CLINICAL SNAPSHOT & PATHOPHYSIOLOGICAL CORRELATION
A 62-year-old male presents with acute fever, dyspnea, productive cough, hypotension (100/62 mmHg), and elevated shock index (1.10).

2. MULTIMODAL IMAGING & MULTI-SCALE XAI INTERPRETATION
Chest X-ray shows consolidation focus in lower-right lung zone with high Multi-CAM agreement and moderate epistemic stability.

3. LABORATORY BIOMARKERS, OCR DOCUMENTS & ORGAN-SYSTEM SYNTHESIS
Renal panel indicates acute kidney injury / CKD stage G4 (Creatinine 2.2 mg/dL, eGFR 28 mL/min) alongside leukocytosis and elevated CRP.

4. INTEGRATED CORRELATION & DIFFERENTIAL DIAGNOSIS REASONING
Findings correlate with community-acquired pneumonia complicated by sepsis-associated AKI.

5. AI-RECOMMENDED PHARMACOTHERAPY & PRESCRIPTION PLAN
Renally adjusted non-beta-lactam antimicrobial therapy is indicated due to documented Penicillin allergy and reduced eGFR.

6. DIAGNOSTIC WORKUP, STAGING & ACUTE MANAGEMENT PROTOCOL
Obtain blood cultures, repeat lactate, cautious isotonic crystalloid resuscitation, and pulmonology review.

7. MONITORING SCHEDULE, RED-FLAG RETURN PRECAUTIONS & LIMITATIONS
Monitor urine output, SpO2, blood pressure, and repeat BMP within 12-24 hours. Return for worsening dyspnea or confusion.

=== PRESCRIPTION_JSON ===
[
  {
    "drug_name": "Amoxicillin-Clavulanate",
    "dose": "875 mg",
    "route": "PO",
    "frequency": "Twice daily",
    "duration": "7 days",
    "indication": "Respiratory tract infection",
    "monitoring": "Rash / hypersensitivity",
    "rationale": "Broad-spectrum beta-lactam"
  },
  {
    "drug_name": "Azithromycin",
    "dose": "500 mg",
    "route": "PO / IV",
    "frequency": "Once daily",
    "duration": "5 days",
    "indication": "Atypical pneumonia coverage (non-beta-lactam)",
    "monitoring": "QTc interval & hepatic tolerance",
    "rationale": "Safe in Penicillin allergy and no renal adjustment required"
  }
]
=== END_PRESCRIPTION_JSON ===

=== DIFFERENTIAL_JSON ===
[
  {
    "diagnosis": "Community-Acquired Pneumonia with Sepsis-Associated AKI",
    "likelihood": "High",
    "supporting_features": "Consolidation on X-ray, fever, elevated CRP, eGFR 28",
    "exclusion_notes": "Pending sputum & blood culture confirmation",
    "confirmatory_test": "Sputum PCR, procalcitonin, serial chest radiograph"
  }
]
=== END_DIFFERENTIAL_JSON ===
"""
    mock_quick = (
        "- Urgent febrile hypoxemic pneumonia with NEWS2 >= 7 and elevated Shock Index (1.10).\n"
        "- Chest X-ray AI highlights right lower-zone consolidation with Multi-Scale XAI agreement.\n"
        "- Critical AKI risk: Creatinine 2.2 mg/dL, eGFR 28; avoid nephrotoxins and beta-lactams (Penicillin allergy).\n"
        "Next: Initiate monitored allergy-safe macrolide/levofloxacin renal regimen and urgent fluid/sepsis bundle."
    )

    dossier = build_structured_clinical_dossier(
        patient={"name": "Dossier Test", "age": 62, "sex": "Male", "height_cm": 170, "weight_kg": 75},
        vitals={"hr": 110, "bp_sys": 100, "bp_dia": 62, "rr": 24, "spo2": 90, "temp_c": 38.8},
        clinical={"chief_complaint": "Fever and dyspnea", "allergies": "Penicillin (anaphylaxis)"},
        docs_text="Creatinine 2.2 mg/dL",
        runs=[{"key": "XRAY", "filename": "cxr.png", "text": "Consolidation (89%)", "result": {"probabilities": {"Consolidation": 0.89}, "xai_summary": {"quadrant": "Lower-Right", "cam_agreement_score": 0.87}, "uncertainty": {"reliability_tier": "HIGH_RELIABILITY"}}}],
        labs=[{"name": "Creatinine", "value": 2.2, "unit": "mg/dL", "flag": "H", "critical": True}, {"name": "eGFR", "value": 28, "unit": "mL/min", "flag": "L", "critical": False}],
        triage={"level": "URGENT", "alerts": [{"level": "URGENT", "text": "Hypoxaemia SpO2 90%"}]},
        clinical_intelligence={"news2": {"score": 8, "risk_level": "HIGH", "parameters_evaluated": 5, "clinical_response": "Emergency team review"}, "calculators": calcs, "drug_safety_alerts": []},
        detailed_analysis=mock_llm_detail,
        quick_summary=mock_quick,
    )

    assert "PRESCRIPTION_JSON" not in dossier["clean_narrative"]
    assert len(dossier["sections"]) == 7
    assert len(dossier["differential_matrix"]) == 1
    rx_map = {r["drug_name"]: r for r in dossier["ai_prescriptions"]}
    assert rx_map["Amoxicillin-Clavulanate"]["safety_status"] == "CONTRAINDICATED"
    assert "AMOXICILLIN" in rx_map["Amoxicillin-Clavulanate"]["active_ingredients"].upper()
    assert rx_map["Azithromycin"]["safety_status"] == "SAFE_CHECKED"
    assert "AZITHROMYCIN" in rx_map["Azithromycin"]["active_ingredients"].upper()
    assert len(dossier["quick_read"]["bullets"]) >= 4
    assert "CONSULTING PHYSICIAN" in dossier["quick_read"]["doctor_consultation_note"].upper() or "ATTENDING" in dossier["quick_read"]["doctor_consultation_note"].upper()

    # Brand-name active ingredient enrichment must also catch hidden allergy cross-reactivity
    brand_ing = enrich_medication_ingredients("Augmentin 625mg")
    assert "Clavulanate" in brand_ing["active_ingredients"]
    brand_alerts = evaluate_drug_safety([{"drug_name": "Augmentin 625mg"}], "Penicillin", [], {})
    assert any(a["severity"] == "CRITICAL" for a in brand_alerts)

    print("[PASS] Physiological Calculators, 7-Section Parser, Differential Matrix & Deterministic AI Rx Safety Audit")


def test_linear_api_flow_and_min_5_page_pdf():
    headers = _doctor_headers()

    # 1. Step 1 Patient Intake
    pat_res = client.post(
        "/api/doctor/patients",
        json={
            "name": "Linear Flow Test",
            "age": 58,
            "sex": "Female",
            "height_cm": 162,
            "weight_kg": 68,
            "consent_confirmed": True,
            "temp_c": 38.5,
            "hr": 106,
            "bp_sys": 108,
            "bp_dia": 68,
            "spo2": 93,
            "rr": 22,
            "chief_complaint": "Progressive dyspnea and bilateral crackles",
            "allergies": "Penicillin",
            "medicines": [],
        },
        headers=headers,
    )
    assert pat_res.status_code == 200, pat_res.text
    case_id = pat_res.json()["patient"]["case_id"]

    # 2. Inline Stage 1 Update (PUT /cases/{id})
    upd_res = client.put(
        f"/api/doctor/cases/{case_id}",
        json={"hr": 112, "spo2": 91, "allergies": "Penicillin, Sulfa"},
        headers=headers,
    )
    assert upd_res.status_code == 200, upd_res.text
    assert upd_res.json()["clinical_intelligence"]["news2"]["score"] >= 5

    # 3. Stage 3 Multi-File Batch Document Upload (2 files at once)
    f1 = ("report1.txt", b"Serum Creatinine : 1.9 mg/dL\neGFR : 32 mL/min\nPotassium : 4.4 mmol/L\n", "text/plain")
    f2 = ("report2.txt", b"CRP : 62 mg/L\nTroponin I : 0.08 ng/mL\nImpression: Elevated inflammatory markers.\n", "text/plain")
    batch_res = client.post(
        f"/api/doctor/cases/{case_id}/upload-documents-batch",
        files=[("files", f1), ("files", f2)],
        data={"doc_kind": "report", "doctor_narration": "Multi-file external lab bundle"},
        headers=headers,
    )
    assert batch_res.status_code == 200, batch_res.text
    assert batch_res.json()["files_processed"] == 2
    assert batch_res.json()["total_labs_extracted"] >= 4

    # 4. Stage 4 Adopt Safe AI Prescriptions via Bulk Endpoint
    bulk_rx_res = client.post(
        f"/api/doctor/cases/{case_id}/medicines/bulk",
        json={
            "medicines": [
                {"drug_name": "Azithromycin", "dose": "500mg", "frequency": "Once daily", "duration": "5 days", "indication": "CAP coverage"}
            ]
        },
        headers=headers,
    )
    assert bulk_rx_res.status_code == 200, bulk_rx_res.text
    assert bulk_rx_res.json()["added_count"] == 1

    # 5. Workspace GET includes calculators, structured_dossier, documents, medicines
    ws_res = client.get(f"/api/doctor/cases/{case_id}", headers=headers)
    assert ws_res.status_code == 200, ws_res.text
    ws = ws_res.json()
    assert ws["clinical_intelligence"]["calculators"]["bmi"] is not None
    assert len(ws["structured_dossier"]["sections"]) == 7
    assert len(ws["documents"]) == 2
    assert len(ws["medicines"]) == 1

    # 5b. Stage 5 Doctor AI Review Gate: Accept AI & Suggest Changes -> Regenerate
    acc_res = client.post(
        f"/api/doctor/cases/{case_id}/regenerate-llm",
        json={"decision_mode": "accept"},
        headers=headers,
    )
    assert acc_res.status_code == 200, acc_res.text
    assert acc_res.json()["doctor_llm_review"]["status"] == "accepted_as_generated"

    rev_res = client.post(
        f"/api/doctor/cases/{case_id}/regenerate-llm",
        json={
            "decision_mode": "revise",
            "focus_area": "pharmacotherapy",
            "doctor_suggestions": "Also consider Levofloxacin with renal dose monitoring and highlight AKI risk.",
        },
        headers=headers,
    )
    assert rev_res.status_code == 200, rev_res.text
    rev_data = rev_res.json()
    assert rev_data["revision_count"] >= 1
    assert rev_data["doctor_llm_review"]["status"] == "regenerated_with_suggestions"
    rx_names_after = {r["drug_name"].upper(): r for r in rev_data["structured_dossier"]["ai_prescriptions"]}
    assert "LEVOFLOXACIN" in rx_names_after
    assert "LEVOFLOXACIN HEMIHYDRATE" in rx_names_after["LEVOFLOXACIN"]["active_ingredients"].upper()

    # 6. Stage 7 Compile & Download Certified >=6-Page PDF Report (with revised summary & active ingredients)
    pdf_gen_res = client.post(
        f"/api/doctor/cases/{case_id}/generate-pdf",
        json={
            "final_assessment": "Acute febrile respiratory syndrome with mild-moderate AKI; penicillin/sulfa avoided.",
            "management_plan": "Start Azithromycin 500mg PO OD x 5d; oxygen supplementation targeting SpO2 >= 94%; monitor renal profile.",
            "follow_up_date": "2026-12-09",
            "triage_level": "PRIORITY",
        },
        headers=headers,
    )
    assert pdf_gen_res.status_code == 200, pdf_gen_res.text

    pdf_dl = client.get(f"/api/doctor/cases/{case_id}/pdf", headers=headers)
    assert pdf_dl.status_code == 200
    doc = pymupdf.open(stream=pdf_dl.content, filetype="pdf")
    try:
        page_count = doc.page_count
        page1_txt = doc[0].get_text()
        page2_txt = doc[1].get_text() if page_count > 1 else ""
        page3_txt = doc[2].get_text() if page_count > 2 else ""
        all_pages = [doc[i].get_text() for i in range(page_count)]
        all_txt = "\n".join(all_pages)
    finally:
        doc.close()

    assert page_count >= 6, f"Expected >= 6 pages (2-page summary + detailed report), got {page_count}"
    assert "EXECUTIVE CLINICAL BRIEF" in page1_txt.upper() and "QUICK READ" in page1_txt.upper()
    assert "AZITHROMYCIN DIHYDRATE" in page1_txt.upper()
    assert "EXECUTIVE CLINICAL QUICK SUMMARY (PAGE 2 OF 2)" in page2_txt.upper()
    assert "DETAILED SPECIALIST REPORT" in page3_txt.upper()
    assert "PHARMACOTHERAPY PRESCRIPTION" in all_txt.upper()
    assert "AZITHROMYCIN" in all_txt.upper()
    assert "ACTIVE INGREDIENTS" in all_txt.upper()
    assert "REPORT1.TXT" in all_txt.upper() and "REPORT2.TXT" in all_txt.upper()
    assert "LEVOFLOXACIN HEMIHYDRATE" in all_txt.upper()
    assert "VERIFIED BY" in all_txt.upper()

    print(f"[PASS] Linear Stage API Flow, Batch Multi-File Upload, Bulk Rx Adoption & {page_count}-Page Clinical PDF Verified!")


def test_hospital_branding_grade_scale_and_watermark_pdf():
    # 1. Verify A-F Grading Scale endpoints
    g_normal = compute_clinical_grade({"score": 0, "risk_level": "LOW"}, {"shock_index": 0.6, "map_mmhg": 88}, [], [], [])
    assert g_normal["grade"] == "A"
    g_severe = compute_clinical_grade({"score": 9, "risk_level": "HIGH"}, {"shock_index": 1.25, "map_mmhg": 58}, [], [{"critical": True}], [])
    assert g_severe["grade"] == "F"

    # 2. Admin RBAC & Hospital Branding / Watermark Settings
    doc_headers = _doctor_headers()
    assert client.get("/api/admin/hospital-settings", headers=doc_headers).status_code == 403

    admin_login = client.post(
        "/api/auth/admin/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert admin_login.status_code == 200, admin_login.text
    adm_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    custom_settings = {
        "hospital_name": "Apollo Sentinel Tertiary Medical Center",
        "software_name": "SentinelMed Ultra",
        "software_tagline": "Next-Gen Autonomous Clinical & XAI Platform",
        "watermark_text": "SENTINELMED ULTRA • CONFIDENTIAL",
        "watermark_opacity": 0.14,
        "watermark_enabled": True,
        "verified_by_name": "National Clinical Quality Board",
    }
    try:
        put_res = client.put("/api/admin/hospital-settings", json=custom_settings, headers=adm_headers)
        assert put_res.status_code == 200, put_res.text
        saved = put_res.json()["settings"]
        assert saved["hospital_name"] == "Apollo Sentinel Tertiary Medical Center"
        assert saved["watermark_opacity"] == 0.14

        pub_res = client.get("/api/branding")
        assert pub_res.status_code == 200
        assert pub_res.json()["software_name"] == "SentinelMed Ultra"

        # Generate a case & PDF using custom branding + Grade F critical acuity
        pat_res = client.post(
            "/api/doctor/patients",
            json={
                "name": "Branding Grade Test",
                "age": 64,
                "sex": "Male",
                "consent_confirmed": True,
                "temp_c": 39.4,
                "hr": 135,
                "bp_sys": 84,
                "bp_dia": 54,
                "spo2": 88,
                "rr": 28,
                "chief_complaint": "Acute sepsis evaluation",
                "medicines": [{"drug_name": "Acetaminophen", "dose": "500mg", "frequency": "PRN", "duration": "3 days", "since_when": "Today", "indication": "Fever"}],
            },
            headers=doc_headers,
        )
        assert pat_res.status_code == 200, pat_res.text
        case_id = pat_res.json()["patient"]["case_id"]
        pdf_res = client.post(f"/api/doctor/cases/{case_id}/generate-pdf", headers=doc_headers)
        assert pdf_res.status_code == 200, pdf_res.text

        dl = client.get(f"/api/doctor/cases/{case_id}/pdf", headers=doc_headers)
        doc = pymupdf.open(stream=dl.content, filetype="pdf")
        try:
            assert doc.page_count >= 5
            p1 = doc[0].get_text().upper()
            assert "APOLLO SENTINEL TERTIARY MEDICAL CENTER" in p1
            assert "SENTINELMED ULTRA" in p1
            assert "NEXT-GEN AUTONOMOUS CLINICAL" in p1
            assert "GRADE F" in p1
            assert "NATIONAL CLINICAL QUALITY BOARD" in p1
            for page_idx in range(doc.page_count):
                ptxt = doc[page_idx].get_text().upper()
                assert "SENTINELMED ULTRA • CONFIDENTIAL" in ptxt
        finally:
            doc.close()
    finally:
        # Restore default clean institutional settings after verification
        client.put(
            "/api/admin/hospital-settings",
            json={
                "hospital_name": "ClinicalLens Multi-Specialty Medical Center",
                "software_name": "ClinicalLens AI",
                "software_tagline": "Local Privacy-First Multimodal Clinical Decision-Support & XAI Engine",
                "watermark_text": "ClinicalLens AI • Confidential Medical Record",
                "watermark_opacity": 0.06,
                "watermark_enabled": True,
                "verified_by_name": "Chief Medical Quality & Diagnostics Board",
            },
            headers=adm_headers,
        )

    print("[PASS] Admin Hospital Branding, Adjustable Full-Page Watermark, A-F Grading & Verified Seals Confirmed!")


if __name__ == "__main__":
    test_calculators_and_structured_dossier_parser()
    test_linear_api_flow_and_min_5_page_pdf()
    test_hospital_branding_grade_scale_and_watermark_pdf()
    print("\nALL ADVANCED DOSSIER, PRESCRIPTION, BATCH OCR, BRANDING & 5+ PAGE PDF TESTS PASSED!")
