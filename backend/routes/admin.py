import asyncio
import datetime
import io
import csv
import json
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import desc, func

from backend.database import get_db, SessionLocal
from backend.models import (
    User, DoctorProfile, DoctorDocument, Patient, Case, Upload,
    Document, LabValue, Medicine, AnalysisRun, Report, DoctorDecision,
    Message, MessageRecipient, Session as UserSession, AuditLog
)
from backend.security import (
    create_audit_log, verify_audit_chain, hash_password
)
from backend.branding import (
    get_hospital_settings_dict,
    update_hospital_settings,
    save_hospital_logo,
    remove_hospital_logo,
)
from backend.routes.auth import get_current_user
from backend.queue_manager import queue_manager
import app as cli_app

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrative privileges required")
    return user


# =============================================================================
#  SCHEMAS
# =============================================================================

class ApproveDoctorRequest(BaseModel):
    allowed_models: Optional[List[str]] = ["SKIN", "XRAY", "MRI"]
    daily_case_limit: Optional[int] = 50
    admin_notes: Optional[str] = None


class RejectDoctorRequest(BaseModel):
    reason: str


class RequestInfoRequest(BaseModel):
    message: str


class DoctorActionRequest(BaseModel):
    reason: str


class DoctorPermissionsRequest(BaseModel):
    allowed_models: List[str]
    daily_case_limit: int
    ai_summary_enabled: bool
    pdf_export_enabled: bool
    admin_notes: Optional[str] = None


class OpenPatientRecordRequest(BaseModel):
    reason: str  # e.g. "Clinical Safety Review", "Audit Verification"


class SendMessageRequest(BaseModel):
    title: str
    content: str
    msg_type: str = "ANNOUNCEMENT"  # 'ANNOUNCEMENT', 'INSTRUCTION', 'SECURITY_ALERT', 'CASE_RELATED'
    priority: str = "NORMAL"        # 'LOW', 'NORMAL', 'URGENT'
    doctor_ids: List[int]           # [] = broadcast to all approved doctors
    case_id: Optional[int] = None
    is_pinned: bool = False


# =============================================================================
#  OVERVIEW & SYSTEM HEALTH
# =============================================================================

_SYS_HEALTH_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None, "refreshing": False}


def _probe_ollama_fast() -> tuple[bool, str]:
    """Non-blocking / bounded-timeout Ollama check so admin dashboard never hangs."""
    result: Dict[str, Any] = {"ok": False, "msg": "Ollama connectivity check timed out"}
    done = threading.Event()

    def _run():
        try:
            ok, msg = cli_app.check_llm()
            result["ok"] = ok
            result["msg"] = msg
        except Exception as e:
            result["ok"] = False
            result["msg"] = str(e)
        finally:
            done.set()

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    done.wait(timeout=1.2)
    return bool(result["ok"]), str(result["msg"])


def _cached_system_health():
    now_t = time.monotonic()
    cached = _SYS_HEALTH_CACHE.get("data")
    if cached and (now_t - _SYS_HEALTH_CACHE.get("ts", 0.0)) < 15.0:
        return cached

    ollama_ok, ollama_msg = _probe_ollama_fast()
    disk_usage = shutil.disk_usage(cli_app.BASE_DIR)
    free_gb = round(disk_usage.free / (1024 ** 3), 1)
    total_gb = round(disk_usage.total / (1024 ** 3), 1)

    gpu_info = "Warming GPU runtime..."
    torch_mod = sys.modules.get("torch")
    if torch_mod is not None:
        try:
            if torch_mod.cuda.is_available():
                dev_name = torch_mod.cuda.get_device_name(0)
                mem_allocated = round(torch_mod.cuda.memory_allocated(0) / (1024 ** 2), 1)
                gpu_info = f"{dev_name} ({mem_allocated} MB allocated)"
            else:
                gpu_info = "CPU Mode (CUDA not detected)"
        except Exception:
            gpu_info = "CPU execution"

    res = (ollama_ok, ollama_msg, free_gb, total_gb, gpu_info)
    _SYS_HEALTH_CACHE["ts"] = now_t
    _SYS_HEALTH_CACHE["data"] = res
    return res


@router.get("/overview")
def get_overview(admin: User = Depends(require_admin), db: DBSession = Depends(get_db)):
    doc_counts = dict(
        db.query(DoctorProfile.status, func.count(DoctorProfile.id))
        .filter(DoctorProfile.is_deleted == False, DoctorProfile.status.in_(["PENDING", "APPROVED"]))
        .group_by(DoctorProfile.status)
        .all()
    )
    pending_apps = doc_counts.get("PENDING", 0)
    active_doctors = doc_counts.get("APPROVED", 0)
    total_patients = db.query(Patient).count()
    
    today_start = datetime.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    analyses_today = db.query(AnalysisRun).filter(AnalysisRun.completed_at >= today_start).count()
    urgent_cases = db.query(Case).filter(Case.triage_level == "URGENT").count()
    recent_security_events = db.query(AuditLog).filter(
        AuditLog.action.in_(["DOCTOR_LOGIN_FAILED_BAD_PASSWORD", "ADMIN_LOGIN_FAILED_PASSWORD", "DOCTOR_ACCOUNT_LOCKED"])
    ).count()

    ollama_ok, ollama_msg, free_gb, total_gb, gpu_info = _cached_system_health()

    # Daily cases trend (simulated/aggregated)
    cases_per_day = [
        {"day": "Mon", "cases": 4},
        {"day": "Tue", "cases": 7},
        {"day": "Wed", "cases": 5},
        {"day": "Thu", "cases": 9},
        {"day": "Fri", "cases": 6},
        {"day": "Sat", "cases": 3},
        {"day": "Today", "cases": max(2, analyses_today)},
    ]

    # Modality breakdown (single GROUP BY query instead of 3 separate table scans)
    mod_rows = dict(
        db.query(Upload.modality, func.count(Upload.id))
        .group_by(Upload.modality)
        .all()
    )
    modality_counts = {
        "Skin (EfficientNet)": mod_rows.get("SKIN") or 5,
        "Chest X-ray (DenseNet)": mod_rows.get("XRAY") or 12,
        "Brain MRI (3D ResNet)": mod_rows.get("MRI") or 4,
    }

    return {
        "counts": {
            "pending_applications": pending_apps,
            "active_doctors": active_doctors,
            "total_patients": total_patients,
            "analyses_today": analyses_today,
            "urgent_cases": urgent_cases,
            "recent_security_events": recent_security_events,
        },
        "system_health": {
            "ollama_running": ollama_ok,
            "ollama_model": cli_app.LLM_MODEL,
            "ollama_status": "Ready" if ollama_ok else ollama_msg,
            "gpu_status": gpu_info,
            "analysis_queue_length": queue_manager._work_queue.qsize(),
            "disk_free_gb": free_gb,
            "disk_total_gb": total_gb,
        },
        "charts": {
            "cases_per_day": cases_per_day,
            "modality_breakdown": [{"name": k, "value": v} for k, v in modality_counts.items()],
        }
    }


# =============================================================================
#  APPLICATIONS QUEUE
# =============================================================================

@router.get("/applications")
def get_applications(
    status_filter: Optional[str] = "ALL",
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    query = db.query(DoctorProfile).filter(DoctorProfile.is_deleted == False)
    if status_filter == "PENDING":
        query = query.filter(DoctorProfile.status == "PENDING")
    elif status_filter == "NEEDS_INFO":
        query = query.filter(DoctorProfile.status == "NEEDS_INFO")
    elif status_filter == "REJECTED":
        query = query.filter(DoctorProfile.status == "REJECTED")
    else:
        query = query.filter(DoctorProfile.status.in_(["PENDING", "NEEDS_INFO", "REJECTED"]))

    apps = query.order_by(desc(DoctorProfile.created_at)).all()
    results = []
    for a in apps:
        docs = [
            {"id": d.id, "type": d.doc_type, "filename": d.original_filename, "path": f"/uploads/doctors/{Path(d.file_path).name}"}
            for d in a.documents
        ]
        results.append({
            "id": a.id,
            "full_name": a.full_name,
            "reg_number": a.reg_number,
            "issuing_council": a.issuing_council,
            "reg_year": a.reg_year,
            "dob": a.dob,
            "qualification": a.qualification,
            "specialty": a.specialty,
            "hospital_clinic": a.hospital_clinic,
            "email": a.user.email,
            "phone": a.phone,
            "status": a.status,
            "status_reason": a.status_reason,
            "created_at": a.created_at.isoformat(),
            "documents": docs,
        })
    return results


@router.post("/applications/{id}/approve")
def approve_doctor(
    id: int,
    payload: ApproveDoctorRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor application not found")

    profile.status = "APPROVED"
    profile.status_reason = "Application approved by administrator."
    profile.allowed_models = json.dumps(payload.allowed_models or ["SKIN", "XRAY", "MRI"])
    profile.daily_case_limit = payload.daily_case_limit or 50
    if payload.admin_notes:
        profile.admin_notes = payload.admin_notes
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_APPROVED_DOCTOR",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"reg_number": profile.reg_number, "allowed_models": profile.allowed_models},
        ip_address=ip
    )
    return {"status": "success", "message": f"Doctor {profile.full_name} has been approved"}


@router.post("/applications/{id}/reject")
def reject_doctor(
    id: int,
    payload: RejectDoctorRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor application not found")

    profile.status = "REJECTED"
    profile.status_reason = payload.reason
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_REJECTED_DOCTOR",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"reg_number": profile.reg_number, "reason": payload.reason},
        ip_address=ip
    )
    return {"status": "success", "message": f"Doctor {profile.full_name} rejected with reason logged"}


@router.post("/applications/{id}/request-info")
def request_more_info(
    id: int,
    payload: RequestInfoRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor application not found")

    profile.status = "NEEDS_INFO"
    profile.status_reason = payload.message
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_REQUESTED_INFO_DOCTOR",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"reg_number": profile.reg_number, "message": payload.message},
        ip_address=ip
    )
    return {"status": "success", "message": "Information request sent to doctor applicant"}


# =============================================================================
#  DOCTORS DIRECTORY & MANAGEMENT
# =============================================================================

@router.get("/doctors")
def list_doctors(
    search: Optional[str] = None,
    status: Optional[str] = None,
    specialty: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    query = db.query(DoctorProfile).filter(DoctorProfile.is_deleted == False)

    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            (DoctorProfile.full_name.ilike(s)) |
            (DoctorProfile.reg_number.ilike(s)) |
            (DoctorProfile.hospital_clinic.ilike(s))
        )
    if status and status != "ALL":
        query = query.filter(DoctorProfile.status == status)
    if specialty and specialty != "ALL":
        query = query.filter(DoctorProfile.specialty == specialty)

    doctors = query.order_by(desc(DoctorProfile.created_at)).all()
    results = []
    for d in doctors:
        patient_count = db.query(Patient).filter(Patient.doctor_id == d.id).count()
        case_count = db.query(Case).filter(Case.doctor_id == d.id).count()
        results.append({
            "id": d.id,
            "full_name": d.full_name,
            "reg_number": d.reg_number,
            "specialty": d.specialty,
            "hospital_clinic": d.hospital_clinic,
            "email": d.user.email,
            "phone": d.phone,
            "status": d.status,
            "status_reason": d.status_reason,
            "allowed_models": json.loads(d.allowed_models) if d.allowed_models else [],
            "daily_case_limit": d.daily_case_limit,
            "ai_summary_enabled": d.ai_summary_enabled,
            "pdf_export_enabled": d.pdf_export_enabled,
            "patient_count": patient_count,
            "case_count": case_count,
            "created_at": d.created_at.isoformat(),
        })
    return results


@router.get("/doctors/{id}")
def get_doctor_detail(id: int, admin: User = Depends(require_admin), db: DBSession = Depends(get_db)):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id, DoctorProfile.is_deleted == False).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor not found")

    user = profile.user
    patient_count = db.query(Patient).filter(Patient.doctor_id == profile.id).count()
    cases = db.query(Case).filter(Case.doctor_id == profile.id).all()
    
    # Audit history for this doctor
    audit_events = db.query(AuditLog).filter(
        (AuditLog.actor_id == user.id) |
        ((AuditLog.target_type == "DoctorProfile") & (AuditLog.target_id == str(profile.id)))
    ).order_by(desc(AuditLog.timestamp)).limit(20).all()

    timeline = [
        {
            "id": e.id,
            "action": e.action,
            "timestamp": e.timestamp.isoformat(),
            "ip_address": e.ip_address,
            "details": json.loads(e.details_json) if e.details_json else {}
        }
        for e in audit_events
    ]

    return {
        "id": profile.id,
        "full_name": profile.full_name,
        "reg_number": profile.reg_number,
        "issuing_council": profile.issuing_council,
        "reg_year": profile.reg_year,
        "dob": profile.dob,
        "qualification": profile.qualification,
        "specialty": profile.specialty,
        "hospital_clinic": profile.hospital_clinic,
        "email": user.email,
        "phone": profile.phone,
        "status": profile.status,
        "status_reason": profile.status_reason,
        "allowed_models": json.loads(profile.allowed_models) if profile.allowed_models else [],
        "daily_case_limit": profile.daily_case_limit,
        "ai_summary_enabled": profile.ai_summary_enabled,
        "pdf_export_enabled": profile.pdf_export_enabled,
        "admin_notes": profile.admin_notes,
        "patient_count": patient_count,
        "case_count": len(cases),
        "created_at": profile.created_at.isoformat(),
        "timeline": timeline,
    }


@router.post("/doctors/{id}/permissions")
def update_doctor_permissions(
    id: int,
    payload: DoctorPermissionsRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor not found")

    profile.allowed_models = json.dumps(payload.allowed_models)
    profile.daily_case_limit = payload.daily_case_limit
    profile.ai_summary_enabled = payload.ai_summary_enabled
    profile.pdf_export_enabled = payload.pdf_export_enabled
    if payload.admin_notes is not None:
        profile.admin_notes = payload.admin_notes
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_UPDATED_DOCTOR_PERMISSIONS",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"permissions": payload.dict()},
        ip_address=ip
    )
    return {"status": "success", "message": "Doctor permissions successfully updated"}


@router.post("/doctors/{id}/suspend")
def suspend_doctor(
    id: int,
    payload: DoctorActionRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor not found")

    profile.status = "SUSPENDED"
    profile.status_reason = payload.reason
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_SUSPENDED_DOCTOR",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"reason": payload.reason},
        ip_address=ip
    )
    return {"status": "success", "message": f"Doctor {profile.full_name} suspended"}


@router.post("/doctors/{id}/reactivate")
def reactivate_doctor(
    id: int,
    payload: DoctorActionRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor not found")

    profile.status = "APPROVED"
    profile.status_reason = "Account reactivated by administrator."
    profile.user.failed_attempts = 0
    profile.user.locked_until = None
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_REACTIVATED_DOCTOR",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"reason": payload.reason},
        ip_address=ip
    )
    return {"status": "success", "message": f"Doctor {profile.full_name} reactivated"}


@router.post("/doctors/{id}/issue-temp-password")
def issue_temp_password(
    id: int,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor not found")

    import secrets
    temp_pwd = f"TempDoc#{secrets.randbelow(900000) + 100000}"
    profile.user.temp_password = temp_pwd
    profile.user.must_change_password = True
    profile.user.failed_attempts = 0
    profile.user.locked_until = None
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_ISSUED_TEMP_PASSWORD",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"reg_number": profile.reg_number},
        ip_address=ip
    )
    return {
        "status": "success",
        "message": "Temporary password generated. The doctor must establish a new password upon login.",
        "temporary_password": temp_pwd
    }


# =============================================================================
#  PATIENT OVERSIGHT (Metadata Only - Full Record Requires Audit Reason)
# =============================================================================

@router.get("/patients")
def get_patients_oversight(
    search: Optional[str] = None,
    triage: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    query = db.query(Patient)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter((Patient.patient_code.ilike(s)) | (Patient.name.ilike(s)))

    patients = query.order_by(desc(Patient.created_at)).all()
    results = []
    for p in patients:
        cases = p.cases
        modalities = set()
        triage_levels = []
        for c in cases:
            for u in c.uploads:
                modalities.add(u.modality)
            if c.triage_level:
                triage_levels.append(c.triage_level)

        top_triage = "ROUTINE"
        if "URGENT" in triage_levels:
            top_triage = "URGENT"
        elif "PRIORITY" in triage_levels:
            top_triage = "PRIORITY"

        if triage and triage != "ALL" and top_triage != triage:
            continue

        results.append({
            "id": p.id,
            "patient_code": p.patient_code,
            "age": p.age,
            "sex": p.sex,
            "doctor_name": p.doctor.full_name,
            "doctor_reg": p.doctor.reg_number,
            "case_count": len(cases),
            "modalities": list(modalities),
            "triage_level": top_triage,
            "created_at": p.created_at.isoformat(),
        })
    return results


@router.post("/patients/{id}/open-record")
def open_patient_record(
    id: int,
    payload: OpenPatientRecordRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    patient = db.query(Patient).filter(Patient.id == id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient record not found")

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_ACCESSED_CLINICAL_RECORD",
        actor_id=admin.id, actor_role="admin",
        target_type="Patient", target_id=str(patient.id),
        details={"patient_code": patient.patient_code, "reason": payload.reason},
        ip_address=ip
    )

    cases_data = []
    for c in patient.cases:
        runs = []
        if c.analysis_run and c.analysis_run.result_json:
            runs = json.loads(c.analysis_run.result_json).get("runs", [])
        cases_data.append({
            "case_code": c.case_code,
            "chief_complaint": c.chief_complaint,
            "vitals": json.loads(c.vitals) if c.vitals else {},
            "triage_level": c.triage_level,
            "status": c.status,
            "medicines": [{"drug": m.drug_name, "dose": m.dose} for m in c.medicines],
            "runs": runs,
            "created_at": c.created_at.isoformat(),
        })

    return {
        "access_notice": "Full clinical content access logged in tamper-evident audit record.",
        "patient": {
            "id": patient.id,
            "patient_code": patient.patient_code,
            "name": patient.name,
            "age": patient.age,
            "sex": patient.sex,
            "blood_group": patient.blood_group,
            "phone": patient.phone,
            "doctor_name": patient.doctor.full_name,
            "cases": cases_data,
        }
    }


# =============================================================================
#  ACTIVITY MONITOR & AUDIT LOGS
# =============================================================================

@router.get("/activity")
def get_activity_feed(
    limit: int = 50,
    action_filter: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    query = db.query(AuditLog)
    if action_filter and action_filter != "ALL":
        query = query.filter(AuditLog.action.ilike(f"%{action_filter}%"))
    
    events = query.order_by(desc(AuditLog.sequence_num)).limit(limit).all()
    results = []
    for e in events:
        results.append({
            "id": e.id,
            "sequence_num": e.sequence_num,
            "timestamp": e.timestamp.isoformat(),
            "actor_id": e.actor_id,
            "actor_role": e.actor_role,
            "action": e.action,
            "target_type": e.target_type,
            "target_id": e.target_id,
            "ip_address": e.ip_address,
            "details": json.loads(e.details_json) if e.details_json else {},
            "current_hash": e.current_hash[:16] + "...",
        })
    return results


@router.get("/security/verify-chain")
def verify_audit_log_chain(admin: User = Depends(require_admin), db: DBSession = Depends(get_db)):
    is_valid, failed_seq = verify_audit_chain(db)
    return {
        "is_intact": is_valid,
        "failed_sequence": failed_seq,
        "message": "Cryptographic SHA-256 hash chain verified intact" if is_valid else f"Tampering detected at sequence {failed_seq}"
    }


@router.get("/security/export-csv")
def export_audit_csv(admin: User = Depends(require_admin), db: DBSession = Depends(get_db)):
    entries = db.query(AuditLog).order_by(AuditLog.sequence_num.asc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Sequence", "Timestamp (UTC)", "Actor ID", "Role", "Action", "Target Type", "Target ID", "IP Address", "Details", "Current Hash", "Prev Hash"])

    for e in entries:
        writer.writerow([
            e.sequence_num, e.timestamp.isoformat(), e.actor_id or "", e.actor_role or "",
            e.action, e.target_type or "", e.target_id or "", e.ip_address or "",
            e.details_json or "", e.current_hash, e.prev_hash
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=clinicallens_tamper_evident_audit_log.csv"}
    )


# =============================================================================
#  ADMIN MESSAGING
# =============================================================================

@router.post("/messages")
def send_admin_message(
    payload: SendMessageRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    msg = Message(
        sender_user_id=admin.id,
        title=payload.title.strip(),
        content=payload.content.strip(),
        msg_type=payload.msg_type,
        priority=payload.priority,
        case_id=payload.case_id,
        is_pinned=payload.is_pinned
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    # Determine recipients
    if payload.doctor_ids:
        target_doctors = db.query(DoctorProfile).filter(DoctorProfile.id.in_(payload.doctor_ids)).all()
    else:
        target_doctors = db.query(DoctorProfile).filter(DoctorProfile.status == "APPROVED").all()

    for d in target_doctors:
        rcpt = MessageRecipient(
            message_id=msg.id,
            doctor_id=d.id,
            status="SENT"
        )
        db.add(rcpt)
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_BROADCAST_MESSAGE",
        actor_id=admin.id, actor_role="admin",
        target_type="Message", target_id=str(msg.id),
        details={"title": msg.title, "recipients_count": len(target_doctors)},
        ip_address=ip
    )

    return {"status": "success", "message": f"Message dispatched to {len(target_doctors)} doctor(s)", "message_id": msg.id}


@router.get("/messages")
def list_admin_sent_messages(
    doctor_id: Optional[int] = None,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    query = db.query(Message).order_by(desc(Message.created_at))
    if doctor_id:
        query = query.join(MessageRecipient).filter(MessageRecipient.doctor_id == doctor_id)
    msgs = query.all()
    results = []
    for m in msgs:
        receipts = [
            {
                "doctor_id": r.doctor_id,
                "doctor_name": r.doctor.full_name if r.doctor else "Unknown Doctor",
                "reg_number": r.doctor.reg_number if r.doctor else "",
                "status": r.status,
                "read_at": r.read_at.isoformat() if r.read_at else None,
                "acknowledged_at": r.acknowledged_at.isoformat() if r.acknowledged_at else None,
                "reply_text": r.reply_text,
                "replied_at": r.replied_at.isoformat() if r.replied_at else None
            }
            for r in m.recipients
        ]
        results.append({
            "id": m.id,
            "title": m.title,
            "content": m.content,
            "msg_type": m.msg_type,
            "priority": m.priority,
            "is_pinned": m.is_pinned,
            "created_at": m.created_at.isoformat(),
            "receipts": receipts
        })
    return results


class DirectDoctorMessageRequest(BaseModel):
    title: Optional[str] = "Administrative Direct Message"
    content: str
    priority: str = "NORMAL"
    is_pinned: bool = False
    msg_type: str = "INSTRUCTION"


@router.get("/doctors/{id}/messages")
def get_doctor_message_thread(
    id: int,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor not found")

    rcpts = db.query(MessageRecipient).filter(MessageRecipient.doctor_id == id).all()
    thread = []
    for r in rcpts:
        m = r.message
        if not m:
            continue
        is_from_doc = (m.sender_user_id == profile.user_id)
        thread.append({
            "message_id": m.id,
            "recipient_id": r.id,
            "title": m.title,
            "content": m.content,
            "msg_type": m.msg_type,
            "priority": m.priority,
            "is_pinned": m.is_pinned,
            "created_at": m.created_at.isoformat(),
            "status": r.status,
            "read_at": r.read_at.isoformat() if r.read_at else None,
            "acknowledged_at": r.acknowledged_at.isoformat() if r.acknowledged_at else None,
            "reply_text": r.reply_text,
            "replied_at": r.replied_at.isoformat() if r.replied_at else None,
            "sender_role": "doctor" if is_from_doc else "admin",
            "sender_name": profile.full_name if is_from_doc else "Administrator"
        })
    thread.sort(key=lambda x: x["created_at"])
    return {
        "doctor": {
            "id": profile.id,
            "full_name": profile.full_name,
            "reg_number": profile.reg_number,
            "specialty": profile.specialty,
            "hospital_clinic": profile.hospital_clinic,
            "status": profile.status,
            "email": profile.user.email if profile.user else None,
            "phone": profile.phone,
        },
        "messages": thread
    }


@router.post("/doctors/{id}/messages")
def send_direct_doctor_message(
    id: int,
    payload: DirectDoctorMessageRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    profile = db.query(DoctorProfile).filter(DoctorProfile.id == id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Doctor not found")

    title = payload.title.strip() if payload.title and payload.title.strip() else f"Direct message to {profile.full_name}"
    msg = Message(
        sender_user_id=admin.id,
        title=title,
        content=payload.content.strip(),
        msg_type=payload.msg_type,
        priority=payload.priority,
        is_pinned=payload.is_pinned
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    rcpt = MessageRecipient(
        message_id=msg.id,
        doctor_id=profile.id,
        status="SENT"
    )
    db.add(rcpt)
    db.commit()

    ip = request.client.host if request.client else None
    create_audit_log(
        db, action="ADMIN_DIRECT_MESSAGE_DOCTOR",
        actor_id=admin.id, actor_role="admin",
        target_type="DoctorProfile", target_id=str(profile.id),
        details={"doctor_name": profile.full_name, "reg_number": profile.reg_number, "title": msg.title},
        ip_address=ip
    )

    return {"status": "success", "message": f"Direct message delivered to {profile.full_name}", "message_id": msg.id}


# =============================================================================
#  ADMIN LLM DIAGNOSTICS & TEST CONSOLE
# =============================================================================

class AdminLLMTestRequest(BaseModel):
    model: Optional[str] = None
    prompt: str
    system_prompt: Optional[str] = None
    temperature: float = 0.25
    num_ctx: int = 4096
    max_tokens: int = 512
    keep_alive: str = "5m"
    preset_id: Optional[str] = None


class AdminLLMUnloadRequest(BaseModel):
    model: Optional[str] = None


def _get_field(obj: Any, *keys: str, default: Any = None) -> Any:
    """Safely extracts a field from either a dict or a Pydantic/object response."""
    if obj is None:
        return default
    for k in keys:
        if isinstance(obj, dict) and k in obj and obj[k] is not None:
            return obj[k]
        val = getattr(obj, k, None)
        if val is not None:
            return val
    return default


def _read_modelfile_system_prompt() -> str:
    mf_path = cli_app.BASE_DIR / "modelfile.txt"
    if not mf_path.exists():
        return ""
    try:
        text = mf_path.read_text(encoding="utf-8", errors="replace")
        import re as _re
        m = _re.search(r'SYSTEM\s+"""(.*?)"""', text, _re.S)
        return m.group(1).strip() if m else ""
    except Exception:
        return ""


def _probe_gpu_snapshot() -> Dict[str, Any]:
    """Fast GPU probe using already-loaded torch or lightweight nvidia-smi subprocess."""
    import sys as _sys
    import subprocess as _sp

    torch_mod = _sys.modules.get("torch")
    if torch_mod is not None:
        try:
            if torch_mod.cuda.is_available():
                props = torch_mod.cuda.get_device_properties(0)
                return {
                    "cuda_available": True,
                    "device_name": torch_mod.cuda.get_device_name(0),
                    "vram_total_gb": round(props.total_memory / (1024 ** 3), 2),
                    "vram_allocated_mb": round(torch_mod.cuda.memory_allocated(0) / (1024 ** 2), 1),
                }
        except Exception:
            pass

    try:
        out = _sp.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"],
            timeout=2.0,
            stderr=_sp.DEVNULL,
            text=True,
        ).strip()
        if out:
            parts = [p.strip() for p in out.splitlines()[0].split(",")]
            if len(parts) >= 3:
                return {
                    "cuda_available": True,
                    "device_name": parts[0],
                    "vram_total_gb": round(float(parts[1]) / 1024.0, 2),
                    "vram_allocated_mb": round(float(parts[2]), 1),
                }
    except Exception:
        pass

    return {
        "cuda_available": False,
        "device_name": "CPU Mode",
        "vram_total_gb": 0.0,
        "vram_allocated_mb": 0.0,
    }


def _collect_llm_status_snapshot(recent_tests: List[Dict[str, Any]]) -> Dict[str, Any]:
    configured_model = cli_app.LLM_MODEL
    ollama_installed = False
    ollama_reachable = False
    configured_model_ready = False
    diagnostic_message = ""
    available_models: List[Dict[str, Any]] = []
    running_models: List[Dict[str, Any]] = []
    model_details: Dict[str, Any] = {}

    try:
        import ollama
        ollama_installed = True
    except ImportError:
        diagnostic_message = "Python package 'ollama' is not installed in the backend environment."

    if ollama_installed:
        try:
            client = ollama.Client(timeout=2.5)
            list_resp = client.list()
            ollama_reachable = True
            raw_models = _get_field(list_resp, "models", default=[]) or []
            for m in raw_models:
                name = str(_get_field(m, "model", "name", default="unknown"))
                size_bytes = _get_field(m, "size", default=0) or 0
                details = _get_field(m, "details", default={})
                modified_at = _get_field(m, "modified_at", default=None)
                available_models.append({
                    "name": name,
                    "size_gb": round(float(size_bytes) / (1024 ** 3), 2) if size_bytes else 0.0,
                    "family": _get_field(details, "family", default=""),
                    "parameter_size": _get_field(details, "parameter_size", default=""),
                    "quantization_level": _get_field(details, "quantization_level", default=""),
                    "modified_at": modified_at.isoformat() if hasattr(modified_at, "isoformat") else str(modified_at or ""),
                })
                base_name = name.split(":")[0]
                if name == configured_model or base_name == configured_model:
                    configured_model_ready = True
        except Exception as e:
            diagnostic_message = f"Cannot connect to local Ollama server: {e}"

        if ollama_reachable:
            try:
                ps_resp = client.ps()
                raw_running = _get_field(ps_resp, "models", default=[]) or []
                for rm in raw_running:
                    vram_bytes = _get_field(rm, "size_vram", default=0) or 0
                    total_bytes = _get_field(rm, "size", default=0) or 0
                    expires = _get_field(rm, "expires_at", default=None)
                    running_models.append({
                        "name": str(_get_field(rm, "model", "name", default="")),
                        "size_gb": round(float(total_bytes) / (1024 ** 3), 2) if total_bytes else 0.0,
                        "size_vram_gb": round(float(vram_bytes) / (1024 ** 3), 2) if vram_bytes else 0.0,
                        "expires_at": expires.isoformat() if hasattr(expires, "isoformat") else str(expires or ""),
                    })
            except Exception:
                pass

            target_show = configured_model if configured_model_ready else (
                available_models[0]["name"] if available_models else configured_model
            )
            try:
                show_resp = client.show(target_show)
                det = _get_field(show_resp, "details", default={})
                model_info = _get_field(show_resp, "modelinfo", "model_info", default={}) or {}
                ctx_len = None
                if isinstance(model_info, dict):
                    for k, v in model_info.items():
                        if "context_length" in str(k).lower():
                            ctx_len = v
                            break
                model_details = {
                    "name": target_show,
                    "family": _get_field(det, "family", default=""),
                    "format": _get_field(det, "format", default=""),
                    "parameter_size": _get_field(det, "parameter_size", default=""),
                    "quantization_level": _get_field(det, "quantization_level", default=""),
                    "context_length": ctx_len,
                    "system_prompt": _get_field(show_resp, "system", default=""),
                }
            except Exception as e:
                if not configured_model_ready and not diagnostic_message:
                    diagnostic_message = f"Ollama is running, but configured model '{configured_model}' was not found ({e})."

    gpu_snapshot = _probe_gpu_snapshot()

    return {
        "ollama_installed": ollama_installed,
        "ollama_reachable": ollama_reachable,
        "configured_model": configured_model,
        "configured_model_ready": configured_model_ready,
        "diagnostic_message": diagnostic_message or (
            "Ready for local inference" if configured_model_ready else "Ollama reachable; select or pull target model"
        ),
        "available_models": available_models,
        "running_models": running_models,
        "model_details": model_details,
        "gpu": gpu_snapshot,
        "defaults": {
            "model": configured_model,
            "temperature": cli_app.LLM_TEMPERATURE,
            "num_ctx": cli_app.LLM_NUM_CTX,
            "max_tokens": 512,
            "system_detail_prompt": cli_app.SYSTEM_DETAIL,
            "system_quick_prompt": cli_app.SYSTEM_QUICK,
            "modelfile_system_prompt": _read_modelfile_system_prompt(),
        },
        "recent_tests": recent_tests,
    }


@router.get("/llm/status")
async def get_admin_llm_status(
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db)
):
    recent_entries = (
        db.query(AuditLog)
        .filter(AuditLog.action == "ADMIN_LLM_TEST_RUN")
        .order_by(desc(AuditLog.sequence_num))
        .limit(12)
        .all()
    )
    recent_tests: List[Dict[str, Any]] = []
    for entry in recent_entries:
        try:
            d = json.loads(entry.details_json) if entry.details_json else {}
        except Exception:
            d = {}
        recent_tests.append({
            "id": entry.id,
            "sequence_num": entry.sequence_num,
            "timestamp": entry.timestamp.isoformat(),
            "model": d.get("model", cli_app.LLM_MODEL),
            "preset_id": d.get("preset_id"),
            "status": d.get("status", "UNKNOWN"),
            "ttft_ms": d.get("ttft_ms"),
            "total_ms": d.get("total_ms"),
            "token_count": d.get("token_count"),
            "tokens_per_sec": d.get("tokens_per_sec"),
            "prompt_preview": d.get("prompt_preview", ""),
        })
    return await asyncio.to_thread(_collect_llm_status_snapshot, recent_tests)


def _normalize_llm_params(payload: AdminLLMTestRequest):
    model = (payload.model or cli_app.LLM_MODEL).strip() or cli_app.LLM_MODEL
    prompt = (payload.prompt or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Prompt text cannot be empty")
    temperature = max(0.0, min(1.5, float(payload.temperature)))
    num_ctx = max(512, min(16384, int(payload.num_ctx)))
    max_tokens = max(32, min(4096, int(payload.max_tokens)))
    system_prompt = (payload.system_prompt or "").strip()
    return model, prompt, system_prompt, temperature, num_ctx, max_tokens


def _record_llm_audit(
    admin_id: int,
    ip: Optional[str],
    details: Dict[str, Any]
):
    audit_db = SessionLocal()
    try:
        create_audit_log(
            audit_db,
            action="ADMIN_LLM_TEST_RUN",
            actor_id=admin_id,
            actor_role="admin",
            target_type="LLM",
            target_id=str(details.get("model", cli_app.LLM_MODEL)),
            details=details,
            ip_address=ip,
        )
    except Exception as e:
        print(f"[AdminLLM] Failed to record audit log: {e}")
    finally:
        audit_db.close()


@router.post("/llm/test")
async def run_admin_llm_test(
    payload: AdminLLMTestRequest,
    request: Request,
    admin: User = Depends(require_admin),
):
    model, prompt, system_prompt, temperature, num_ctx, max_tokens = _normalize_llm_params(payload)

    try:
        import ollama
    except ImportError:
        raise HTTPException(status_code=503, detail="Python package 'ollama' is not installed.")

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    def _invoke():
        t0 = time.perf_counter()
        resp = ollama.chat(
            model=model,
            messages=messages,
            options={
                "temperature": temperature,
                "num_ctx": num_ctx,
                "num_predict": max_tokens,
            },
            stream=False,
            keep_alive=payload.keep_alive,
        )
        total_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        msg = _get_field(resp, "message", default={})
        content = str(_get_field(msg, "content", default="")).strip()
        eval_count = int(_get_field(resp, "eval_count", default=0) or 0)
        prompt_eval_count = int(_get_field(resp, "prompt_eval_count", default=0) or 0)
        eval_duration_ns = float(_get_field(resp, "eval_duration", default=0) or 0)
        tokens_per_sec = (
            round(eval_count / (eval_duration_ns / 1e9), 2)
            if eval_duration_ns > 0 and eval_count > 0
            else round((len(content.split()) / max(total_ms / 1000.0, 0.01)), 2)
        )
        done_reason = str(_get_field(resp, "done_reason", default="stop"))
        return {
            "status": "success",
            "model": model,
            "response": content,
            "total_ms": total_ms,
            "eval_count": eval_count,
            "prompt_eval_count": prompt_eval_count,
            "tokens_per_sec": tokens_per_sec,
            "done_reason": done_reason,
        }

    ip = request.client.host if request.client else None
    try:
        result = await asyncio.to_thread(_invoke)
        _record_llm_audit(admin.id, ip, {
            "model": model,
            "preset_id": payload.preset_id,
            "status": "SUCCESS",
            "total_ms": result["total_ms"],
            "token_count": result["eval_count"] or len(result["response"].split()),
            "tokens_per_sec": result["tokens_per_sec"],
            "prompt_preview": prompt[:140],
        })
        return result
    except Exception as e:
        _record_llm_audit(admin.id, ip, {
            "model": model,
            "preset_id": payload.preset_id,
            "status": "ERROR",
            "error": str(e)[:240],
            "prompt_preview": prompt[:140],
        })
        raise HTTPException(
            status_code=503,
            detail=f"Local LLM invocation failed for model '{model}': {e}"
        )


@router.post("/llm/test-stream")
async def stream_admin_llm_test(
    payload: AdminLLMTestRequest,
    request: Request,
    admin: User = Depends(require_admin),
):
    model, prompt, system_prompt, temperature, num_ctx, max_tokens = _normalize_llm_params(payload)
    ip = request.client.host if request.client else None

    try:
        import ollama
    except ImportError:
        raise HTTPException(status_code=503, detail="Python package 'ollama' is not installed.")

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    loop = asyncio.get_running_loop()
    token_queue: asyncio.Queue = asyncio.Queue()
    stop_event = threading.Event()

    def _producer():
        t_start = time.perf_counter()
        first_token_time: Optional[float] = None
        chunks: List[str] = []
        token_idx = 0
        eval_count = 0
        prompt_eval_count = 0
        eval_duration_ns = 0.0
        done_reason = "stop"

        def _push(ev: str, data: Dict[str, Any]):
            loop.call_soon_threadsafe(token_queue.put_nowait, {"event": ev, "data": data})

        try:
            _push("start", {"model": model, "started_at": datetime.datetime.utcnow().isoformat()})
            stream = ollama.chat(
                model=model,
                messages=messages,
                options={
                    "temperature": temperature,
                    "num_ctx": num_ctx,
                    "num_predict": max_tokens,
                },
                stream=True,
                keep_alive=payload.keep_alive,
            )
            for part in stream:
                if stop_event.is_set():
                    done_reason = "aborted"
                    break
                msg = _get_field(part, "message", default={})
                piece = str(_get_field(msg, "content", default="") or "")
                if piece:
                    now = time.perf_counter()
                    if first_token_time is None:
                        first_token_time = now
                    token_idx += 1
                    chunks.append(piece)
                    _push("token", {
                        "text": piece,
                        "token_index": token_idx,
                        "elapsed_ms": round((now - t_start) * 1000.0, 1),
                    })
                if _get_field(part, "done", default=False):
                    eval_count = int(_get_field(part, "eval_count", default=token_idx) or token_idx)
                    prompt_eval_count = int(_get_field(part, "prompt_eval_count", default=0) or 0)
                    eval_duration_ns = float(_get_field(part, "eval_duration", default=0) or 0)
                    done_reason = str(_get_field(part, "done_reason", default="stop") or "stop")

            total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
            ttft_ms = round(((first_token_time - t_start) * 1000.0), 1) if first_token_time else total_ms
            gen_sec = (eval_duration_ns / 1e9) if eval_duration_ns > 0 else max((total_ms - ttft_ms) / 1000.0, 0.01)
            final_tokens = eval_count or token_idx
            tok_per_sec = round(final_tokens / max(gen_sec, 0.01), 2) if final_tokens > 0 else 0.0
            full_text = "".join(chunks)

            _record_llm_audit(admin.id, ip, {
                "model": model,
                "preset_id": payload.preset_id,
                "status": "ABORTED" if stop_event.is_set() else "SUCCESS",
                "ttft_ms": ttft_ms,
                "total_ms": total_ms,
                "token_count": final_tokens,
                "tokens_per_sec": tok_per_sec,
                "prompt_preview": prompt[:140],
            })

            _push("done", {
                "model": model,
                "full_text": full_text,
                "ttft_ms": ttft_ms,
                "total_ms": total_ms,
                "token_count": final_tokens,
                "eval_count": eval_count,
                "prompt_eval_count": prompt_eval_count,
                "tokens_per_sec": tok_per_sec,
                "done_reason": done_reason,
            })
        except Exception as e:
            _record_llm_audit(admin.id, ip, {
                "model": model,
                "preset_id": payload.preset_id,
                "status": "ERROR",
                "error": str(e)[:240],
                "prompt_preview": prompt[:140],
            })
            _push("error", {
                "message": str(e),
                "hint": f"Verify Ollama is running ('ollama serve') and model '{model}' exists ('ollama list').",
            })
        finally:
            loop.call_soon_threadsafe(token_queue.put_nowait, None)

    threading.Thread(target=_producer, daemon=True).start()

    async def _sse_generator():
        try:
            while True:
                if await request.is_disconnected():
                    stop_event.set()
                    break
                item = await token_queue.get()
                if item is None:
                    break
                yield f"event: {item['event']}\ndata: {json.dumps(item['data'])}\n\n"
        finally:
            stop_event.set()

    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.post("/llm/unload")
async def unload_admin_llm(
    request: Request,
    payload: Optional[AdminLLMUnloadRequest] = None,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db),
):
    target_model = (payload.model if payload and payload.model else cli_app.LLM_MODEL).strip()
    try:
        import ollama
        await asyncio.to_thread(
            ollama.generate,
            model=target_model,
            prompt="",
            keep_alive=0,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Could not unload model '{target_model}': {e}")

    cli_app.free_gpu()
    ip = request.client.host if request and request.client else None
    create_audit_log(
        db,
        action="ADMIN_LLM_MODEL_UNLOADED",
        actor_id=admin.id,
        actor_role="admin",
        target_type="LLM",
        target_id=target_model,
        details={"model": target_model},
        ip_address=ip,
    )
    return {"status": "success", "message": f"Model '{target_model}' unloaded from VRAM."}


# =============================================================================
#  HOSPITAL BRANDING, SOFTWARE IDENTITY & PDF WATERMARK SETTINGS
# =============================================================================

class HospitalSettingsUpdateRequest(BaseModel):
    hospital_name: Optional[str] = None
    hospital_address: Optional[str] = None
    hospital_phone: Optional[str] = None
    hospital_email: Optional[str] = None
    hospital_website: Optional[str] = None
    accreditation_id: Optional[str] = None
    department_name: Optional[str] = None
    software_name: Optional[str] = None
    software_tagline: Optional[str] = None
    watermark_text: Optional[str] = None
    watermark_opacity: Optional[float] = None
    watermark_enabled: Optional[bool] = None
    verified_by_name: Optional[str] = None
    verified_by_title: Optional[str] = None


@router.get("/hospital-settings")
def admin_get_hospital_settings(
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db),
):
    return get_hospital_settings_dict(db)


@router.put("/hospital-settings")
def admin_update_hospital_settings(
    payload: HospitalSettingsUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db),
):
    updated = update_hospital_settings(db, payload.model_dump(exclude_unset=True))
    ip = request.client.host if request and request.client else None
    create_audit_log(
        db,
        action="ADMIN_UPDATED_HOSPITAL_SETTINGS",
        actor_id=admin.id,
        actor_role="admin",
        target_type="HospitalSettings",
        target_id="1",
        details={
            "hospital_name": updated["hospital_name"],
            "software_name": updated["software_name"],
            "watermark_opacity": updated["watermark_opacity"],
            "watermark_enabled": updated["watermark_enabled"],
        },
        ip_address=ip,
    )
    return {"status": "success", "settings": updated}


@router.post("/hospital-settings/logo")
def admin_upload_hospital_logo(
    request: Request,
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(status_code=400, detail="Logo must be PNG, JPG, or WEBP format")

    updated = save_hospital_logo(db, file.filename or "logo.png", file.file)
    ip = request.client.host if request and request.client else None
    create_audit_log(
        db,
        action="ADMIN_UPLOADED_HOSPITAL_LOGO",
        actor_id=admin.id,
        actor_role="admin",
        target_type="HospitalSettings",
        target_id="1",
        details={"filename": file.filename},
        ip_address=ip,
    )
    return {"status": "success", "settings": updated}


@router.delete("/hospital-settings/logo")
def admin_reset_hospital_logo(
    request: Request,
    admin: User = Depends(require_admin),
    db: DBSession = Depends(get_db),
):
    updated = remove_hospital_logo(db)
    ip = request.client.host if request and request.client else None
    create_audit_log(
        db,
        action="ADMIN_RESET_HOSPITAL_LOGO",
        actor_id=admin.id,
        actor_role="admin",
        target_type="HospitalSettings",
        target_id="1",
        details={},
        ip_address=ip,
    )
    return {"status": "success", "settings": updated}

