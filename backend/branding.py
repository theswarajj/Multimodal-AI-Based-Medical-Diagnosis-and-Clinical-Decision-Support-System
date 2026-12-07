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
import threading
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
DEFAULT_EMBLEM_STAMP = BRANDING_DIR / "_default_emblem_v5.stamp"

_BRANDING_CACHE_LOCK = threading.RLock()
_BRANDING_CACHE: Optional[Dict[str, Any]] = None


def invalidate_branding_cache():
    global _BRANDING_CACHE
    with _BRANDING_CACHE_LOCK:
        _BRANDING_CACHE = None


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


def _sample_cubic_bezier(p0, p1, p2, p3, steps: int = 48):
    pts = []
    for i in range(steps + 1):
        t = i / float(steps)
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _draw_capsule_polyline(draw: ImageDraw.ImageDraw, pts, width_px: float, fill):
    """Renders an ultra-smooth dense-circle swept stroke without PIL polyline miter artifacts."""
    if not pts:
        return
    r = max(0.5, width_px * 0.5)
    # Resample linearly so consecutive disks overlap by <= 0.35*radius for silky smoothness
    step_target = max(1.0, r * 0.32)
    dense = [pts[0]]
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        seg_len = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(math.ceil(seg_len / step_target)))
        for s in range(1, n + 1):
            t = s / float(n)
            dense.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    for px, py in dense:
        draw.ellipse((px - r, py - r, px + r, py + r), fill=fill)


def _draw_rotated_round_rect(base_img: Image.Image, cx: float, cy: float, w: float, h: float, angle_deg: float, radius: float, fill, outline=None):
    pad = int(max(w, h)) + 16
    tile = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    x0, y0 = pad - w * 0.5, pad - h * 0.5
    td.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=radius, fill=fill, outline=outline)
    rot = tile.rotate(-angle_deg, resample=Image.Resampling.BICUBIC)
    base_img.alpha_composite(rot, (int(round(cx - pad)), int(round(cy - pad))))


def ensure_default_emblem() -> str:
    """Creates a supersampled RGBA crest matching the updated 3D Ruby Heart + Stethoscope logo."""
    if DEFAULT_EMBLEM_PATH.exists() and DEFAULT_EMBLEM_STAMP.exists():
        return str(DEFAULT_EMBLEM_PATH)

    from PIL import ImageFilter

    size = 1024  # 2x supersample of 512px output (from 0..120 SVG coordinate space)
    k = size / 120.0
    img = Image.new("RGBA", (size, size), (255, 255, 255, 0))

    # 1. Subtle architectural radial pearl glow & fine clinical seal ring
    halo_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo_layer)
    hd.ellipse((18 * k, 18 * k, 106 * k, 106 * k), outline=(203, 213, 225, 110), width=max(2, int(round(1.1 * k))))
    hd.ellipse((23 * k, 23 * k, 101 * k, 101 * k), outline=(200, 16, 46, 45), width=max(1, int(round(0.7 * k))))
    img = Image.alpha_composite(img, halo_layer)

    # 2. Sculpted Ruby Heart silhouette & 3D subsurface gradient + specular sheen
    heart_curves = [
        ((65.0, 95.0), (62.8, 95.0), (60.7, 94.2), (58.9, 92.6)),
        ((58.9, 92.6), (40.8, 76.5), (28.6, 65.1), (28.6, 48.8)),
        ((28.6, 48.8), (28.6, 36.5), (38.1, 26.8), (50.3, 26.8)),
        ((50.3, 26.8), (57.1, 26.8), (61.9, 30.2), (65.0, 34.8)),
        ((65.0, 34.8), (68.1, 30.2), (72.9, 26.8), (79.7, 26.8)),
        ((79.7, 26.8), (91.9, 26.8), (101.4, 36.5), (101.4, 48.8)),
        ((101.4, 48.8), (101.4, 65.1), (89.2, 76.5), (71.1, 92.6)),
        ((71.1, 92.6), (69.3, 94.2), (67.2, 95.0), (65.0, 95.0)),
    ]
    heart_pts = []
    for seg in heart_curves:
        heart_pts.extend(_sample_cubic_bezier(*seg, steps=44)[:-1])
    heart_pts_px = [(x * k, y * k) for x, y in heart_pts]

    heart_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(heart_mask).polygon(heart_pts_px, fill=255)

    # Soft ground ambient shadow behind heart
    shadow_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(shadow_mask).polygon([(x, y + 2.2 * k) for x, y in heart_pts_px], fill=85)
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(radius=3.8 * k))
    shadow_img = Image.new("RGBA", (size, size), (45, 6, 16, 0))
    shadow_img.putalpha(shadow_mask)
    img = Image.alpha_composite(img, shadow_img)

    # Volumetric ruby body + scarlet upper lobes + velvet garnet lower taper
    heart_shade = Image.new("RGBA", (size, size), (97, 3, 20, 255))  # deep garnet #610314
    hs_draw = ImageDraw.Draw(heart_shade)
    hs_draw.ellipse((24 * k, 22 * k, 96 * k, 88 * k), fill=(198, 16, 46, 255))  # cardinal #C6102E
    hs_draw.ellipse((28 * k, 25 * k, 74 * k, 62 * k), fill=(242, 41, 75, 255))  # scarlet glow #F2294B
    hs_draw.ellipse((35 * k, 30 * k, 58 * k, 50 * k), fill=(255, 118, 146, 255))  # specular bloom
    heart_shade = heart_shade.filter(ImageFilter.GaussianBlur(radius=9.5 * k))

    # Gloss highlight crescent on upper-left lobe
    gloss_curves = [
        ((50.3, 30.1), (40.2, 30.1), (32.3, 38.0), (32.3, 48.6)),
        ((32.3, 48.6), (32.3, 55.4), (35.4, 62.3), (42.0, 69.8)),
        ((42.0, 69.8), (39.0, 59.3), (42.0, 43.5), (54.1, 36.6)),
        ((54.1, 36.6), (57.3, 34.7), (60.0, 32.9), (61.3, 31.6)),
        ((61.3, 31.6), (58.4, 30.6), (54.7, 30.1), (50.3, 30.1)),
    ]
    gloss_pts = []
    for seg in gloss_curves:
        gloss_pts.extend(_sample_cubic_bezier(*seg, steps=28)[:-1])
    gloss_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(gloss_layer).polygon([(x * k, y * k) for x, y in gloss_pts], fill=(255, 240, 244, 115))
    gloss_layer = gloss_layer.filter(ImageFilter.GaussianBlur(radius=4.5 * k))
    heart_shade = Image.alpha_composite(heart_shade, gloss_layer)

    # Apply crisp heart silhouette clip
    heart_final = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    heart_final.paste(heart_shade, (0, 0), mask=heart_mask)
    img = Image.alpha_composite(img, heart_final)

    # 3. Surgical-Steel & Midnight-Slate Stethoscope wrapped organically around Heart
    steth = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(steth)

    # Binaural headset arms
    arm_l = _sample_cubic_bezier((23.5, 16.5), (15.5, 20.5), (12.8, 30.8), (17.4, 42.2), 36) + [(21.5, 50.5)]
    arm_r = _sample_cubic_bezier((37.8, 20.5), (39.6, 29.2), (35.8, 37.8), (29.2, 44.8), 36) + [(21.5, 50.5)]
    for arm in (arm_l, arm_r):
        arm_px = [(x * k, y * k) for x, y in arm]
        _draw_capsule_polyline(sd, arm_px, 3.2 * k, (71, 85, 105, 255))
        _draw_capsule_polyline(sd, arm_px, 2.3 * k, (226, 232, 240, 255))
        _draw_capsule_polyline(sd, [(x - 0.3 * k, y - 0.3 * k) for x, y in arm_px], 0.9 * k, (255, 255, 255, 220))

    # Spring brace
    spring = _sample_cubic_bezier((17.2, 35.8), (21.8, 40.6), (28.4, 40.2), (33.4, 35.8), 28)
    _draw_capsule_polyline(sd, [(x * k, y * k) for x, y in spring], 1.6 * k, (100, 116, 139, 255))
    _draw_capsule_polyline(sd, [(x * k, (y - 0.2) * k) for x, y in spring], 0.65 * k, (226, 232, 240, 220))

    # Acoustic tubing sweeping cleanly under heart apex to diaphragm chestpiece
    tube1 = _sample_cubic_bezier((21.5, 50.5), (14.8, 68.5), (22.8, 95.5), (49.5, 103.8), 64)
    tube2 = _sample_cubic_bezier((49.5, 103.8), (70.2, 110.0), (90.2, 98.5), (94.2, 79.5), 64)
    tube_raw = tube1 + tube2[1:]
    tube_px = [(x * k, y * k) for x, y in tube_raw]
    _draw_capsule_polyline(sd, tube_px, 5.2 * k, (15, 23, 42, 255))
    _draw_capsule_polyline(sd, tube_px, 4.1 * k, (30, 41, 59, 255))
    # Continuous smooth specular core highlight shifted slightly toward inner highlight normal
    tube_hi = []
    for idx, (tx, ty) in enumerate(tube_px):
        p_prev = tube_px[max(0, idx - 1)]
        p_next = tube_px[min(len(tube_px) - 1, idx + 1)]
        dx, dy = p_next[0] - p_prev[0], p_next[1] - p_prev[1]
        dlen = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / dlen, dx / dlen
        tube_hi.append((tx + nx * 0.75 * k, ty + ny * 0.75 * k))
    _draw_capsule_polyline(sd, tube_hi, 1.15 * k, (148, 163, 184, 135))

    img = Image.alpha_composite(img, steth)

    # Brushed olive ear tips + Y-yoke + champagne gold ferrule
    _draw_rotated_round_rect(img, 24.2 * k, 16.2 * k, 6.2 * k, 4.2 * k, -14.0, 2.0 * k, (30, 41, 59, 255))
    _draw_rotated_round_rect(img, 37.2 * k, 19.8 * k, 6.2 * k, 4.2 * k, 16.0, 2.0 * k, (30, 41, 59, 255))
    _draw_rotated_round_rect(img, 21.1 * k, 51.4 * k, 7.8 * k, 8.5 * k, -18.0, 3.0 * k, (203, 213, 225, 255), outline=(71, 85, 105, 255))
    _draw_rotated_round_rect(img, 21.5 * k, 54.4 * k, 6.8 * k, 2.5 * k, -18.0, 1.1 * k, (212, 175, 55, 255), outline=(133, 77, 14, 220))

    # 4. Dual-head Stainless Steel, Champagne Gold & Ruby Core Chestpiece at (94.0, 75.5)
    cd = ImageDraw.Draw(img)
    cx_p, cy_p = 94.0 * k, 75.5 * k
    for rad, color in [
        (10.0 * k, (30, 41, 59, 90)),
        (9.6 * k, (51, 65, 85, 255)),
        (9.0 * k, (226, 232, 240, 255)),
        (7.7 * k, (212, 175, 55, 255)),   # champagne gold ring
        (6.3 * k, (100, 116, 139, 255)),
        (5.8 * k, (241, 245, 249, 255)),  # silver acoustic diaphragm
        (3.1 * k, (153, 27, 27, 255)),
        (2.8 * k, (200, 16, 46, 255)),    # ruby acoustic core
    ]:
        cd.ellipse((cx_p - rad, cy_p - rad, cx_p + rad, cy_p + rad), fill=color)
    # Specular jewel glint on chestpiece core
    glint_r = 0.95 * k
    cd.ellipse((cx_p - 1.2 * k - glint_r, cy_p - 1.2 * k - glint_r, cx_p - 1.2 * k + glint_r, cy_p - 1.2 * k + glint_r), fill=(255, 215, 224, 235))

    final_img = img.resize((512, 512), Image.Resampling.LANCZOS)
    final_img.save(str(DEFAULT_EMBLEM_PATH), "PNG")
    try:
        DEFAULT_EMBLEM_STAMP.write_text("v5-heart-stethoscope\n", encoding="utf-8")
    except Exception:
        pass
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
    """Fetches HospitalSettings dictionary, seeding defaults on first read and caching in RAM."""
    global _BRANDING_CACHE
    with _BRANDING_CACHE_LOCK:
        if _BRANDING_CACHE is not None:
            cached_logo = _BRANDING_CACHE.get("logo_path")
            if not cached_logo or os.path.exists(cached_logo):
                return dict(_BRANDING_CACHE)
            _BRANDING_CACHE = None

    own_db = db is None
    session = SessionLocal() if own_db else db
    try:
        row = _get_or_create_row(session)
        data = _row_to_dict(row)
        with _BRANDING_CACHE_LOCK:
            _BRANDING_CACHE = dict(data)
        return dict(data)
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
    global _BRANDING_CACHE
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
    data = _row_to_dict(row)
    with _BRANDING_CACHE_LOCK:
        _BRANDING_CACHE = dict(data)
    return dict(data)


def save_hospital_logo(db, filename: str, file_obj) -> Dict[str, Any]:
    """Saves an uploaded hospital/software logo PNG/JPG/WEBP cleanly into branding storage."""
    global _BRANDING_CACHE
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
    data = _row_to_dict(row)
    with _BRANDING_CACHE_LOCK:
        _BRANDING_CACHE = dict(data)
    return dict(data)


def remove_hospital_logo(db) -> Dict[str, Any]:
    """Clears custom hospital logo and restores the default ClinicalLens emblem."""
    global _BRANDING_CACHE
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
    data = _row_to_dict(row)
    with _BRANDING_CACHE_LOCK:
        _BRANDING_CACHE = dict(data)
    return dict(data)
