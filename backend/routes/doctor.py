import os
import io
import json
import time
import uuid
import shutil
import datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, UploadFile, File, Form, Query
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import desc

from backend.database import get_db
from backend.models import (
    User, DoctorProfile, Patient, Case, Upload, Document, LabValue,
    Medicine, AnalysisRun, Report, DoctorDecision, Message, MessageRecipient, AuditLog
)
from backend.security import create_audit_log
from backend.routes.auth import get_current_user
from backend.queue_manager import queue_manager
from backend.pipeline_adapter import (
    extract_document_text, extract_typed_text, parse_raw_labs,
    execute_model_inference, compute_triage, generate_medgemma_summary,
    regenerate_medgemma_with_suggestions, compute_clinical_intelligence, compose_structured_dossier
)
import clinical_text as ct
from backend.branding import get_hospital_settings_dict
from backend.clinical_dossier import apply_doctor_suggestions_to_dossier, build_report_source_points
from backend.pharmacology import enrich_medication_ingredients
from backend.report_generator import generate_pdf_report
from backend.config import UPLOAD_DIR, REPORTS_DIR

router = APIRouter(prefix="/api/doctor", tags=["doctor"])

IMAGING_UPLOAD_DIR = UPLOAD_DIR / "imaging"
DOCS_UPLOAD_DIR = UPLOAD_DIR / "documents"
for p in [IMAGING_UPLOAD_DIR, DOCS_UPLOAD_DIR]:
    p.mkdir(parents=True, exist_ok=True)


def require_doctor(user: User = Depends(get_current_user)) -> DoctorProfile:
    if user.role != "doctor" or not user.doctor_profile:
        raise HTTPException(status_code=403, detail="Doctor credentials required")
    return user.doctor_profile


def _build_medicine_orm(case_id: int, item: Dict[str, Any], default_since: str = "") -> Medicine:
    """Create a Medicine ORM row with deterministic INN active-ingredient and class enrichment."""
    name = str(item.get("drug_name") or "").strip()
    meta = enrich_medication_ingredients(name, item.get("active_ingredients"), item.get("drug_class"))
    return Medicine(
        case_id=case_id,
        drug_name=name,
        active_ingredients=meta["active_ingredients"],
        drug_class=meta["drug_class"],
        dose=str(item.get("dose") or "").strip(),
        frequency=str(item.get("frequency") or "").strip(),
        duration=str(item.get("duration") or "").strip(),
        since_when=str(item.get("since_when") or default_since).strip(),
        indication=str(item.get("indication") or "").strip(),
    )


def _serialize_medicine(m: Medicine, include_id: bool = True) -> Dict[str, Any]:
    """Serialize a Medicine ORM row with live fallback ingredient enrichment for legacy rows."""
    meta = enrich_medication_ingredients(m.drug_name, m.active_ingredients, m.drug_class)
    out = {
        "drug_name": m.drug_name,
        "active_ingredients": meta["active_ingredients"],
        "drug_class": meta["drug_class"],
        "clinical_note": meta["clinical_note"],
        "dose": m.dose,
        "frequency": m.frequency,
        "duration": m.duration,
        "since_when": m.since_when,
        "indication": m.indication,
    }
    if include_id:
        out["id"] = m.id
    return out
    if user.doctor_profile.status != "APPROVED":
        raise HTTPException(status_code=403, detail=f"Doctor account is {user.doctor_profile.status.lower()}")
    return user.doctor_profile


# =============================================================================
#  SCHEMAS
# =============================================================================

class CreatePatientStep1(BaseModel):
    name: str
    dob: Optional[str] = None
    age: int
    sex: str
    blood_group: Optional[str] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    phone: Optional[str] = None
    consent_confirmed: bool = True

    # Step 2 Vitals
    temp_c: Optional[float] = None
    hr: Optional[float] = None
    bp_sys: Optional[int] = None
    bp_dia: Optional[int] = None
    spo2: Optional[float] = None
    rr: Optional[float] = None

    # Step 3 Clinical History
    chief_complaint: Optional[str] = None
    onset_duration: Optional[str] = None
    associated_symptoms: Optional[str] = None
    past_history: Optional[str] = None
    family_history: Optional[str] = None
    allergies: Optional[str] = None
    lifestyle: Optional[str] = None
    modality_questions: Optional[Dict[str, Any]] = {}
    doctor_question: Optional[str] = None

    # Step 4 Medicines
    medicines: Optional[List[Dict[str, Any]]] = []


class TypedDocumentRequest(BaseModel):
    text: str
    doc_kind: str = "report"
    doctor_narration: Optional[str] = None


class EditDocumentTextRequest(BaseModel):
    text: str
    doctor_narration: Optional[str] = None


class EditLabValueRequest(BaseModel):
    name: str
    value: float
    unit: Optional[str] = ""
    ref_range: Optional[str] = ""
    flag: Optional[str] = ""
    is_critical: Optional[bool] = False


class DoctorDecisionRequest(BaseModel):
    final_assessment: str
    management_plan: str
    follow_up_date: Optional[str] = None
    ai_recommendation_status: str = "ACCEPTED"  # 'ACCEPTED', 'MODIFIED', 'REJECTED'
    ai_status_reason: Optional[str] = None
    sign_off: bool = True


class MessageReplyRequest(BaseModel):
    reply_text: str


class DoctorSendMessageRequest(BaseModel):
    title: str
    content: str
    priority: Optional[str] = "NORMAL"
    category: Optional[str] = "CLINICAL_QUERY"


class UpdateCaseIntakeRequest(BaseModel):
    age: Optional[int] = None
    sex: Optional[str] = None
    blood_group: Optional[str] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    phone: Optional[str] = None
    temp_c: Optional[float] = None
    hr: Optional[float] = None
    bp_sys: Optional[int] = None
    bp_dia: Optional[int] = None
    spo2: Optional[float] = None
    rr: Optional[float] = None
    chief_complaint: Optional[str] = None
    onset_duration: Optional[str] = None
    associated_symptoms: Optional[str] = None
    past_history: Optional[str] = None
    family_history: Optional[str] = None
    allergies: Optional[str] = None
    lifestyle: Optional[str] = None
    doctor_question: Optional[str] = None
    modality_questions: Optional[Dict[str, Any]] = None


class BulkMedicinesRequest(BaseModel):
    medicines: List[Dict[str, Any]]
    replace_existing: bool = False


# =============================================================================
#  DASHBOARD & PATIENTS (Row-Level Security: Only doctor's own records)
# =============================================================================

def _fetch_patient_case_summaries(
    db: DBSession,
    patient_ids: List[int],
    include_modalities: bool = False,
) -> Tuple[Dict[int, Any], Dict[int, int], Dict[int, List[str]]]:
    """Batch-fetches latest case metadata, case counts, and modalities in <=2 SQL queries."""
    latest_by_patient: Dict[int, Any] = {}
    counts_by_patient: Dict[int, int] = {}
    modalities_by_case: Dict[int, List[str]] = {}
    if not patient_ids:
        return latest_by_patient, counts_by_patient, modalities_by_case

    case_rows = (
        db.query(Case.id, Case.patient_id, Case.triage_level, Case.case_code, Case.created_at)
        .filter(Case.patient_id.in_(patient_ids))
        .order_by(desc(Case.created_at), desc(Case.id))
        .all()
    )
    for row in case_rows:
        counts_by_patient[row.patient_id] = counts_by_patient.get(row.patient_id, 0) + 1
        if row.patient_id not in latest_by_patient:
            latest_by_patient[row.patient_id] = row

    if include_modalities and latest_by_patient:
        latest_case_ids = [c.id for c in latest_by_patient.values()]
        seen_mods: Dict[int, set] = {}
        for case_id, modality in (
            db.query(Upload.case_id, Upload.modality)
            .filter(Upload.case_id.in_(latest_case_ids))
            .all()
        ):
            bag = seen_mods.setdefault(case_id, set())
            if modality not in bag:
                bag.add(modality)
                modalities_by_case.setdefault(case_id, []).append(modality)

    return latest_by_patient, counts_by_patient, modalities_by_case


@router.get("/dashboard")
def get_doctor_dashboard(
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    urgent_cases_count = db.query(Case).filter(Case.doctor_id == doc.id, Case.triage_level == "URGENT").count()
    awaiting_review = db.query(Case).filter(Case.doctor_id == doc.id, Case.status == "COMPLETED").count()
    active_analyses = db.query(Case).filter(Case.doctor_id == doc.id, Case.status.in_(["QUEUED", "ANALYZING"])).count()
    
    unread_messages = db.query(MessageRecipient).filter(
        MessageRecipient.doctor_id == doc.id,
        MessageRecipient.status.in_(["SENT", "DELIVERED"])
    ).count()

    recent_patients = db.query(Patient).filter(Patient.doctor_id == doc.id).order_by(desc(Patient.created_at)).limit(5).all()
    latest_by_patient, _, _ = _fetch_patient_case_summaries(db, [p.id for p in recent_patients])

    patients_summary = []
    for p in recent_patients:
        last_case = latest_by_patient.get(p.id)
        patients_summary.append({
            "id": p.id,
            "patient_code": p.patient_code,
            "name": p.name,
            "age": p.age,
            "sex": p.sex,
            "triage_level": last_case.triage_level if last_case else "ROUTINE",
            "last_case_code": last_case.case_code if last_case else None,
            "created_at": p.created_at.isoformat()
        })

    return {
        "doctor_name": doc.full_name,
        "specialty": doc.specialty,
        "urgent_cases_count": urgent_cases_count,
        "cases_awaiting_review": awaiting_review,
        "analyses_in_progress": active_analyses,
        "unread_admin_messages": unread_messages,
        "recent_patients": patients_summary,
        "allowed_models": json.loads(doc.allowed_models) if doc.allowed_models else ["SKIN", "XRAY", "MRI"],
        "daily_case_limit": doc.daily_case_limit,
    }


@router.get("/patients")
def list_patients(
    search: Optional[str] = None,
    triage: Optional[str] = None,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    query = db.query(Patient).filter(Patient.doctor_id == doc.id)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter((Patient.name.ilike(s)) | (Patient.patient_code.ilike(s)))

    patients = query.order_by(desc(Patient.created_at)).all()
    latest_by_patient, counts_by_patient, modalities_by_case = _fetch_patient_case_summaries(
        db, [p.id for p in patients], include_modalities=True
    )

    results = []
    for p in patients:
        last_case = latest_by_patient.get(p.id)
        triage_lvl = last_case.triage_level if last_case else "ROUTINE"
        if triage and triage != "ALL" and triage_lvl != triage:
            continue

        modalities = modalities_by_case.get(last_case.id, []) if last_case else []

        results.append({
            "id": p.id,
            "patient_code": p.patient_code,
            "name": p.name,
            "age": p.age,
            "sex": p.sex,
            "blood_group": p.blood_group,
            "triage_level": triage_lvl,
            "modalities": modalities,
            "case_count": counts_by_patient.get(p.id, 0),
            "created_at": p.created_at.isoformat(),
            "latest_case_id": last_case.id if last_case else None,
            "latest_case_code": last_case.case_code if last_case else None
        })
    return results


@router.post("/patients")
def create_patient(
    payload: CreatePatientStep1,
    request: Request,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    # Auto-generate unique Patient Code
    count_today = db.query(Patient).count() + 1
    year = datetime.datetime.now().year
    patient_code = f"PT-{year}-{count_today:04d}"

    patient = Patient(
        doctor_id=doc.id,
        patient_code=patient_code,
        name=payload.name.strip(),
        dob=payload.dob,
        age=payload.age,
        sex=payload.sex,
        blood_group=payload.blood_group,
        height_cm=payload.height_cm,
        weight_kg=payload.weight_kg,
        phone=payload.phone,
        consent_confirmed=payload.consent_confirmed
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)

    # Automatically create the initial clinical case
    case_code = f"CS-{datetime.datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    vitals_data = {
        "temp_c": payload.temp_c,
        "hr": payload.hr,
        "bp_sys": payload.bp_sys,
        "bp_dia": payload.bp_dia,
        "spo2": payload.spo2,
        "rr": payload.rr
    }

    case = Case(
        patient_id=patient.id,
        doctor_id=doc.id,
        case_code=case_code,
        chief_complaint=payload.chief_complaint,
        onset_duration=payload.onset_duration,
        associated_symptoms=payload.associated_symptoms,
        past_history=payload.past_history,
        family_history=payload.family_history,
        allergies=payload.allergies,
        lifestyle=payload.lifestyle,
        modality_questions=json.dumps(payload.modality_questions or {}),
        doctor_question=payload.doctor_question,
        vitals=json.dumps(vitals_data),
        status="DRAFT"
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    # Add structured medicines if provided
    for m in payload.medicines or []:
        if str(m.get("drug_name") or "").strip():
            db.add(_build_medicine_orm(case.id, m))
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="DOCTOR_CREATED_PATIENT",
        actor_id=doc.user_id, actor_role="doctor",
        target_type="Patient", target_id=str(patient.id),
        details={"patient_code": patient.patient_code, "case_code": case.case_code},
        ip_address=ip
    )

    return {
        "status": "success",
        "patient": {
            "id": patient.id,
            "patient_code": patient.patient_code,
            "name": patient.name,
            "case_id": case.id,
            "case_code": case.case_code
        }
    }


@router.get("/patients/{id}")
def get_patient_detail(
    id: int,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    patient = db.query(Patient).filter(Patient.id == id, Patient.doctor_id == doc.id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found")

    cases_data = []
    for c in patient.cases:
        cases_data.append({
            "id": c.id,
            "case_code": c.case_code,
            "triage_level": c.triage_level,
            "status": c.status,
            "chief_complaint": c.chief_complaint,
            "uploads_count": len(c.uploads),
            "created_at": c.created_at.isoformat()
        })

    return {
        "id": patient.id,
        "patient_code": patient.patient_code,
        "name": patient.name,
        "dob": patient.dob,
        "age": patient.age,
        "sex": patient.sex,
        "blood_group": patient.blood_group,
        "height_cm": patient.height_cm,
        "weight_kg": patient.weight_kg,
        "phone": patient.phone,
        "cases": cases_data,
        "created_at": patient.created_at.isoformat()
    }


# =============================================================================
#  PATIENT WORKSPACE & CASE MULTIMODAL DATA
# =============================================================================

@router.get("/cases/{id}")
def get_case_workspace(
    id: int,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Clinical case not found")

    # Uploads (Skin, X-ray, MRI)
    uploads_data = []
    for u in case.uploads:
        uploads_data.append({
            "id": u.id,
            "filename": u.filename,
            "modality": u.modality,
            "body_site": u.body_site,
            "view": u.view,
            "doctor_narration": u.doctor_narration,
            "file_size": u.file_size,
            "file_url": f"/uploads/imaging/{Path(u.file_path).name}",
            "created_at": u.created_at.isoformat()
        })

    # Documents & extracted labs + OCR telemetry
    docs_data = []
    docs_meta_list = []
    for d in case.documents:
        labs = [
            {
                "id": l.id,
                "name": l.name,
                "value": l.value,
                "unit": l.unit,
                "ref_range": l.ref_range,
                "flag": l.flag,
                "is_critical": l.is_critical,
                "ref_source": l.ref_source
            }
            for l in d.lab_values
        ]
        meta = {}
        if d.ocr_meta_json:
            try:
                meta = json.loads(d.ocr_meta_json)
            except Exception:
                meta = {}
        if not meta.get("entities") and d.extracted_text:
            meta["entities"] = ct.extract_clinical_entities(d.extracted_text)
        docs_meta_list.append(meta)
        docs_data.append({
            "id": d.id,
            "filename": d.filename,
            "kind": d.doc_kind,
            "extracted_text": d.extracted_text,
            "extraction_method": d.extraction_method,
            "ocr_telemetry": meta.get("ocr_telemetry"),
            "entities": meta.get("entities"),
            "doctor_narration": d.doctor_narration,
            "file_url": f"/uploads/documents/{Path(d.file_path).name}" if d.file_path else None,
            "labs": labs,
            "created_at": d.created_at.isoformat()
        })

    # Medicines
    medicines_data = [_serialize_medicine(m, include_id=True) for m in case.medicines]

    # Analysis results if completed
    analysis_data = None
    parsed_result_json = {}
    if case.analysis_run:
        ar = case.analysis_run
        parsed_result_json = json.loads(ar.result_json) if ar.result_json else {}
        analysis_data = {
            "status": ar.status,
            "queue_position": ar.queue_position,
            "timings": json.loads(ar.timings_json) if ar.timings_json else {},
            "results": parsed_result_json,
            "detailed_analysis": ar.detailed_analysis,
            "quick_summary": ar.quick_summary,
            "error_message": ar.error_message,
            "doctor_llm_review": parsed_result_json.get("doctor_llm_review"),
            "llm_revision_history": parsed_result_json.get("llm_revision_history", []),
            "completed_at": ar.completed_at.isoformat() if ar.completed_at else None
        }

    # Live Clinical Intelligence Bundle (reuse cached result_json snapshot when present)
    vitals_dict = json.loads(case.vitals) if case.vitals else {}
    labs_flat = [
        {
            "name": l.name,
            "value": l.value,
            "unit": l.unit,
            "ref": l.ref_range,
            "flag": l.flag,
            "critical": l.is_critical,
        }
        for l in case.lab_values
    ]
    clin_intel = parsed_result_json.get("clinical_intelligence")
    if not clin_intel:
        clin_intel = compute_clinical_intelligence(
            vitals_dict,
            medicines_data,
            case.allergies,
            labs_flat,
            parsed_result_json.get("runs", []),
            docs_meta_list,
            patient={
                "age": case.patient.age,
                "sex": case.patient.sex,
                "height_cm": case.patient.height_cm,
                "weight_kg": case.patient.weight_kg,
            },
        )

    triage_alerts_list = json.loads(case.triage_alerts) if case.triage_alerts else []
    structured_dossier = parsed_result_json.get("structured_dossier")
    if not structured_dossier or not (structured_dossier.get("quick_read") or {}).get("doctor_consultation_note"):
        docs_text_all = "\n\n".join(d.extracted_text for d in case.documents if d.extracted_text)
        structured_dossier = compose_structured_dossier(
            patient={
                "name": case.patient.name,
                "age": case.patient.age,
                "sex": case.patient.sex,
                "height_cm": case.patient.height_cm,
                "weight_kg": case.patient.weight_kg,
            },
            vitals=vitals_dict,
            clinical={
                "chief_complaint": case.chief_complaint,
                "onset_duration": case.onset_duration,
                "associated_symptoms": case.associated_symptoms,
                "past_history": case.past_history,
                "family_history": case.family_history,
                "allergies": case.allergies,
                "lifestyle": case.lifestyle,
                "doctor_question": case.doctor_question,
            },
            docs_text=docs_text_all,
            runs=parsed_result_json.get("runs", []),
            labs=labs_flat,
            triage={"level": case.triage_level, "alerts": triage_alerts_list},
            clinical_intelligence=clin_intel,
            detailed_analysis=analysis_data.get("detailed_analysis") if analysis_data else None,
            quick_summary=analysis_data.get("quick_summary") if analysis_data else None,
            documents=docs_data,
            medicines=medicines_data,
            doctor_name=case.doctor.full_name if case.doctor else doc.full_name,
        )
    elif not structured_dossier.get("report_attributions"):
        structured_dossier["report_attributions"] = build_report_source_points(
            docs_data, parsed_result_json.get("runs", [])
        )

    # Decision
    decision_data = None
    if case.decision:
        cd = case.decision
        decision_data = {
            "final_assessment": cd.final_assessment,
            "management_plan": cd.management_plan,
            "follow_up_date": cd.follow_up_date,
            "ai_recommendation_status": cd.ai_recommendation_status,
            "ai_status_reason": cd.ai_status_reason,
            "is_signed_off": cd.is_signed_off,
            "signed_at": cd.signed_at.isoformat() if cd.signed_at else None
        }

    reports_list = [
        {
            "id": r.id,
            "version": r.version,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in sorted(case.reports or [], key=lambda x: x.version)
    ]

    return {
        "id": case.id,
        "case_code": case.case_code,
        "doctor": {
            "full_name": case.doctor.full_name if case.doctor else doc.full_name,
            "reg_number": case.doctor.reg_number if case.doctor else doc.reg_number,
        },
        "patient": {
            "id": case.patient.id,
            "patient_code": case.patient.patient_code,
            "name": case.patient.name,
            "age": case.patient.age,
            "sex": case.patient.sex,
            "blood_group": case.patient.blood_group,
            "height_cm": case.patient.height_cm,
            "weight_kg": case.patient.weight_kg,
            "phone": case.patient.phone,
        },
        "vitals": vitals_dict,
        "clinical_history": {
            "chief_complaint": case.chief_complaint,
            "onset_duration": case.onset_duration,
            "associated_symptoms": case.associated_symptoms,
            "past_history": case.past_history,
            "family_history": case.family_history,
            "allergies": case.allergies,
            "lifestyle": case.lifestyle,
            "doctor_question": case.doctor_question,
            "modality_questions": json.loads(case.modality_questions) if case.modality_questions else {}
        },
        "triage_level": case.triage_level,
        "triage_alerts": triage_alerts_list,
        "clinical_intelligence": clin_intel,
        "structured_dossier": structured_dossier,
        "branding": get_hospital_settings_dict(db),
        "status": case.status,
        "uploads": uploads_data,
        "documents": docs_data,
        "medicines": medicines_data,
        "analysis": analysis_data,
        "decision": decision_data,
        "reports": reports_list,
        "has_report": bool(case.reports)
    }


@router.put("/cases/{id}")
def update_case_intake(
    id: int,
    payload: UpdateCaseIntakeRequest,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    """Updates patient biometrics, bedside vitals, and clinical history in-place during Stage 1."""
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Clinical case not found")

    if payload.age is not None: case.patient.age = payload.age
    if payload.sex is not None: case.patient.sex = payload.sex
    if payload.blood_group is not None: case.patient.blood_group = payload.blood_group
    if payload.height_cm is not None: case.patient.height_cm = payload.height_cm
    if payload.weight_kg is not None: case.patient.weight_kg = payload.weight_kg
    if payload.phone is not None: case.patient.phone = payload.phone

    vitals_data = json.loads(case.vitals) if case.vitals else {}
    for k in ("temp_c", "hr", "bp_sys", "bp_dia", "spo2", "rr"):
        val = getattr(payload, k)
        if val is not None:
            vitals_data[k] = val
    case.vitals = json.dumps(vitals_data)

    for field in (
        "chief_complaint", "onset_duration", "associated_symptoms",
        "past_history", "family_history", "allergies", "lifestyle", "doctor_question"
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(case, field, val)
    if payload.modality_questions is not None:
        case.modality_questions = json.dumps(payload.modality_questions)

    runs_data = []
    if case.analysis_run and case.analysis_run.result_json:
        runs_data = json.loads(case.analysis_run.result_json).get("runs", [])
    triage_result, clin_intel = _refresh_case_clinical_state(db, case, runs_data, run=case.analysis_run)
    db.commit()

    return {
        "status": "success",
        "triage": triage_result,
        "clinical_intelligence": clin_intel,
        "message": "Patient intake & vitals updated successfully",
    }


@router.post("/cases/{id}/upload-imaging")
def upload_imaging(
    id: int,
    file: UploadFile = File(...),
    modality: str = Form(...),
    body_site: Optional[str] = Form(None),
    view: Optional[str] = Form(None),
    doctor_narration: Optional[str] = Form(None),
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    mod_key = modality.upper()
    if mod_key not in ["SKIN", "XRAY", "MRI"]:
        raise HTTPException(status_code=400, detail="Invalid modality (must be SKIN, XRAY, or MRI)")

    safe_ext = os.path.splitext(file.filename)[1].lower()
    fname = f"{mod_key.lower()}_{uuid.uuid4().hex[:12]}{safe_ext}"
    target = IMAGING_UPLOAD_DIR / fname

    with open(target, "wb") as f:
        shutil.copyfileobj(file.file, f)

    fsize = os.path.getsize(target)

    upload_rec = Upload(
        case_id=case.id,
        file_path=str(target),
        filename=file.filename,
        modality=mod_key,
        body_site=body_site,
        view=view,
        doctor_narration=doctor_narration,
        file_size=fsize,
        mime_type=file.content_type
    )
    db.add(upload_rec)
    db.commit()
    db.refresh(upload_rec)

    return {
        "status": "success",
        "upload_id": upload_rec.id,
        "filename": upload_rec.filename,
        "modality": upload_rec.modality,
        "file_url": f"/uploads/imaging/{fname}"
    }


def _stage_document_upload(file: UploadFile) -> Tuple[str, Path]:
    """Saves an uploaded clinical document to disk and returns (orig_name, saved_path)."""
    orig_name = file.filename or "document"
    safe_ext = os.path.splitext(orig_name)[1].lower()
    fname = f"doc_{uuid.uuid4().hex[:12]}{safe_ext}"
    target = DOCS_UPLOAD_DIR / fname
    with open(target, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return orig_name, target


def _persist_extracted_document(
    db: DBSession,
    case: Case,
    orig_name: str,
    target: Path,
    extracted: Dict[str, Any],
    doc_kind: str = "report",
    doctor_narration: Optional[str] = None,
    commit: bool = True,
) -> Dict[str, Any]:
    """Persists an extracted document and its parsed lab values inside the caller's session."""
    ocr_meta = {
        "ocr_telemetry": extracted.get("ocr_telemetry"),
        "entities": extracted.get("entities"),
    }
    doc_rec = Document(
        case_id=case.id,
        file_path=str(target),
        filename=orig_name,
        doc_kind=extracted.get("kind", doc_kind),
        extracted_text=extracted.get("text", ""),
        extraction_method=extracted.get("method", "local"),
        ocr_meta_json=json.dumps(ocr_meta),
        doctor_narration=doctor_narration
    )
    db.add(doc_rec)
    db.flush()

    labs = extracted.get("labs", [])
    for l in labs:
        db.add(LabValue(
            case_id=case.id,
            document_id=doc_rec.id,
            name=l["name"],
            value=l["value"],
            unit=l["unit"],
            ref_range=l["ref"],
            ref_low=l.get("ref_low"),
            ref_high=l.get("ref_high"),
            flag=l.get("flag", ""),
            is_critical=l.get("critical", False),
            ref_source=l.get("ref_source")
        ))
    if commit:
        db.commit()
        db.refresh(doc_rec)

    return {
        "document_id": doc_rec.id,
        "filename": doc_rec.filename,
        "extracted_chars": len(doc_rec.extracted_text),
        "labs_count": len(labs),
        "extraction_method": doc_rec.extraction_method,
        "ocr_telemetry": extracted.get("ocr_telemetry"),
        "entities": extracted.get("entities"),
    }


def _ingest_single_document(
    db: DBSession,
    case: Case,
    file: UploadFile,
    doc_kind: str = "report",
    doctor_narration: Optional[str] = None,
) -> Dict[str, Any]:
    """Saves, extracts OCR/PDF/DOCX text, parses labs & clinical entities for one file."""
    orig_name, target = _stage_document_upload(file)
    sex_letter = "M" if case.patient.sex == "Male" else "F" if case.patient.sex == "Female" else None
    extracted = extract_document_text(str(target), sex_letter)
    return _persist_extracted_document(
        db,
        case,
        orig_name=orig_name,
        target=target,
        extracted=extracted,
        doc_kind=doc_kind,
        doctor_narration=doctor_narration,
        commit=True,
    )


@router.post("/cases/{id}/upload-document")
def upload_document(
    id: int,
    file: UploadFile = File(...),
    doc_kind: str = Form("report"),
    doctor_narration: Optional[str] = Form(None),
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    res = _ingest_single_document(db, case, file, doc_kind=doc_kind, doctor_narration=doctor_narration)
    return {"status": "success", **res}


@router.post("/cases/{id}/upload-documents-batch")
def upload_documents_batch(
    id: int,
    files: List[UploadFile] = File(...),
    doc_kind: str = Form("report"),
    doctor_narration: Optional[str] = Form(None),
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    """Ingests multiple PDFs, photos, scans, DOCX, CSV, or TXT reports in parallel OCR workers."""
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if not files:
        raise HTTPException(status_code=400, detail="No document files provided")

    sex_letter = "M" if case.patient.sex == "Male" else "F" if case.patient.sex == "Female" else None
    staged = [_stage_document_upload(f) for f in files]

    if len(staged) == 1:
        extracted_list = [extract_document_text(str(staged[0][1]), sex_letter)]
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(staged))) as pool:
            extracted_list = list(pool.map(lambda item: extract_document_text(str(item[1]), sex_letter), staged))

    results = []
    total_labs = 0
    for (orig_name, target), extracted in zip(staged, extracted_list):
        item = _persist_extracted_document(
            db,
            case,
            orig_name=orig_name,
            target=target,
            extracted=extracted,
            doc_kind=doc_kind,
            doctor_narration=doctor_narration,
            commit=False,
        )
        total_labs += item.get("labs_count", 0)
        results.append(item)

    runs_data = []
    if case.analysis_run and case.analysis_run.result_json:
        runs_data = json.loads(case.analysis_run.result_json).get("runs", [])
    _refresh_case_clinical_state(db, case, runs_data, run=case.analysis_run)
    db.commit()

    return {
        "status": "success",
        "files_processed": len(results),
        "total_labs_extracted": total_labs,
        "documents": results,
    }


@router.post("/cases/{id}/typed-document")
def add_typed_document(
    id: int,
    payload: TypedDocumentRequest,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    sex_letter = "M" if case.patient.sex == "Male" else "F" if case.patient.sex == "Female" else None
    extracted = extract_typed_text(payload.text, sex_letter)

    ocr_meta = {
        "ocr_telemetry": extracted.get("ocr_telemetry"),
        "entities": extracted.get("entities"),
    }
    doc_rec = Document(
        case_id=case.id,
        filename="Physician Clinical Notes",
        doc_kind=payload.doc_kind,
        extracted_text=payload.text,
        extraction_method="typed",
        ocr_meta_json=json.dumps(ocr_meta),
        doctor_narration=payload.doctor_narration
    )
    db.add(doc_rec)
    db.commit()
    db.refresh(doc_rec)

    for l in extracted.get("labs", []):
        lab_rec = LabValue(
            case_id=case.id,
            document_id=doc_rec.id,
            name=l["name"],
            value=l["value"],
            unit=l["unit"],
            ref_range=l["ref"],
            flag=l.get("flag", ""),
            is_critical=l.get("critical", False),
            ref_source=l.get("ref_source")
        )
        db.add(lab_rec)
    db.commit()

    return {
        "status": "success",
        "document_id": doc_rec.id,
        "labs_count": len(extracted.get("labs", []))
    }


@router.put("/cases/{id}/documents/{doc_id}")
def edit_document_text(
    id: int,
    doc_id: int,
    payload: EditDocumentTextRequest,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    document = db.query(Document).filter(Document.id == doc_id, Document.case_id == id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    document.extracted_text = payload.text
    if payload.doctor_narration is not None:
        document.doctor_narration = payload.doctor_narration
    db.commit()
    return {"status": "success", "message": "Document text updated"}


@router.put("/cases/{id}/labs/{lab_id}")
def edit_lab_value(
    id: int,
    lab_id: int,
    payload: EditLabValueRequest,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    lab = db.query(LabValue).filter(LabValue.id == lab_id, LabValue.case_id == id).first()
    if not lab:
        raise HTTPException(status_code=404, detail="Lab value not found")

    lab.name = payload.name
    lab.value = payload.value
    lab.unit = payload.unit
    lab.ref_range = payload.ref_range
    lab.flag = payload.flag
    lab.is_critical = payload.is_critical
    db.commit()
    return {"status": "success", "message": "Lab value corrected"}


# =============================================================================
#  MEDICINES TABLE
# =============================================================================

@router.post("/cases/{id}/medicines")
def add_medicine(
    id: int,
    data: Dict[str, Any],
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    med = _build_medicine_orm(case.id, data)
    db.add(med)
    db.commit()
    db.refresh(med)
    return {"status": "success", "medicine_id": med.id, "active_ingredients": med.active_ingredients, "drug_class": med.drug_class}


@router.post("/cases/{id}/medicines/bulk")
def add_medicines_bulk(
    id: int,
    payload: BulkMedicinesRequest,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    """Adopts multiple AI-recommended or prescribed drugs into the active case medication chart."""
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    if payload.replace_existing:
        db.query(Medicine).filter(Medicine.case_id == case.id).delete()
        db.commit()

    existing_names = {
        m.drug_name.lower().strip()
        for m in db.query(Medicine).filter(Medicine.case_id == case.id).all()
    }
    added = 0
    for item in payload.medicines or []:
        name = str(item.get("drug_name", "")).strip()
        if not name or name.lower() in existing_names:
            continue
        db.add(_build_medicine_orm(case.id, item, default_since="AI Recommended"))
        existing_names.add(name.lower())
        added += 1

    runs_data = []
    if case.analysis_run and case.analysis_run.result_json:
        runs_data = json.loads(case.analysis_run.result_json).get("runs", [])
    triage_result, clin_intel = _refresh_case_clinical_state(db, case, runs_data, run=case.analysis_run)
    db.commit()

    return {
        "status": "success",
        "added_count": added,
        "triage": triage_result,
        "clinical_intelligence": clin_intel,
    }


@router.delete("/cases/{id}/medicines/{med_id}")
def delete_medicine(
    id: int,
    med_id: int,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    med = db.query(Medicine).filter(Medicine.id == med_id, Medicine.case_id == id).first()
    if not med:
        raise HTTPException(status_code=404, detail="Medicine record not found")
    db.delete(med)
    db.commit()
    return {"status": "success", "message": "Medicine removed"}


# =============================================================================
#  ANALYSIS RUN & SSE STREAMING
# =============================================================================

@router.post("/cases/{id}/run-analysis")
def run_case_analysis(
    id: int,
    modalities: Optional[List[str]] = Query(None),
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    if not (case.uploads or case.documents or case.chief_complaint or case.lab_values):
        raise HTTPException(status_code=400, detail="Cannot run analysis: provide patient complaint, documents, or diagnostic images first")

    # Enqueue in single-worker hardware queue
    pos = queue_manager.enqueue_case(case.case_code, modalities or [])
    case.status = "QUEUED"
    db.commit()

    return {
        "status": "queued",
        "case_code": case.case_code,
        "queue_position": pos,
        "message": f"Case enqueued for AI analysis at queue position {pos}"
    }


@router.get("/cases/{id}/analysis-stream")
async def analysis_events_stream(
    id: int,
    request: Request,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    subscriber_queue = queue_manager.subscribe(case.case_code)

    async def event_generator():
        try:
            # Yield initial status
            q_stat = queue_manager.get_queue_status(case.case_code)
            yield f"event: queue_update\ndata: {json.dumps(q_stat)}\n\n"

            while True:
                if await request.is_disconnected():
                    break
                try:
                    # Wait for next event from worker
                    msg = await asyncio.wait_for(subscriber_queue.get(), timeout=15.0)
                    yield f"event: {msg['event']}\ndata: {json.dumps(msg['data'])}\n\n"
                    if msg['event'] in ["complete", "error"]:
                        break
                except asyncio.TimeoutError:
                    # Keep-alive heartbeat comment
                    yield ": ping\n\n"
        finally:
            queue_manager.unsubscribe(case.case_code, subscriber_queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"}
    )


# =============================================================================
#  DOCTOR DECISION & PDF REPORT
# =============================================================================

@router.post("/cases/{id}/decision")
def submit_doctor_decision(
    id: int,
    payload: DoctorDecisionRequest,
    request: Request,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    decision = case.decision
    now = datetime.datetime.utcnow()
    if not decision:
        decision = DoctorDecision(
            case_id=case.id,
            doctor_id=doc.id,
            final_assessment=payload.final_assessment,
            management_plan=payload.management_plan,
            follow_up_date=payload.follow_up_date,
            ai_recommendation_status=payload.ai_recommendation_status,
            ai_status_reason=payload.ai_status_reason,
            is_signed_off=payload.sign_off,
            signed_at=now if payload.sign_off else None
        )
        db.add(decision)
    else:
        decision.final_assessment = payload.final_assessment
        decision.management_plan = payload.management_plan
        decision.follow_up_date = payload.follow_up_date
        decision.ai_recommendation_status = payload.ai_recommendation_status
        decision.ai_status_reason = payload.ai_status_reason
        decision.is_signed_off = payload.sign_off
        if payload.sign_off and not decision.signed_at:
            decision.signed_at = now

    case.status = "SIGNED" if payload.sign_off else "DECIDED"
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="DOCTOR_SIGNED_OFF_DECISION",
        actor_id=doc.user_id, actor_role="doctor",
        target_type="DoctorDecision", target_id=str(decision.id),
        details={"case_code": case.case_code, "status": payload.ai_recommendation_status},
        ip_address=ip
    )

    return {"status": "success", "message": "Clinical decision saved and locked for reporting."}


class GeneratePdfCustomRequest(BaseModel):
    final_assessment: Optional[str] = None
    management_plan: Optional[str] = None
    detailed_analysis: Optional[str] = None
    quick_summary: Optional[str] = None
    triage_level: Optional[str] = None
    follow_up_date: Optional[str] = None


class RegenerateLlmRequest(BaseModel):
    decision_mode: str = "revise"  # "accept" ("go with AI") | "revise" ("regenerate as per suggestions")
    doctor_suggestions: Optional[str] = None
    focus_area: Optional[str] = "all"


@router.post("/cases/{id}/regenerate-llm")
def regenerate_case_llm_output(
    id: int,
    payload: RegenerateLlmRequest,
    request: Request,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db),
):
    """
    Doctor-in-the-loop AI review stage:
      - decision_mode == 'accept': clinician approves current AI synthesis directly
      - decision_mode == 'revise': clinician enters suggestions and regenerates dossier/Rx via
        MedGemma (or grounded deterministic refinement when local Ollama is offline).
    """
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    mode = str(payload.decision_mode or "revise").strip().lower()
    suggestions = str(payload.doctor_suggestions or "").strip()
    focus = str(payload.focus_area or "all").strip().lower()

    if mode == "revise" and not suggestions:
        raise HTTPException(status_code=400, detail="Please enter specific clinical change suggestions before regenerating, or select 'Go with AI Output'.")

    run = case.analysis_run
    if not run:
        run = AnalysisRun(case_id=case.id, status="COMPLETED", completed_at=datetime.datetime.utcnow())
        db.add(run)
        db.commit()
        db.refresh(run)

    existing_result = json.loads(run.result_json) if run.result_json else {"runs": [], "triage": {}}
    runs_data = existing_result.get("runs", [])
    vitals_dict = json.loads(case.vitals) if case.vitals else {}
    labs_list = [
        {"name": l.name, "value": l.value, "unit": l.unit, "ref": l.ref_range, "flag": l.flag, "critical": l.is_critical}
        for l in case.lab_values
    ]
    meds_list = [_serialize_medicine(m, include_id=False) for m in case.medicines]
    docs_text_all = "\n\n".join(d.extracted_text for d in case.documents if d.extracted_text)
    docs_meta_list = []
    docs_summary_rows = []
    for d in case.documents:
        meta = {}
        if d.ocr_meta_json:
            try:
                meta = json.loads(d.ocr_meta_json)
            except Exception:
                meta = {}
        docs_meta_list.append(meta)
        docs_summary_rows.append({
            "filename": d.filename,
            "extraction_method": d.extraction_method,
            "extracted_text": d.extracted_text,
            "ocr_telemetry": meta.get("ocr_telemetry"),
            "entities": meta.get("entities"),
            "labs": [{"name": lv.name, "value": lv.value, "unit": lv.unit, "flag": lv.flag, "critical": lv.is_critical} for lv in d.lab_values],
        })

    patient_dict = {
        "name": case.patient.name,
        "age": case.patient.age,
        "sex": case.patient.sex,
        "height_cm": case.patient.height_cm,
        "weight_kg": case.patient.weight_kg,
    }
    clinical_dict = {
        "chief_complaint": case.chief_complaint,
        "onset_duration": case.onset_duration,
        "duration": case.onset_duration,
        "associated_symptoms": case.associated_symptoms,
        "symptoms": case.associated_symptoms,
        "past_history": case.past_history,
        "history": case.past_history,
        "medications": ", ".join(m.drug_name for m in case.medicines),
        "allergies": case.allergies,
        "family_history": case.family_history,
        "lifestyle": case.lifestyle,
        "doctor_question": case.doctor_question,
        "modality_questions": json.loads(case.modality_questions) if case.modality_questions else {},
    }

    triage_result = compute_triage(vitals_dict, runs_data, labs_list)
    clin_intel = compute_clinical_intelligence(
        vitals_dict, meds_list, case.allergies, labs_list, runs_data, docs_meta_list, patient=patient_dict
    )

    history = list(existing_result.get("llm_revision_history") or [])
    used_live_llm = False
    llm_error = None
    now_iso = datetime.datetime.utcnow().isoformat()

    if mode == "accept":
        dossier = compose_structured_dossier(
            patient=patient_dict,
            vitals=vitals_dict,
            clinical=clinical_dict,
            docs_text=docs_text_all,
            runs=runs_data,
            labs=labs_list,
            triage=triage_result,
            clinical_intelligence=clin_intel,
            detailed_analysis=run.detailed_analysis,
            quick_summary=run.quick_summary,
            documents=docs_summary_rows,
            medicines=meds_list,
            doctor_name=doc.full_name,
        )
        review_state = {
            "status": "accepted_as_generated",
            "focus_area": "all",
            "suggestions": suggestions or "Approved AI consultation synthesis without changes.",
            "revision_count": len(history),
            "reviewed_at": now_iso,
            "reviewed_by": doc.full_name,
        }
    else:
        detail_new, quick_new, llm_err = regenerate_medgemma_with_suggestions(
            patient=patient_dict,
            vitals=vitals_dict,
            clinical=clinical_dict,
            docs_text=docs_text_all,
            runs=runs_data,
            triage=triage_result,
            clinical_intelligence=clin_intel,
            previous_detail=run.detailed_analysis,
            doctor_suggestions=suggestions,
            focus_area=focus,
            doctor_name=doc.full_name,
        )
        llm_error = llm_err
        if detail_new and detail_new.strip():
            used_live_llm = True
            dossier = compose_structured_dossier(
                patient=patient_dict,
                vitals=vitals_dict,
                clinical=clinical_dict,
                docs_text=docs_text_all,
                runs=runs_data,
                labs=labs_list,
                triage=triage_result,
                clinical_intelligence=clin_intel,
                detailed_analysis=detail_new,
                quick_summary=quick_new or run.quick_summary,
                documents=docs_summary_rows,
                medicines=meds_list,
                doctor_name=doc.full_name,
            )
            run.detailed_analysis = detail_new
            run.quick_summary = quick_new or "\n".join(f"- {b}" for b in (dossier.get("quick_read") or {}).get("bullets", []))
        else:
            rev_detail, rev_quick, dossier = apply_doctor_suggestions_to_dossier(
                existing_detail=run.detailed_analysis,
                existing_quick=run.quick_summary,
                doctor_suggestions=suggestions,
                focus_area=focus,
                patient=patient_dict,
                vitals=vitals_dict,
                clinical=clinical_dict,
                docs_text=docs_text_all,
                runs=runs_data,
                labs=labs_list,
                triage=triage_result,
                clinical_intelligence=clin_intel,
                documents=docs_summary_rows,
                medicines=meds_list,
                doctor_name=doc.full_name,
            )
            run.detailed_analysis = rev_detail
            run.quick_summary = rev_quick

        history.append({
            "revision": len(history) + 1,
            "mode": "revise",
            "focus_area": focus,
            "suggestions": suggestions,
            "used_live_llm": used_live_llm,
            "timestamp": now_iso,
            "doctor_name": doc.full_name,
        })
        review_state = {
            "status": "regenerated_with_suggestions",
            "focus_area": focus,
            "suggestions": suggestions,
            "used_live_llm": used_live_llm,
            "revision_count": len(history),
            "reviewed_at": now_iso,
            "reviewed_by": doc.full_name,
        }

    existing_result["runs"] = runs_data
    existing_result["triage"] = triage_result
    existing_result["clinical_intelligence"] = clin_intel
    existing_result["structured_dossier"] = dossier
    existing_result["doctor_llm_review"] = review_state
    existing_result["llm_revision_history"] = history

    run.status = "COMPLETED"
    run.result_json = json.dumps(existing_result)
    run.error_message = llm_error
    run.completed_at = datetime.datetime.utcnow()
    case.triage_level = triage_result["level"]
    case.triage_alerts = json.dumps(triage_result["alerts"])
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db,
        action="DOCTOR_LLM_ACCEPTED" if mode == "accept" else "DOCTOR_LLM_REGENERATED",
        actor_id=doc.user_id,
        actor_role="doctor",
        target_type="Case",
        target_id=str(case.id),
        details={"case_code": case.case_code, "focus_area": focus, "revision_count": len(history), "used_live_llm": used_live_llm},
        ip_address=ip,
    )

    return {
        "status": "success",
        "decision_mode": mode,
        "used_live_llm": used_live_llm,
        "llm_error": llm_error,
        "revision_count": len(history),
        "doctor_llm_review": review_state,
        "llm_revision_history": history,
        "detailed_analysis": run.detailed_analysis,
        "quick_summary": run.quick_summary,
        "structured_dossier": dossier,
        "triage": triage_result,
        "clinical_intelligence": clin_intel,
    }
    doctor_narration: Optional[str] = None


def _refresh_case_clinical_state(
    db: DBSession,
    case: Case,
    runs_data: list,
    run: Optional[AnalysisRun] = None,
) -> tuple[dict, dict]:
    """Recompute triage and clinical intelligence bundle and persist to case/run."""
    vitals = json.loads(case.vitals) if case.vitals else {}
    labs_rows = db.query(LabValue).filter(LabValue.case_id == case.id).all()
    meds_rows = db.query(Medicine).filter(Medicine.case_id == case.id).all()
    docs_rows = db.query(Document).filter(Document.case_id == case.id).all()

    labs_data = [
        {"name": l.name, "value": l.value, "unit": l.unit, "ref": l.ref_range, "flag": l.flag, "critical": l.is_critical}
        for l in labs_rows
    ]
    meds_data = [_serialize_medicine(m, include_id=False) for m in meds_rows]
    docs_meta_list = []
    for d in docs_rows:
        if d.ocr_meta_json:
            try:
                docs_meta_list.append(json.loads(d.ocr_meta_json))
            except Exception:
                pass

    triage_result = compute_triage(vitals, runs_data, labs_data)
    patient_dict = {
        "name": case.patient.name,
        "age": case.patient.age,
        "sex": case.patient.sex,
        "height_cm": case.patient.height_cm,
        "weight_kg": case.patient.weight_kg,
    }
    clin_intel = compute_clinical_intelligence(
        vitals, meds_data, case.allergies, labs_data, runs_data, docs_meta_list, patient=patient_dict
    )

    case.triage_level = triage_result["level"]
    case.triage_alerts = json.dumps(triage_result["alerts"])

    if run is not None:
        existing_result = json.loads(run.result_json) if run.result_json else {"runs": [], "triage": {}}
        existing_result["runs"] = runs_data
        existing_result["triage"] = triage_result
        existing_result["clinical_intelligence"] = clin_intel
        if existing_result.get("structured_dossier") or run.detailed_analysis or run.quick_summary:
            docs_text_all = "\n\n".join(d.extracted_text for d in docs_rows if d.extracted_text)
            docs_summary_rows = [
                {
                    "filename": d.filename,
                    "extraction_method": d.extraction_method,
                    "extracted_text": d.extracted_text,
                    "ocr_telemetry": (json.loads(d.ocr_meta_json) if d.ocr_meta_json else {}).get("ocr_telemetry"),
                    "entities": (json.loads(d.ocr_meta_json) if d.ocr_meta_json else {}).get("entities"),
                    "labs": [{"name": lv.name, "value": lv.value, "unit": lv.unit, "flag": lv.flag, "critical": lv.is_critical} for lv in d.lab_values],
                }
                for d in docs_rows
            ]
            existing_result["structured_dossier"] = compose_structured_dossier(
                patient=patient_dict,
                vitals=vitals,
                clinical={
                    "chief_complaint": case.chief_complaint,
                    "onset_duration": case.onset_duration,
                    "associated_symptoms": case.associated_symptoms,
                    "past_history": case.past_history,
                    "family_history": case.family_history,
                    "allergies": case.allergies,
                    "lifestyle": case.lifestyle,
                    "doctor_question": case.doctor_question,
                },
                docs_text=docs_text_all,
                runs=runs_data,
                labs=labs_data,
                triage=triage_result,
                clinical_intelligence=clin_intel,
                detailed_analysis=run.detailed_analysis,
                quick_summary=run.quick_summary,
                documents=docs_summary_rows,
                medicines=meds_data,
                doctor_name=case.doctor.full_name if case.doctor else None,
            )
        run.result_json = json.dumps(existing_result)

    return triage_result, clin_intel


@router.post("/cases/{id}/run-model/{modality}")
def run_specific_model(
    id: int,
    modality: str,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    mod_key = modality.upper()
    if mod_key in ["SKIN", "XRAY", "MRI"]:
        upload = db.query(Upload).filter(Upload.case_id == case.id, Upload.modality == mod_key).order_by(desc(Upload.created_at)).first()
        if not upload:
            raise HTTPException(status_code=400, detail=f"No {mod_key} scan uploaded yet. Please upload a scan image first.")

        t0 = time.perf_counter()
        result, fig_paths, desc_text = execute_model_inference(mod_key, upload.file_path, case.case_code)
        duration = round(time.perf_counter() - t0, 2)

        # Ensure analysis_run exists
        run = case.analysis_run
        if not run:
            run = AnalysisRun(case_id=case.id, status="IN_PROGRESS")
            db.add(run)
            db.commit()
            db.refresh(run)

        # Merge run into result_json and recompute clinical intelligence & triage
        existing_result = json.loads(run.result_json) if run.result_json else {"runs": [], "triage": {}}
        existing_runs = [r for r in existing_result.get("runs", []) if r.get("key") != mod_key]
        new_entry = {
            "key": mod_key,
            "file": upload.file_path,
            "filename": upload.filename,
            "result": result,
            "figures": fig_paths,
            "text": desc_text,
            "duration": duration
        }
        existing_runs.append(new_entry)
        triage_result, clin_intel = _refresh_case_clinical_state(db, case, existing_runs, run=run)
        db.commit()

        return {
            "status": "success",
            "modality": mod_key,
            "result": result,
            "figures": fig_paths,
            "text": desc_text,
            "triage": triage_result,
            "clinical_intelligence": clin_intel,
            "duration": duration,
            "message": f"{mod_key} model completed successfully in {duration}s"
        }
    elif mod_key in ["TEXT", "LABS", "TEXT_DATA"]:
        labs = db.query(LabValue).filter(LabValue.case_id == case.id).all()
        docs = db.query(Document).filter(Document.case_id == case.id).all()

        runs_data = []
        run = case.analysis_run
        if run and run.result_json:
            runs_data = json.loads(run.result_json).get("runs", [])

        triage_result, clin_intel = _refresh_case_clinical_state(db, case, runs_data, run=run)
        db.commit()

        return {
            "status": "success",
            "modality": "TEXT",
            "documents_count": len(docs),
            "labs_count": len(labs),
            "triage": triage_result,
            "clinical_intelligence": clin_intel,
            "message": f"Processed {len(docs)} documents and extracted {len(labs)} lab values"
        }
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported model modality: {modality}")


@router.post("/cases/{id}/generate-pdf")
def generate_case_pdf(
    id: int,
    payload: Optional[GeneratePdfCustomRequest] = None,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    # Apply custom doctor edits before generating PDF
    if payload:
        if payload.triage_level:
            case.triage_level = payload.triage_level
        if payload.final_assessment or payload.management_plan or payload.follow_up_date:
            if not case.decision:
                case.decision = DoctorDecision(
                    case_id=case.id,
                    doctor_id=doc.id,
                    final_assessment=payload.final_assessment or "Clinical evaluation finalized.",
                    management_plan=payload.management_plan or "Prescribed management initiated.",
                    follow_up_date=payload.follow_up_date,
                    ai_recommendation_status="ACCEPTED",
                    signed_at=datetime.datetime.utcnow()
                )
            else:
                if payload.final_assessment:
                    case.decision.final_assessment = payload.final_assessment
                if payload.management_plan:
                    case.decision.management_plan = payload.management_plan
                if payload.follow_up_date:
                    case.decision.follow_up_date = payload.follow_up_date
        if payload.detailed_analysis and case.analysis_run:
            case.analysis_run.detailed_analysis = payload.detailed_analysis
        if payload.quick_summary and case.analysis_run:
            case.analysis_run.quick_summary = payload.quick_summary
        db.commit()

    # Determine report version
    existing_reports = db.query(Report).filter(Report.case_id == case.id).count()
    version = existing_reports + 1

    # Prepare bundle data for ReportLab (with XAI metrics, NEWS2, drug safety & OCR fidelity)
    runs_data = []
    if case.analysis_run and case.analysis_run.result_json:
        runs_data = json.loads(case.analysis_run.result_json).get("runs", [])

    vitals_dict = json.loads(case.vitals) if case.vitals else {}
    labs_list = [{"name": l.name, "value": l.value, "unit": l.unit, "ref": l.ref_range, "flag": l.flag, "critical": l.is_critical} for l in case.lab_values]
    meds_list = [_serialize_medicine(m, include_id=False) for m in case.medicines]

    docs_summary = []
    docs_meta_list = []
    for d in case.documents:
        meta = {}
        if d.ocr_meta_json:
            try:
                meta = json.loads(d.ocr_meta_json)
            except Exception:
                meta = {}
        docs_meta_list.append(meta)
        docs_summary.append({
            "filename": d.filename,
            "method": d.extraction_method,
            "extraction_method": d.extraction_method,
            "extracted_text": d.extracted_text,
            "ocr_telemetry": meta.get("ocr_telemetry"),
            "entities": meta.get("entities"),
            "labs": [
                {
                    "name": lv.name,
                    "value": lv.value,
                    "unit": lv.unit,
                    "flag": lv.flag,
                    "critical": lv.is_critical,
                }
                for lv in d.lab_values
            ],
        })

    patient_dict = {
        "name": case.patient.name,
        "patient_code": case.patient.patient_code,
        "age": case.patient.age,
        "sex": case.patient.sex,
        "blood_group": case.patient.blood_group,
        "height_cm": case.patient.height_cm,
        "weight_kg": case.patient.weight_kg,
    }
    clin_intel = compute_clinical_intelligence(
        vitals_dict, meds_list, case.allergies, labs_list, runs_data, docs_meta_list, patient=patient_dict
    )
    triage_alerts_list = json.loads(case.triage_alerts) if case.triage_alerts else []
    docs_text_all = "\n\n".join(d.extracted_text for d in case.documents if d.extracted_text)
    existing_dossier = {}
    if case.analysis_run and case.analysis_run.result_json:
        try:
            existing_dossier = json.loads(case.analysis_run.result_json).get("structured_dossier") or {}
        except Exception:
            existing_dossier = {}
    det_for_pdf = case.analysis_run.detailed_analysis if case.analysis_run else None
    if det_for_pdf and "PRESCRIPTION_JSON" not in det_for_pdf and existing_dossier.get("ai_prescriptions"):
        det_for_pdf = det_for_pdf + "\n\n=== PRESCRIPTION_JSON ===\n" + json.dumps(existing_dossier["ai_prescriptions"]) + "\n=== END_PRESCRIPTION_JSON ==="
    if det_for_pdf and "DIFFERENTIAL_JSON" not in det_for_pdf and existing_dossier.get("differential_matrix"):
        det_for_pdf = det_for_pdf + "\n\n=== DIFFERENTIAL_JSON ===\n" + json.dumps(existing_dossier["differential_matrix"]) + "\n=== END_DIFFERENTIAL_JSON ==="

    structured_dossier = compose_structured_dossier(
        patient=patient_dict,
        vitals=vitals_dict,
        clinical={
            "chief_complaint": case.chief_complaint,
            "onset_duration": case.onset_duration,
            "associated_symptoms": case.associated_symptoms,
            "past_history": case.past_history,
            "family_history": case.family_history,
            "allergies": case.allergies,
            "lifestyle": case.lifestyle,
            "doctor_question": case.doctor_question,
        },
        docs_text=docs_text_all,
        runs=runs_data,
        labs=labs_list,
        triage={"level": case.triage_level, "alerts": triage_alerts_list},
        clinical_intelligence=clin_intel,
        detailed_analysis=det_for_pdf,
        quick_summary=case.analysis_run.quick_summary if case.analysis_run else None,
        documents=docs_summary,
        medicines=meds_list,
        doctor_name=doc.full_name,
    )
    branding = get_hospital_settings_dict(db)

    report_payload = {
        "case_code": case.case_code,
        "doctor_name": doc.full_name,
        "doctor_reg": doc.reg_number,
        "hospital": branding.get("hospital_name") or doc.hospital_clinic,
        "branding": branding,
        "patient": patient_dict,
        "vitals": vitals_dict,
        "chief_complaint": case.chief_complaint,
        "onset_duration": case.onset_duration,
        "associated_symptoms": case.associated_symptoms,
        "past_history": case.past_history,
        "family_history": case.family_history,
        "lifestyle": case.lifestyle,
        "doctor_question": case.doctor_question,
        "allergies": case.allergies,
        "medicines": meds_list,
        "labs": labs_list,
        "triage_level": case.triage_level,
        "triage_alerts": triage_alerts_list,
        "runs": runs_data,
        "documents": docs_summary,
        "clinical_intelligence": clin_intel,
        "structured_dossier": structured_dossier,
        "detailed_analysis": case.analysis_run.detailed_analysis if case.analysis_run else None,
        "quick_summary": case.analysis_run.quick_summary if case.analysis_run else None,
        "decision": {
            "ai_recommendation_status": case.decision.ai_recommendation_status if case.decision else "ACCEPTED",
            "follow_up_date": case.decision.follow_up_date if case.decision else None,
            "final_assessment": case.decision.final_assessment if case.decision else "Clinical review completed.",
            "management_plan": case.decision.management_plan if case.decision else "Proceed with recommended plan.",
            "signed_at": case.decision.signed_at.strftime("%Y-%m-%d %H:%M") if case.decision and case.decision.signed_at else None
        } if case.decision else None
    }

    pdf_file_path = generate_pdf_report(report_payload, version=version)

    rep_record = Report(
        case_id=case.id,
        version=version,
        pdf_path=pdf_file_path,
        signed_by_doctor_id=doc.id,
        signed_at=datetime.datetime.utcnow()
    )
    db.add(rep_record)
    db.commit()

    return {
        "status": "success",
        "version": version,
        "pdf_url": f"/api/doctor/cases/{case.id}/pdf?version={version}",
        "filename": Path(pdf_file_path).name
    }


@router.get("/cases/{id}/pdf")
def download_case_pdf(
    id: int,
    version: Optional[int] = None,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    case = db.query(Case).filter(Case.id == id, Case.doctor_id == doc.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    query = db.query(Report).filter(Report.case_id == case.id)
    if version:
        report = query.filter(Report.version == version).first()
    else:
        report = query.order_by(desc(Report.version)).first()

    if not report or not os.path.exists(report.pdf_path):
        raise HTTPException(status_code=404, detail="PDF report not found. Please generate it first.")

    return FileResponse(
        report.pdf_path,
        media_type="application/pdf",
        filename=Path(report.pdf_path).name
    )


# =============================================================================
#  MESSAGES & DOCTOR INBOX
# =============================================================================

@router.get("/messages")
def list_doctor_messages(
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    rcpts = db.query(MessageRecipient).filter(MessageRecipient.doctor_id == doc.id).all()
    results = []
    for r in rcpts:
        m = r.message
        if not m:
            continue
        is_from_doc = (m.sender_user_id == doc.user_id)
        results.append({
            "recipient_id": r.id,
            "message_id": m.id,
            "title": m.title,
            "content": m.content,
            "msg_type": m.msg_type,
            "priority": m.priority,
            "is_pinned": m.is_pinned,
            "status": r.status,
            "created_at": m.created_at.isoformat(),
            "read_at": r.read_at.isoformat() if r.read_at else None,
            "acknowledged_at": r.acknowledged_at.isoformat() if r.acknowledged_at else None,
            "reply_text": r.reply_text,
            "replied_at": r.replied_at.isoformat() if r.replied_at else None,
            "sender_role": "doctor" if is_from_doc else "admin",
            "sender_name": f"Dr. {doc.full_name}" if is_from_doc else "Clinical Administration"
        })
    results.sort(key=lambda x: x["created_at"], reverse=True)
    return results


@router.post("/messages")
def send_doctor_message(
    payload: DoctorSendMessageRequest,
    request: Request,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    title = payload.title.strip()
    content = payload.content.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Subject/Title cannot be empty")
    if not content:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    priority = (payload.priority or "NORMAL").upper()
    if priority not in ("LOW", "NORMAL", "URGENT"):
        priority = "NORMAL"

    msg = Message(
        sender_user_id=doc.user_id,
        title=title,
        content=content,
        msg_type=payload.category or "CLINICAL_QUERY",
        priority=priority,
        is_pinned=False
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    rcpt = MessageRecipient(
        message_id=msg.id,
        doctor_id=doc.id,
        status="SENT"
    )
    db.add(rcpt)
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="DOCTOR_SENT_ADMIN_MESSAGE",
        actor_id=doc.user_id, actor_role="doctor",
        target_type="Message", target_id=str(msg.id),
        details={
            "doctor_name": doc.full_name,
            "reg_number": doc.reg_number,
            "title": msg.title,
            "priority": msg.priority,
            "category": msg.msg_type
        },
        ip_address=ip
    )

    return {
        "status": "success",
        "message": "Message transmitted to Clinical Administration",
        "message_id": msg.id
    }


@router.post("/messages/{recipient_id}/acknowledge")
def acknowledge_message(
    recipient_id: int,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    rcpt = db.query(MessageRecipient).filter(MessageRecipient.id == recipient_id, MessageRecipient.doctor_id == doc.id).first()
    if not rcpt:
        raise HTTPException(status_code=404, detail="Message not found")

    rcpt.status = "ACKNOWLEDGED"
    rcpt.acknowledged_at = datetime.datetime.utcnow()
    db.commit()
    return {"status": "success", "message": "Message acknowledged"}


@router.post("/messages/{recipient_id}/reply")
def reply_to_message(
    recipient_id: int,
    payload: MessageReplyRequest,
    doc: DoctorProfile = Depends(require_doctor),
    db: DBSession = Depends(get_db)
):
    rcpt = db.query(MessageRecipient).filter(MessageRecipient.id == recipient_id, MessageRecipient.doctor_id == doc.id).first()
    if not rcpt:
        raise HTTPException(status_code=404, detail="Message not found")

    rcpt.reply_text = payload.reply_text.strip()
    rcpt.replied_at = datetime.datetime.utcnow()
    rcpt.status = "ACKNOWLEDGED"
    db.commit()
    return {"status": "success", "message": "Reply sent to administrator"}
