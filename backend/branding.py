"""
backend/branding.py - Institutional Hospital, Software Branding & Watermark Store
================================================================================
Manages singleton HospitalSettings persistence in SQLite plus crisp default
ClinicalLens ruby-heart PNG emblem generation for ReportLab PDF letterheads and
adjustable low-opacity full-page watermarks.
"""

from __future__ import annotations

import datetime
import math
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
from PIL import Image, ImageDraw

from backend.config import UPLOAD_DIR
from backend.database import SessionLocal
from backend.models import HospitalSettings


BRANDING_DIR = UPLOAD_DIR / "branding"
BRANDING_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_EMBLEM_PATH = BRANDING_DIR / "_default_clinicallens_emblem.png"


DEFAULT_BRANDING: Dict[str, Any] = {
    "hospital_name": "ClinicalLens Multi-Specialty Medical Center",
    "hospital_address": "100 Clinical Innovation Way, Health District",
    "hospital_phone": "+1 (800) 555-0199",
    "hospital_email": "clinical-board@clinicallens.local",
    "hospital_website": "https://clinicallens.local",
    "accreditation_id": "NABH / ISO-13485 CERTIFIED UNIT",
    "department_name": "Department of Multimodal Diagnostics & Precision Medicine",
    "software_name": "ClinicalLens AI",
    "software_tagline": "Local Privacy-First Multimodal Clinical Decision-Support & XAI Engine",
    "watermark_text": "ClinicalLens AI • Confidential Medical Record",
    "watermark_opacity": 0.06,
    "watermark_enabled": True,
    "verified_by_name": "Chief Medical Quality & Diagnostics Board",
    "verified_by_title": "Automated XAI-UQ & Clinical Safety Audit Authority",
}


def ensure_default_emblem() -> str:
    """Creates a clean high-res RGBA crimson heart + cross medical emblem if missing."""
    if DEFAULT_EMBLEM_PATH.exists():
        return str(DEFAULT_EMBLEM_PATH)

    size = 512
    img = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)

    # Outer precision clinical crest ring
    cx, cy = size // 2, size // 2
    draw.ellipse((24, 24, size - 24, size - 24), outline=(15, 23, 42, 230), width=14)
    draw.ellipse((44, 44, size - 44, size - 44), outline=(200, 16, 46, 200), width=6)

    # Parametric smooth anatomical heart polygon
    pts = []
    for i in range(180):
        t = (2.0 * math.pi * i) / 180.0
        hx = 16.0 * (math.sin(t) ** 3)
        hy = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
        px = cx + hx * 10.5
        py = cy + 12 + hy * 10.2
        pts.append((px, py))
    draw.polygon(pts, fill=(200, 16, 46, 245))

    # Inner crisp white clinical ECG / cross mark
    draw.line(
        [(cx - 108, cy + 6), (cx - 52, cy + 6), (cx - 28, cy - 48), (cx, cy + 56), (cx + 30, cy - 32), (cx + 54, cy + 6), (cx + 108, cy + 6)],
        fill=(255, 255, 255, 255),
        width=14,
        joint="curve",
    )

    img.save(str(DEFAULT_EMBLEM_PATH), "PNG")
    return str(DEFAULT_EMBLEM_PATH)


def _row_to_dict(row: HospitalSettings) -> Dict[str, Any]:
    emblem = ensure_default_emblem()
    has_custom_logo = bool(row.logo_path and os.path.exists(row.logo_path))
    logo_fs = row.logo_path if has_custom_logo else emblem
    logo_url = f"/uploads/branding/{Path(logo_fs).name}" if os.path.exists(logo_fs) else None
    opacity = float(row.watermark_opacity if row.watermark_opacity is not None else 0.06)
    opacity = max(0.01, min(0.45, opacity))

    return {
        "hospital_name": row.hospital_name or DEFAULT_BRANDING["hospital_name"],
        "hospital_address": row.hospital_address or "",
        "hospital_phone": row.hospital_phone or "",
        "hospital_email": row.hospital_email or "",
        "hospital_website": row.hospital_website or "",
        "accreditation_id": row.accreditation_id or "",
        "department_name": row.department_name or "",
        "software_name": row.software_name or DEFAULT_BRANDING["software_name"],
        "software_tagline": row.software_tagline or DEFAULT_BRANDING["software_tagline"],
        "logo_path": logo_fs,
        "logo_url": logo_url,
        "has_custom_logo": has_custom_logo,
        "watermark_text": row.watermark_text or f"{row.software_name or 'ClinicalLens AI'} • Confidential Medical Record",
        "watermark_opacity": round(opacity, 3),
        "watermark_enabled": bool(True if row.watermark_enabled is None else row.watermark_enabled),
        "verified_by_name": row.verified_by_name or DEFAULT_BRANDING["verified_by_name"],
        "verified_by_title": row.verified_by_title or DEFAULT_BRANDING["verified_by_title"],
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _get_or_create_row(db) -> HospitalSettings:
    row = db.query(HospitalSettings).order_by(HospitalSettings.id.asc()).first()
    if not row:
        row = HospitalSettings(**DEFAULT_BRANDING)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def get_hospital_settings_dict(db=None) -> Dict[str, Any]:
    """Fetches HospitalSettings dictionary, seeding defaults on first read."""
    own_db = db is None
    session = SessionLocal() if own_db else db
    try:
        row = _get_or_create_row(session)
        return _row_to_dict(row)
    except Exception as e:
        print(f"[Branding] Settings fallback ({e})")
        return {
            **DEFAULT_BRANDING,
            "logo_path": ensure_default_emblem(),
            "logo_url": f"/uploads/branding/{DEFAULT_EMBLEM_PATH.name}",
            "has_custom_logo": False,
        }
    finally:
        if own_db:
            session.close()


def update_hospital_settings(db, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Updates editable hospital identity, software identity, and PDF watermark fields."""
    row = _get_or_create_row(db)
    editable_fields = (
        "hospital_name",
        "hospital_address",
        "hospital_phone",
        "hospital_email",
        "hospital_website",
        "accreditation_id",
        "department_name",
        "software_name",
        "software_tagline",
        "watermark_text",
        "verified_by_name",
        "verified_by_title",
    )
    for k in editable_fields:
        if k in payload and payload[k] is not None:
            setattr(row, k, str(payload[k]).strip())

    if "watermark_opacity" in payload and payload["watermark_opacity"] is not None:
        op = float(payload["watermark_opacity"])
        row.watermark_opacity = round(max(0.01, min(0.45, op)), 3)

    if "watermark_enabled" in payload and payload["watermark_enabled"] is not None:
        row.watermark_enabled = bool(payload["watermark_enabled"])

    row.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(row)
    return _row_to_dict(row)


def save_hospital_logo(db, filename: str, file_obj) -> Dict[str, Any]:
    """Saves an uploaded hospital/software logo PNG/JPG/WEBP cleanly into branding storage."""
    ext = Path(filename or "logo.png").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        ext = ".png"
    target = BRANDING_DIR / f"hospital_logo_{uuid.uuid4().hex[:10]}{ext}"
    with open(target, "wb") as out_f:
        shutil.copyfileobj(file_obj, out_f)

    row = _get_or_create_row(db)
    if row.logo_path and os.path.exists(row.logo_path) and Path(row.logo_path) != DEFAULT_EMBLEM_PATH:
        try:
            os.remove(row.logo_path)
        except Exception:
            pass
    row.logo_path = str(target)
    row.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(row)
    return _row_to_dict(row)


def remove_hospital_logo(db) -> Dict[str, Any]:
    """Clears custom hospital logo and restores the default ClinicalLens emblem."""
    row = _get_or_create_row(db)
    if row.logo_path and os.path.exists(row.logo_path) and Path(row.logo_path) != DEFAULT_EMBLEM_PATH:
        try:
            os.remove(row.logo_path)
        except Exception:
            pass
    row.logo_path = None
    row.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(row)
    return _row_to_dict(row)
