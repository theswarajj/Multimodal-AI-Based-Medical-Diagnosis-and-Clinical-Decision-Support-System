import os
import shutil
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import OUTPUT_DIR
from backend.xai_engine import (
    MultiScaleXAI2D,
    MultiScaleXAI3D,
    analyze_saliency_map_2d,
    analyze_saliency_volume_3d,
    compute_uncertainty_metrics,
    save_xai_layer_overlays_2d,
)
from backend.clinical_intelligence import (
    build_clinical_intelligence_bundle,
    compute_news2_score,
    evaluate_drug_safety,
)
from backend.report_generator import _resolve_output_path, generate_pdf_report
import clinical_text


class _TinyCNN2D(nn.Module):
    def __init__(self, num_classes: int = 4):
        super().__init__()
        self.mid_block = nn.Sequential(
            nn.Conv2d(3, 8, kernel_size=3, padding=1),
            nn.ReLU(inplace=False),
        )
        self.deep_block = nn.Sequential(
            nn.Conv2d(8, 12, kernel_size=3, stride=2, padding=1),
            nn.ReLU(inplace=False),
        )
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.fc = nn.Linear(12, num_classes)

    def forward(self, x):
        h = self.mid_block(x)
        h = self.deep_block(h)
        out = self.pool(h).flatten(1)
        return self.fc(out)


class _TinyCNN3D(nn.Module):
    def __init__(self, num_classes: int = 2):
        super().__init__()
        self.mid_block = nn.Sequential(
            nn.Conv3d(4, 6, kernel_size=3, padding=1),
            nn.ReLU(inplace=False),
        )
        self.deep_block = nn.Sequential(
            nn.Conv3d(6, 8, kernel_size=3, stride=2, padding=1),
            nn.ReLU(inplace=False),
        )
        self.pool = nn.AdaptiveAvgPool3d(1)
        self.fc = nn.Linear(8, num_classes)

    def forward(self, x):
        h = self.mid_block(x)
        h = self.deep_block(h)
        out = self.pool(h).flatten(1)
        return self.fc(out)


def test_xai_2d_and_layers():
    torch.manual_seed(7)
    model = _TinyCNN2D().eval()
    xai = MultiScaleXAI2D(model, deep_layer=model.deep_block, mid_layer=model.mid_block)
    x = torch.randn(1, 3, 64, 64)
    maps, cls_idx = xai.generate(x, target_class=None, out_size=(64, 64))
    xai.remove_hooks()

    assert 0 <= cls_idx < 4
    for key in ("gradcam_pp", "hirescam", "layercam", "fusion"):
        assert key in maps, f"Missing 2D XAI map key: {key}"
        arr = maps[key]
        assert arr.shape == (64, 64)
        assert float(arr.min()) >= 0.0 - 1e-5 and float(arr.max()) <= 1.0 + 1e-5

    summary = analyze_saliency_map_2d(maps)
    for k in ("focus_coverage_pct", "localization_pattern", "peak_coords", "quadrant", "cam_agreement_score", "bboxes", "methods"):
        assert k in summary, f"Missing 2D summary key: {k}"
    assert 0.0 <= summary["cam_agreement_score"] <= 1.0

    with tempfile.TemporaryDirectory() as tmpdir:
        base_rgb = np.full((64, 64, 3), 180, dtype=np.uint8)
        saved = save_xai_layer_overlays_2d(base_rgb, maps, summary, tmpdir, "unit2d")
        for layer_key in ("original", "gradcam_pp", "hirescam", "layercam", "contours"):
            assert layer_key in saved and os.path.exists(saved[layer_key]), f"Missing overlay PNG: {layer_key}"

    print("[PASS] 2D MultiScaleXAI (Grad-CAM++, HiResCAM, LayerCAM, Fusion) & layer overlays")


def test_xai_3d_and_uncertainty():
    torch.manual_seed(11)
    model = _TinyCNN3D().eval()
    xai = MultiScaleXAI3D(model, deep_layer=model.deep_block, mid_layer=model.mid_block)
    x3d = torch.randn(1, 4, 16, 16, 16)
    maps3d, cls_idx = xai.generate(x3d, target_class=1, out_shape=(16, 16, 16))
    xai.remove_hooks()

    assert cls_idx == 1
    for key in ("gradcam_pp", "hirescam", "layercam", "fusion"):
        assert key in maps3d
        assert maps3d[key].shape == (16, 16, 16)
        assert float(maps3d[key].min()) >= 0.0 - 1e-5 and float(maps3d[key].max()) <= 1.0 + 1e-5

    vol_sum = analyze_saliency_volume_3d(maps3d)
    for k in ("focus_volume_pct", "peak_voxel", "anatomical_focus", "laterality", "cam_agreement_score", "methods"):
        assert k in vol_sum

    low_var = np.array([
        [0.92, 0.04, 0.04],
        [0.91, 0.05, 0.04],
        [0.93, 0.03, 0.04],
        [0.90, 0.06, 0.04],
    ])
    uq_high = compute_uncertainty_metrics(low_var, task_type="multiclass")
    assert uq_high["reliability_tier"] == "HIGH_RELIABILITY"
    assert uq_high["confidence_stability"] > 0.85

    high_var = np.array([
        [0.85, 0.15],
        [0.25, 0.75],
        [0.70, 0.30],
        [0.35, 0.65],
    ])
    uq_low = compute_uncertainty_metrics(high_var, task_type="multilabel", target_idx=0)
    assert uq_low["reliability_tier"] == "HIGH_UNCERTAINTY_REVIEW"

    print("[PASS] 3D MultiScaleXAI & Epistemic/Aleatoric Uncertainty Quantification")


def test_ocr_cv_biomarkers_and_entities():
    sample_report = (
        "PATIENT MEDICATIONS: Amoxicillin 500mg BID, Metformin 500mg daily\n"
        "ALLERGIES: Penicillin (rash)\n"
        "VITALS: BP 142/88 mmHg, HR 96 bpm, SpO2 94%\n"
        "Serum Creatinine : 2.1 mg/dL\n"
        "eGFR : 28 mL/min\n"
        "Potassium : 5.8 mmol/L\n"
        "Troponin I : 0.42 ng/mL\n"
        "D-Dimer : 1150 ng/mL\n"
        "Albumin : 3.0 g/dL\n"
        "CRP : 48.5 mg/L\n"
        "HbA1c : 8.4 %\n"
        "Impression: Acute kidney injury with elevated inflammatory and cardiac markers.\n"
    )
    labs = clinical_text.parse_labs(sample_report, sex="Male")
    names = {l["name"]: l for l in labs}
    for expected in ("Serum Creatinine", "eGFR", "Potassium", "Troponin I", "D-Dimer", "Albumin", "CRP", "HbA1c"):
        assert expected in names, f"Missing expanded analyte: {expected} (parsed={list(names.keys())})"
    assert names["Serum Creatinine"]["flag"] == "H"
    assert names["eGFR"]["flag"] == "L"
    assert names["Potassium"]["flag"] == "H"

    entities = clinical_text.extract_clinical_entities(sample_report)
    assert len(entities.get("medications", [])) >= 1
    assert len(entities.get("allergies", [])) >= 1
    assert len(entities.get("vitals_mentions", [])) >= 1
    assert len(entities.get("impressions", [])) >= 1

    # Synthetic skewed & unevenly shaded lab slip to exercise CV preprocessing + dual-pass OCR telemetry
    with tempfile.TemporaryDirectory() as tmpdir:
        canvas = np.full((420, 900, 3), 245, dtype=np.uint8)
        # Add subtle illumination gradient across the sheet
        grad = np.linspace(0.75, 1.0, 900, dtype=np.float32)[None, :, None]
        canvas = np.clip(canvas.astype(np.float32) * grad, 0, 255).astype(np.uint8)
        lines = [
            "CLINICAL LABORATORY REPORT",
            "Serum Creatinine : 1.9 mg/dL",
            "Potassium : 5.6 mmol/L",
            "Hemoglobin : 10.2 g/dL",
        ]
        for idx, line in enumerate(lines):
            cv2.putText(canvas, line, (60, 85 + idx * 75), cv2.FONT_HERSHEY_SIMPLEX, 1.05, (20, 20, 20), 2, cv2.LINE_AA)
        # Rotate slightly (4 degrees) to exercise morphological deskew
        M = cv2.getRotationMatrix2D((450, 210), 4.0, 1.0)
        skewed = cv2.warpAffine(canvas, M, (900, 420), borderValue=(240, 240, 240))
        img_path = os.path.join(tmpdir, "synthetic_lab.png")
        cv2.imwrite(img_path, skewed)

        text_out, method, tel = clinical_text.extract_text_detailed(img_path)
        assert method == "ocr-cv"
        assert "mean_confidence" in tel and "quality_grade" in tel
        assert "preprocessing_steps" in tel and len(tel["preprocessing_steps"]) >= 1
        assert "low_confidence_lines" in tel
        assert len(text_out.strip()) > 10, f"OCR extracted unexpected empty text: {text_out!r}"

    print("[PASS] CV-Preprocessed OCR Telemetry, 35+ Biomarkers & Entity Extraction")


def test_clinical_intelligence_and_safety():
    news2 = compute_news2_score({
        "rr": 26,
        "spo2": 90,
        "bp_sys": 88,
        "hr": 132,
        "temp_c": 39.2,
    })
    assert news2["risk_level"] == "HIGH"
    assert news2["score"] >= 10
    assert news2["parameters_evaluated"] == 5

    alerts = evaluate_drug_safety(
        medicines=[
            {"drug_name": "Amoxicillin 500mg"},
            {"drug_name": "Metformin 500mg"},
            {"drug_name": "Spironolactone 25mg"},
        ],
        allergies="Penicillin",
        labs=[
            {"name": "Creatinine", "value": 2.1},
            {"name": "eGFR", "value": 28},
            {"name": "Potassium", "value": 5.8},
        ],
        vitals={"hr": 48, "bp_sys": 88},
    )
    categories = {a["category"] for a in alerts}
    assert "Allergy Cross-Reactivity" in categories, categories
    assert "Renal Contraindication" in categories, categories
    assert "Electrolyte Interaction" in categories, categories
    assert any(a["severity"] == "CRITICAL" for a in alerts)

    bundle = build_clinical_intelligence_bundle(
        vitals={"rr": 26, "spo2": 90, "bp_sys": 88, "hr": 132, "temp_c": 39.2},
        medicines=[{"drug_name": "Amoxicillin 500mg"}],
        allergies="Penicillin",
        labs=[{"name": "Creatinine", "value": 2.1}],
        runs=[{"result": {"xai_summary": {"cam_agreement_score": 0.84}, "uncertainty": {"reliability_tier": "MODERATE_CAUTION"}}}],
        docs_meta=[{"ocr_telemetry": {"mean_confidence": 0.94, "quality_grade": "HIGH_FIDELITY"}}],
    )
    assert bundle["xai_reliability"]["mean_cam_agreement"] == 0.84
    assert bundle["xai_reliability"]["worst_uncertainty_tier"] == "MODERATE_CAUTION"
    assert bundle["ocr_fidelity"]["quality_grade"] == "HIGH_FIDELITY"

    print("[PASS] Deterministic NEWS2 Acuity & Drug-Allergy/Lab Safety Engine")


def test_pdf_report_with_xai_and_intel():
    test_xai_dir = Path(OUTPUT_DIR) / "_test_xai_pdf"
    generated_pdf = None
    try:
        test_xai_dir.mkdir(parents=True, exist_ok=True)
        dummy_rgb = np.full((128, 128, 3), 120, dtype=np.uint8)
        maps = {
            "gradcam_pp": np.linspace(0, 1, 128 * 128, dtype=np.float32).reshape(128, 128),
            "hirescam": np.linspace(0, 1, 128 * 128, dtype=np.float32).reshape(128, 128),
            "layercam": np.linspace(0, 1, 128 * 128, dtype=np.float32).reshape(128, 128),
            "fusion": np.linspace(0, 1, 128 * 128, dtype=np.float32).reshape(128, 128),
        }
        summary = analyze_saliency_map_2d(maps)
        saved = save_xai_layer_overlays_2d(dummy_rgb, maps, summary, str(test_xai_dir), "xray_unit")

        layers_urls = {k: f"/outputs/_test_xai_pdf/{Path(v).name}" for k, v in saved.items()}
        assert os.path.exists(_resolve_output_path(layers_urls["contours"]))

        report_payload = {
            "case_code": "CASE-TEST-XAI-001",
            "doctor_name": "Dr. Test Clinician",
            "doctor_reg": "MC-9999",
            "hospital": "ClinicalLens Verification Unit",
            "patient": {"name": "Test Patient", "patient_code": "PT-900", "age": 54, "sex": "Male", "blood_group": "O+"},
            "vitals": {"rr": 22, "spo2": 92, "bp_sys": 98, "hr": 108, "temp_c": 38.4},
            "chief_complaint": "Fever and dyspnea",
            "onset_duration": "3 days",
            "allergies": "Penicillin",
            "medicines": [{"drug_name": "Amoxicillin", "dose": "500mg", "frequency": "BID", "duration": "5d", "indication": "Infection"}],
            "labs": [{"name": "Creatinine", "value": "2.1", "unit": "mg/dL", "ref": "0.7 - 1.3", "flag": "HIGH", "critical": True}],
            "triage_level": "HIGH",
            "runs": [
                {
                    "key": "XRAY",
                    "filename": "chest_pa.png",
                    "text": "Consolidation detected with Grad-CAM++ + LayerCAM consensus.",
                    "figures": [layers_urls["contours"]],
                    "result": {
                        "xai_summary": summary,
                        "uncertainty": {"passes": 4, "epistemic_std": 0.032, "predictive_entropy": 0.31, "confidence_stability": 0.904, "reliability_tier": "HIGH_RELIABILITY"},
                        "xai_layers": layers_urls,
                    },
                }
            ],
            "documents": [
                {
                    "filename": "lab_report.png",
                    "method": "ocr-cv",
                    "ocr_telemetry": {"mean_confidence": 0.942, "quality_grade": "HIGH_FIDELITY", "preprocessing_steps": ["deskew_4deg", "clahe_contrast"]},
                    "entities": {"medications": ["Amoxicillin 500mg"], "allergies": ["Penicillin"], "vitals_mentions": ["SpO2 92%"], "impressions": ["AKI stage 1"]},
                }
            ],
            "clinical_intelligence": build_clinical_intelligence_bundle(
                vitals={"rr": 22, "spo2": 92, "bp_sys": 98, "hr": 108, "temp_c": 38.4},
                medicines=[{"drug_name": "Amoxicillin"}],
                allergies="Penicillin",
                labs=[{"name": "Creatinine", "value": 2.1}],
                runs=[],
                docs_meta=[{"ocr_telemetry": {"mean_confidence": 0.942, "quality_grade": "HIGH_FIDELITY"}}],
            ),
            "quick_summary": "High acuity respiratory + AKI workup with Penicillin cross-reactivity alert.",
            "detailed_analysis": "Full multimodal correlation complete.",
            "decision": {
                "ai_recommendation_status": "ACCEPTED",
                "follow_up_date": "2026-12-10",
                "final_assessment": "Switch antibiotic class and repeat BMP.",
                "management_plan": "Avoid beta-lactams; hydrate cautiously.",
                "signed_at": "2026-12-02 15:55",
            },
        }

        generated_pdf = generate_pdf_report(report_payload, version=99)
        assert os.path.exists(generated_pdf)
        with open(generated_pdf, "rb") as f:
            hdr = f.read(5)
        assert hdr == b"%PDF-"
        size_kb = os.path.getsize(generated_pdf) / 1024.0
        assert size_kb > 8.0, f"PDF surprisingly small ({size_kb:.1f} KB) - images may not have embedded!"
        print(f"[PASS] PDF Report with embedded XAI strips & clinical intelligence ({size_kb:.1f} KB)")
    finally:
        if test_xai_dir.exists():
            shutil.rmtree(test_xai_dir, ignore_errors=True)
        if generated_pdf and os.path.exists(generated_pdf):
            os.remove(generated_pdf)


if __name__ == "__main__":
    test_xai_2d_and_layers()
    test_xai_3d_and_uncertainty()
    test_ocr_cv_biomarkers_and_entities()
    test_clinical_intelligence_and_safety()
    test_pdf_report_with_xai_and_intel()
    print("\nALL XAI, OCR, CLINICAL INTELLIGENCE & PDF REPORT TESTS PASSED!")
