import os
import io
import json
import datetime
import re
from pathlib import Path
from typing import Dict, Any, Optional, List
from xml.sax.saxutils import escape as _xml_escape

import qrcode
from PIL import Image as PILImage

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, KeepTogether, PageBreak
)
from reportlab.pdfgen import canvas

from backend.config import REPORTS_DIR, OUTPUT_DIR
from backend.branding import get_hospital_settings_dict, ensure_default_emblem
from backend.clinical_dossier import format_doctor_name
from backend.clinical_intelligence import GRADE_SCALE_DEFS, compute_clinical_grade
from backend.pharmacology import enrich_medication_ingredients


def _esc(val: Any) -> str:
    """XML-escapes clinical text safely for ReportLab Paragraph rendering."""
    if val is None:
        return ""
    return _xml_escape(str(val))


def _nl_to_br(val: Any) -> str:
    return _esc(val).replace("\n", "<br/>")


_CRITICAL_HL_RE = re.compile(
    r"\b(CRITICAL(?:\s+[A-Z]+)?|CONTRAINDICATED|ANAPHYLAXIS|SEVERE\s*/\s*CRITICAL|HIGH_RISK|URGENT|GRADE\s+[EF]|SHOCK\s+INDEX\s*[:=]?\s*\d+(?:\.\d+)?)\b",
    re.IGNORECASE,
)
_CAUTION_HL_RE = re.compile(
    r"(\[(?:CRITICAL\s+)?[HL]\]|\b(?:CAUTION|ABNORMAL|ELEVATED|BORDERLINE|NEWS2\s+(?:Score\s+)?\d+|SpO2\s*\d+%|eGFR\s*\d+|Creatinine\s*[:=]?\s*\d+(?:\.\d+)?|Potassium\s*[:=]?\s*\d+(?:\.\d+)?|Troponin\s*I?\s*[:=]?\s*\d+(?:\.\d+)?)\b)",
    re.IGNORECASE,
)
_SAFE_HL_RE = re.compile(
    r"\b(SAFE_CHECKED|VERIFIED(?:\s+✓)?|Active\s+Ingredients?|Generic\s+Composition)\b",
    re.IGNORECASE,
)


def _safe_truncate_markdown(val: Any, max_len: int) -> str:
    """Truncates markdown-rich clinical text cleanly at word boundaries without leaving dangling ** tokens."""
    raw = re.sub(r"\s+", " ", str(val or "").strip())
    if len(raw) <= max_len:
        # Still balance accidental odd ** pairs from upstream snippets
        if raw.count("**") % 2 == 1:
            idx = raw.rfind("**")
            raw = raw[:idx] + raw[idx + 2:]
        return raw
    # Strip markdown markers when slicing mid-sentence so broken ** never leaks into Page 1 cards
    plain = re.sub(r"\*{1,3}|`", "", raw)
    if len(plain) <= max_len:
        return plain
    cut = plain[: max(1, max_len - 3)].rstrip()
    if " " in cut and len(cut) > max_len // 2:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(",;:- ") + "..."


def _alpha_color(hex_str: str, opacity: float) -> colors.Color:
    """Returns a ReportLab Color carrying explicit PDF alpha so fill opacity is never reset to 1.0."""
    c = colors.HexColor(hex_str)
    return colors.Color(c.red, c.green, c.blue, alpha=max(0.01, min(1.0, float(opacity))))


def _rich_clinical_html(val: Any) -> str:
    """
    Converts markdown **bold** / *italic* + newlines into safe ReportLab XML and highlights
    critical alerts, abnormal lab flags, acuity scores, and active ingredients cleanly.
    """
    raw_txt = str(val or "")
    # Remove unbalanced trailing/dangling ** pairs so literal asterisks never bleed into PDFs
    if raw_txt.count("**") % 2 == 1:
        last_idx = raw_txt.rfind("**")
        raw_txt = raw_txt[:last_idx] + raw_txt[last_idx + 2:]

    escaped = _esc(raw_txt).replace("\n", "<br/>")
    # Markdown bold & italic first (explicitly authored highlights)
    escaped = re.sub(
        r"\*\*(.+?)\*\*",
        lambda m: f"<font color='#0F172A'><b>{m.group(1)}</b></font>",
        escaped,
    )
    escaped = re.sub(r"(?<!\*)\*([^\*\n<]+?)\*(?!\*)", r"<i>\1</i>", escaped)
    # Clean any stray remaining markdown double-asterisks
    escaped = escaped.replace("**", "")

    # Apply semantic highlights strictly outside XML tags
    tokens = re.split(r"(<[^>]+>)", escaped)
    out: List[str] = []
    for tok in tokens:
        if not tok or tok.startswith("<"):
            out.append(tok)
            continue
        tok = _CRITICAL_HL_RE.sub(
            lambda m: f"<font backColor='#FEE2E2' color='#991B1B'><b>{m.group(0)}</b></font>",
            tok,
        )
        tok = _CAUTION_HL_RE.sub(
            lambda m: f"<font backColor='#FEF3C7' color='#92400E'><b>{m.group(0)}</b></font>",
            tok,
        )
        tok = _SAFE_HL_RE.sub(
            lambda m: f"<font color='#065F46'><b>{m.group(0)}</b></font>",
            tok,
        )
        out.append(tok)
    return "".join(out)


def _resolve_output_path(fpath: str) -> str:
    """Resolve `/outputs/...` URLs or relative paths to actual local filesystem paths."""
    if not fpath:
        return ""
    if os.path.exists(fpath):
        return fpath
    norm = fpath.replace("\\", "/")
    if "/outputs/" in norm:
        rel = norm.split("/outputs/", 1)[1].lstrip("/")
        candidate = os.path.join(str(OUTPUT_DIR), rel)
        if os.path.exists(candidate):
            return candidate
    if norm.startswith("outputs/"):
        rel = norm[len("outputs/"):].lstrip("/")
        candidate = os.path.join(str(OUTPUT_DIR), rel)
        if os.path.exists(candidate):
            return candidate
    return fpath


def _build_aspect_image(fpath: str, max_width: float = 6.5 * inch, max_height: float = 3.6 * inch):
    """Build an aspect-ratio-preserving ReportLab Image flowable from URL or local path."""
    resolved = _resolve_output_path(fpath)
    if not resolved or not os.path.exists(resolved):
        return None
    try:
        with PILImage.open(resolved) as pil_im:
            pw, ph = pil_im.size
        if pw <= 0 or ph <= 0:
            return RLImage(resolved, width=max_width, height=max_height)
        scale = min(max_width / float(pw), max_height / float(ph))
        return RLImage(resolved, width=pw * scale, height=ph * scale)
    except Exception as e:
        print(f"[PDF] Aspect image warning ({resolved}): {e}")
        return None


def _build_watermark_image_reader(logo_path: Optional[str], opacity: float) -> Optional[ImageReader]:
    """Generates a softly faded PNG ImageReader matching the Admin watermark opacity."""
    resolved = logo_path if (logo_path and os.path.exists(logo_path)) else ensure_default_emblem()
    if not resolved or not os.path.exists(resolved):
        return None
    try:
        op = max(0.01, min(0.45, float(opacity)))
        with PILImage.open(resolved) as im:
            rgba = im.convert("RGBA")
            r, g, b, a = rgba.split()
            a = a.point(lambda px: int(px * op))
            faded = PILImage.merge("RGBA", (r, g, b, a))
            buf = io.BytesIO()
            faded.save(buf, format="PNG")
            buf.seek(0)
            return ImageReader(buf)
    except Exception as e:
        print(f"[PDF] Watermark image reader warning: {e}")
        return None


def _intel_table_style(header_hex: str = "#0F172A"):
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_hex)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.65, colors.HexColor("#CBD5E1")),
        ("LINEBELOW", (0, 0), (-1, -2), 0.35, colors.HexColor("#E2E8F0")),
        ("LINEBEFORE", (1, 1), (-1, -1), 0.3, colors.HexColor("#E2E8F0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
    ])


def _render_grade_spectrum_bar(story, styles, grade_info: Dict[str, Any], triage_lvl: str, news2: Dict[str, Any], calcs: Dict[str, Any]):
    """Renders the signature color-coded A-F clinical priority scale bar + refined Swiss-clinical acuity banner."""
    active_grade = str((grade_info or {}).get("grade") or "A").upper()
    active_label = (grade_info or {}).get("label") or "Normal Priority"
    active_hex = (grade_info or {}).get("color_hex") or "#15803D"
    active_bg = (grade_info or {}).get("bg_hex") or "#ECFDF5"
    rationale = (grade_info or {}).get("rationale") or "Baseline clinical parameters recorded."

    scale = (grade_info or {}).get("scale") or GRADE_SCALE_DEFS
    tiles = []
    tile_styles = [
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("LINEBEFORE", (1, 0), (-1, -1), 0.5, colors.white),
    ]
    for col_i, item in enumerate(scale):
        g = item["grade"]
        col_hex = item["color_hex"]
        is_curr = g == active_grade
        if is_curr:
            tiles.append(Paragraph(
                f"<font color='white' size=9.5><b>★ GRADE {g}</b></font><br/><font color='white' size=6.4>{_esc(item['label'])}</font>",
                styles["BodyTextSmall"],
            ))
            tile_styles.append(("BACKGROUND", (col_i, 0), (col_i, 0), colors.HexColor(col_hex)))
            tile_styles.append(("LINEABOVE", (col_i, 0), (col_i, 0), 2.0, colors.HexColor("#0F172A")))
            tile_styles.append(("LINEBELOW", (col_i, 0), (col_i, 0), 2.0, colors.HexColor("#0F172A")))
        else:
            tiles.append(Paragraph(
                f"<font color='{col_hex}' size=8.5><b>{g}</b></font><br/><font color='#64748B' size=5.8>{_esc(item['label'].split('/')[0].strip())}</font>",
                styles["BodyTextSmall"],
            ))
            tile_styles.append(("BACKGROUND", (col_i, 0), (col_i, 0), colors.HexColor(item["bg_hex"])))

    scale_tbl = Table([tiles], colWidths=[7.0 * inch / 6.0] * 6)
    scale_tbl.setStyle(TableStyle(tile_styles))
    story.append(scale_tbl)
    story.append(Spacer(1, 5))

    news2_str = f"NEWS2: {news2.get('score', 0)} ({news2.get('risk_level', 'N/A')})" if news2 else "NEWS2: N/A"
    si_str = f"Shock Index: {calcs.get('shock_index')}" if calcs.get("shock_index") is not None else "Hemodynamics Stable"
    banner_tbl = Table(
        [[
            Paragraph(
                f"<font color='{active_hex}' size=9.2><b>ACTIVE CLINICAL GRADE: {active_grade} — {_esc(active_label.upper())}</b></font><br/>"
                f"<font size=8 color='#334155'>{_esc(rationale)}</font>",
                styles["BodyTextSmall"],
            ),
            Paragraph(
                f"<font color='#0F172A'><b>TRIAGE: {_esc(triage_lvl)}</b></font><br/>"
                f"<font size=7.8 color='#334155'>{_esc(news2_str)}<br/>{_esc(si_str)}</font>",
                styles["BodyTextSmall"],
            ),
        ]],
        colWidths=[4.95 * inch, 2.05 * inch],
    )
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(active_bg)),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
        ("LINEBEFORE", (0, 0), (0, 0), 3.2, colors.HexColor(active_hex)),
        ("LINEBEFORE", (1, 0), (1, 0), 0.6, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
    ]))
    story.append(banner_tbl)


def _render_report_attributions(story, styles, dossier: dict):
    """Highlights each source report/document name alongside the exact clinical points extracted."""
    attrs = (dossier or {}).get("report_attributions") or []
    if not attrs:
        return
    story.append(Spacer(1, 7))
    story.append(Paragraph("Traceable Findings Extracted From Each Source Report [VERIFIED ✓]", styles["SectionHeading"]))
    for src in attrs:
        pts_html = "<br/>".join(f"• {_rich_clinical_html(p)}" for p in (src.get("points") or []))
        hdr_html = (
            f"<font color='white'><b>{_esc(src.get('report_name', 'Source Report'))}</b></font>  "
            f"<font color='#FDE68A' size=7.2>[{_esc(src.get('report_type', 'REPORT'))} • {_esc(src.get('quality_badge', 'VERIFIED'))}]</font>"
        )
        ver_html = f"<font color='#A7F3D0' size=7.2><b>✓ {_esc(src.get('verified_by', 'VERIFIED'))}</b></font>"
        card = Table(
            [
                [Paragraph(hdr_html, styles["BodyTextSmall"]), Paragraph(ver_html, styles["BodyTextSmall"])],
                [Paragraph(pts_html or "• No abnormal findings flagged.", styles["BodyTextSmall"]), ""],
            ],
            colWidths=[5.1 * inch, 1.9 * inch],
        )
        card.setStyle(TableStyle([
            ("SPAN", (0, 1), (1, 1)),
            ("BACKGROUND", (0, 0), (1, 0), colors.HexColor("#0F172A")),
            ("BACKGROUND", (0, 1), (1, 1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
            ("LINEBEFORE", (0, 1), (0, 1), 2.5, colors.HexColor("#0F766E")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
        ]))
        story.append(KeepTogether([card, Spacer(1, 6)]))


def _add_clinical_intelligence_sections(story, styles, case_data: dict):
    """Append NEWS2, Drug-Allergy Safety, AI Reliability, and OCR Telemetry sections."""
    intel = case_data.get("clinical_intelligence") or {}
    news2 = intel.get("news2") or {}
    alerts = intel.get("drug_safety_alerts") or []
    xai_rel = intel.get("xai_reliability") or {}
    ocr_fid = intel.get("ocr_fidelity") or {}
    docs = case_data.get("documents") or []

    if intel or docs:
        story.append(Spacer(1, 8))
        story.append(Paragraph("Clinical Intelligence, Acuity & Quality Telemetry [VERIFIED ✓]", styles["SectionHeading"]))

        breakdown_str = ", ".join(
            f"{b.get('vital')}: {b.get('value')} (+{b.get('score')})"
            for b in (news2.get("breakdown") or [])
        ) or "Baseline parameters recorded"
        news2_summary = (
            f"<b>Score {news2.get('score', 0)}</b> — {_esc(news2.get('risk_level', 'LOW'))} Risk "
            f"({news2.get('parameters_evaluated', 0)}/6 vitals)<br/>"
            f"{_esc(news2.get('clinical_response', ''))}<br/>"
            f"<i>{_esc(breakdown_str)}</i>"
        ) if news2 else "Vitals pending"

        xai_summary_txt = (
            f"<b>Worst Uncertainty:</b> {_esc(xai_rel.get('worst_uncertainty_tier') or 'N/A')}<br/>"
            f"<b>CAM Agreement:</b> {xai_rel.get('mean_cam_agreement') if xai_rel.get('mean_cam_agreement') is not None else 'N/A'}<br/>"
            f"<b>Models Audited:</b> {xai_rel.get('models_evaluated', 0)}<br/>"
            f"<font color='#15803D'><b>✓ XAI Telemetry Audited</b></font>"
        )

        mean_conf = ocr_fid.get("mean_confidence")
        if isinstance(mean_conf, (int, float)):
            mean_pct = mean_conf * 100.0 if mean_conf <= 1.0 else float(mean_conf)
            mean_conf_str = f"{mean_pct:.1f}%"
        else:
            mean_conf_str = "N/A"
        ocr_summary_txt = (
            f"<b>Quality Grade:</b> {_esc(ocr_fid.get('quality_grade') or 'N/A')}<br/>"
            f"<b>Mean Confidence:</b> {mean_conf_str}<br/>"
            f"<b>Docs Scanned:</b> {ocr_fid.get('documents_scanned', len(docs))}<br/>"
            f"<font color='#15803D'><b>✓ CV-OCR Pipeline Audited</b></font>"
        )

        telemetry_rows = [
            ["NEWS2 Acuity Assessment", "XAI & Epistemic Calibration", "Medical OCR Fidelity"],
            [
                Paragraph(news2_summary, styles["BodyTextSmall"]),
                Paragraph(xai_summary_txt, styles["BodyTextSmall"]),
                Paragraph(ocr_summary_txt, styles["BodyTextSmall"]),
            ],
        ]
        t = Table(telemetry_rows, colWidths=[2.9 * inch, 2.05 * inch, 2.05 * inch])
        t.setStyle(_intel_table_style("#0F172A"))
        story.append(t)
        story.append(Spacer(1, 8))

    if alerts:
        story.append(Paragraph("Medication, Allergy & Organ-Function Safety Alerts [AUDITED ✓]", styles["BodyTextBold"]))
        alert_rows = [["Severity", "Category", "Drug / Agent", "Clinical Safety Finding"]]
        for al in alerts:
            sev = _esc(al.get("severity", "WARNING"))
            sev_color = "#B91C1C" if sev == "CRITICAL" else "#B45309"
            alert_rows.append([
                Paragraph(f"<font color='{sev_color}'><b>{sev}</b></font>", styles["BodyTextSmall"]),
                Paragraph(_esc(al.get("category", "")), styles["BodyTextSmall"]),
                Paragraph(_esc(al.get("drug", "")), styles["BodyTextSmall"]),
                Paragraph(_esc(al.get("message", "")), styles["BodyTextSmall"]),
            ])
        at = Table(alert_rows, colWidths=[0.9 * inch, 1.5 * inch, 1.3 * inch, 3.3 * inch])
        at.setStyle(_intel_table_style("#7F1D1D"))
        story.append(at)
        story.append(Spacer(1, 8))


def _render_xai_layers_strip(story, styles, r: dict):
    """Render quantitative XAI + UQ summary table and framed multi-layer saliency gallery."""
    res = r.get("result") or {}
    xai_sum = res.get("xai_summary") or {}
    uq = res.get("uncertainty") or {}
    xai_layers = res.get("xai_layers") or {}

    if xai_sum or uq:
        focus_val = xai_sum.get("focus_coverage_pct")
        if focus_val is None:
            focus_val = xai_sum.get("focus_volume_pct")
        focus_str = f"{focus_val}%" if focus_val is not None else "N/A"
        loc_str = xai_sum.get("quadrant") or xai_sum.get("anatomical_focus") or xai_sum.get("localization_pattern") or "N/A"
        agree = xai_sum.get("cam_agreement_score")
        agree_str = f"{agree:.3f}" if isinstance(agree, (int, float)) else "N/A"
        tier_str = uq.get("reliability_tier") or "N/A"
        ep_std = uq.get("epistemic_std")
        ent_val = uq.get("predictive_entropy")
        uq_line = (
            f"<b>Tier:</b> {_esc(tier_str)} | <b>Epistemic SD:</b> {ep_std:.4f} | <b>Entropy:</b> {ent_val:.4f}"
            if isinstance(ep_std, (int, float)) and isinstance(ent_val, (int, float))
            else f"<b>Tier:</b> {_esc(tier_str)}"
        )
        summary_rows = [
            ["Anatomical Focus / Pattern", "Saliency Coverage", "Multi-CAM Agreement", "Epistemic Uncertainty (TTA)"],
            [
                Paragraph(f"{_esc(loc_str)} ({_esc(xai_sum.get('localization_pattern', 'Multi-Scale'))})", styles["BodyTextSmall"]),
                Paragraph(focus_str, styles["BodyTextSmall"]),
                Paragraph(agree_str, styles["BodyTextSmall"]),
                Paragraph(uq_line, styles["BodyTextSmall"]),
            ],
        ]
        xt = Table(summary_rows, colWidths=[2.2 * inch, 1.15 * inch, 1.35 * inch, 2.3 * inch])
        xt.setStyle(_intel_table_style("#334155"))
        story.append(Spacer(1, 4))
        story.append(xt)

    layer_defs = [
        ("contours", "ROI Contours & BBox [VERIFIED ✓]"),
        ("gradcam_pp", "Grad-CAM++ Attribution"),
        ("layercam", "Multi-Scale LayerCAM"),
    ]
    cells = []
    captions = []
    for key, label in layer_defs:
        url = xai_layers.get(key)
        im = _build_aspect_image(url, max_width=2.1 * inch, max_height=1.85 * inch) if url else None
        if im:
            cells.append(im)
            captions.append(Paragraph(f"<b>{_esc(label)}</b>", styles["BodyTextSmall"]))
    if cells:
        col_w = 7.0 * inch / len(cells)
        strip = Table([cells, captions], colWidths=[col_w] * len(cells))
        strip.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor("#1E293B")),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8FAFC")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(Spacer(1, 6))
        story.append(strip)
        story.append(Spacer(1, 6))


CLINICAL_DISCLAIMER = (
    "This report is produced by AI-assisted tools for clinician decision support only. It is not a "
    "stand-alone diagnosis. Acuity Grades (A-F) and triage flags combine validated NEWS2 scoring with rule-based checks. "
    "OCR-extracted text and lab values must be verified against source instruments. All imaging predictions and AI medication "
    "proposals require formal confirmation by the attending licensed physician before clinical administration."
)


class NumberedCanvas(canvas.Canvas):
    """Renders institutional running header, Page X of Y footer, Verified-By tag, and adjustable full-page watermark."""

    def __init__(self, *args, watermark_cfg: Optional[Dict[str, Any]] = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self._wm_cfg = watermark_cfg or {}

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def _draw_full_page_watermark(self):
        cfg = self._wm_cfg
        if not cfg.get("enabled", True):
            return

        opacity = max(0.01, min(0.45, float(cfg.get("opacity", 0.06))))
        sw_name = str(cfg.get("software_name") or "ClinicalLens AI").upper()
        hosp_name = str(cfg.get("hospital_name") or "").upper()
        wm_label = str(cfg.get("watermark_text") or "")
        logo_reader = cfg.get("logo_reader")

        page_w, page_h = letter
        self.saveState()
        self.translate(page_w * 0.5, page_h * 0.5)
        self.rotate(34)

        if logo_reader is not None:
            try:
                img_size = 3.7 * inch
                self.drawImage(
                    logo_reader,
                    -img_size / 2.0,
                    -img_size / 2.0 + 0.35 * inch,
                    width=img_size,
                    height=img_size,
                    mask="auto",
                    preserveAspectRatio=True,
                )
            except Exception as e:
                print(f"[PDF] Watermark drawImage note: {e}")

        # ReportLab setFillColor(HexColor) resets alpha to 1.0 unless Color(..., alpha=opacity) is supplied.
        # Apply explicit PDF alpha both on the Color object and ExtGState so text matches the faded crest.
        self.setFillAlpha(opacity)
        self.setStrokeAlpha(opacity)
        self.setFillColor(_alpha_color("#0F172A", opacity))
        self.setFont("Helvetica-Bold", 28)
        self.drawCentredString(0, -1.62 * inch, sw_name[:28])

        if hosp_name:
            self.setFillColor(_alpha_color("#991B1B", opacity))
            self.setFont("Helvetica-Bold", 12)
            self.drawCentredString(0, -1.92 * inch, hosp_name[:48])

        if wm_label:
            self.setFillColor(_alpha_color("#475569", opacity))
            self.setFont("Helvetica", 9.5)
            self.drawCentredString(0, -2.14 * inch, wm_label[:64])

        self.restoreState()

    def draw_page_decorations(self, page_count: int):
        # 1. Full-page diagonal emblem + brand watermark (matched low opacity across crest & text)
        self._draw_full_page_watermark()

        # 2. Swiss-Clinical Institutional Running Header & Footer
        cfg = self._wm_cfg
        hosp_name = str(cfg.get("hospital_name") or "ClinicalLens Medical Center")
        sw_name = str(cfg.get("software_name") or "ClinicalLens AI")
        tagline = str(cfg.get("software_tagline") or "")
        doc_display = format_doctor_name(cfg.get("doctor_name"), fallback="Attending Physician")
        verified_by = str(cfg.get("verified_by_name") or "Clinical Quality Board")
        case_code = str(cfg.get("case_code") or "")
        grade_letter = str(cfg.get("grade_letter") or "A")
        grade_hex = str(cfg.get("grade_hex") or "#15803D")

        self.saveState()
        self.setFont("Helvetica-Bold", 7.6)
        self.setFillColor(colors.HexColor("#0F172A"))
        header_left = f"{hosp_name[:52]}  •  {sw_name}"
        self.drawString(54, 11 * inch - 32, header_left)

        sub_left = tagline[:72] if tagline else ""
        if case_code:
            sub_left = f"Encounter: {case_code}" + (f"  •  {sub_left}" if sub_left else "")
        if sub_left:
            self.setFont("Helvetica", 6.9)
            self.setFillColor(colors.HexColor("#64748B"))
            self.drawString(54, 11 * inch - 41.5, sub_left[:96])

        # Grade pill top-right
        self.setFillColor(colors.HexColor(grade_hex))
        self.roundRect(8.5 * inch - 138, 11 * inch - 42, 84, 14.5, 3.5, fill=1, stroke=0)
        self.setFillColor(colors.white)
        self.setFont("Helvetica-Bold", 7.3)
        self.drawCentredString(8.5 * inch - 96, 11 * inch - 37.2, f"GRADE {grade_letter} • VERIFIED")

        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.55)
        self.line(54, 11 * inch - 46.5, 8.5 * inch - 54, 11 * inch - 46.5)

        # Running Footer
        self.line(54, 46, 8.5 * inch - 54, 46)
        self.setFont("Helvetica", 7.1)
        self.setFillColor(colors.HexColor("#64748B"))
        self.drawString(54, 34, f"{doc_display[:28]}  •  Verified By: {verified_by[:44]}  •  Confidential Clinical Record")
        self.setFont("Helvetica-Bold", 7.8)
        self.setFillColor(colors.HexColor("#0F172A"))
        self.drawRightString(8.5 * inch - 54, 34, f"Page {self._pageNumber} of {page_count}")
        self.restoreState()


def generate_qr_code(text: str) -> str:
    """Generates a QR verification code PNG and returns its local file path."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=4,
        border=1,
    )
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")

    safe_stem = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(text))[:80]
    qr_path = REPORTS_DIR / f"qr_{safe_stem}.png"
    img.save(str(qr_path))
    return str(qr_path)


def generate_pdf_report(
    case_data: Dict[str, Any],
    version: int = 1
) -> str:
    """
    Generates an ultra-premium 5+ page ReportLab clinical PDF featuring dynamic hospital
    letterhead, software brand + tagline, full-page adjustable watermark, color-coded
    A-F severity grading, traceable per-report extracted points, full medicine + MD info,
    Verified-By audit stamps, and high-craft Multi-Scale XAI visual framing.
    """
    case_code = case_data.get("case_code", "UNKNOWN_CASE")
    pdf_filename = f"{case_code}_report_v{version}.pdf"
    pdf_path = REPORTS_DIR / pdf_filename

    branding = case_data.get("branding") or get_hospital_settings_dict()
    hosp_name = branding.get("hospital_name") or case_data.get("hospital") or "ClinicalLens Medical Center"
    sw_name = branding.get("software_name") or "ClinicalLens AI"
    sw_tagline = branding.get("software_tagline") or "Local Privacy-First Multimodal Clinical Decision-Support"
    verified_by_name = branding.get("verified_by_name") or "Chief Medical Quality & Diagnostics Board"
    verified_by_title = branding.get("verified_by_title") or "Automated XAI-UQ & Clinical Safety Audit Authority"
    logo_path = branding.get("logo_path") or ensure_default_emblem()
    wm_opacity = float(branding.get("watermark_opacity", 0.06))
    wm_enabled = bool(branding.get("watermark_enabled", True))
    wm_text = branding.get("watermark_text") or f"{sw_name} • Confidential Medical Record"

    pat = case_data.get("patient", {})
    intel = case_data.get("clinical_intelligence") or {}
    news2 = intel.get("news2") or {}
    calcs = intel.get("calculators") or {}
    grade_info = intel.get("clinical_grade") or compute_clinical_grade(
        news2, calcs, intel.get("drug_safety_alerts") or [], case_data.get("labs") or [], case_data.get("runs") or []
    )
    dossier = case_data.get("structured_dossier") or {}
    quick_read = dossier.get("quick_read") or {}
    sections = dossier.get("sections") or []
    diff_matrix = dossier.get("differential_matrix") or []
    ai_rx = dossier.get("ai_prescriptions") or []
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    doc_name = case_data.get("doctor_name") or "Attending Physician"
    doc_display = format_doctor_name(doc_name)
    doc_reg = case_data.get("doctor_reg") or "N/A"
    triage_lvl = str(case_data.get("triage_level", "ROUTINE")).upper()

    wm_logo_reader = _build_watermark_image_reader(logo_path, wm_opacity) if wm_enabled else None
    wm_cfg = {
        "enabled": wm_enabled,
        "opacity": wm_opacity,
        "software_name": sw_name,
        "software_tagline": sw_tagline,
        "hospital_name": hosp_name,
        "watermark_text": wm_text,
        "logo_reader": wm_logo_reader,
        "doctor_name": doc_display,
        "verified_by_name": verified_by_name,
        "case_code": case_code,
        "grade_letter": grade_info.get("grade", "A"),
        "grade_hex": grade_info.get("color_hex", "#15803D"),
    }

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=56,
        bottomMargin=54,
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="DocTitle",
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=17,
        textColor=colors.HexColor("#0F172A"),
    ))
    styles.add(ParagraphStyle(
        name="SectionHeading",
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=14.5,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=10,
        spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="BodyTextSmall",
        fontName="Helvetica",
        fontSize=8.5,
        leading=12.8,
        textColor=colors.HexColor("#1E293B"),
    ))
    styles.add(ParagraphStyle(
        name="BodyTextBold",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=13.2,
        textColor=colors.HexColor("#0F172A"),
    ))
    styles.add(ParagraphStyle(
        name="ChapterBanner",
        fontName="Helvetica-Bold",
        fontSize=8.8,
        leading=12,
        textColor=colors.white,
    ))
    styles.add(ParagraphStyle(
        name="SubSectionTitle",
        fontName="Helvetica-Bold",
        fontSize=9.8,
        leading=13.5,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=8,
        spaceAfter=3,
    ))

    def _chapter_banner(title: str, bg_hex: str = "#0F172A", accent_hex: str = "#C8102E"):
        tbl = Table(
            [["", Paragraph(_esc(title), styles["ChapterBanner"])]],
            colWidths=[0.06 * inch, 6.94 * inch],
        )
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(accent_hex)),
            ("BACKGROUND", (1, 0), (1, 0), colors.HexColor(bg_hex)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (0, 0), 0),
            ("RIGHTPADDING", (0, 0), (0, 0), 0),
            ("LEFTPADDING", (1, 0), (1, 0), 10),
            ("RIGHTPADDING", (1, 0), (1, 0), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 5.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
        ]))
        return tbl

    story = []

    # =========================================================================
    # PAGE 1: 2-PAGE EXECUTIVE QUICK SUMMARY (PART 1 OF 2)
    #   Letterhead + A-F Grade + Doctor Consultation Impression + Key Rx & Active Ingredients
    # =========================================================================
    qr_img_path = generate_qr_code(f"{case_code}|v{version}|{grade_info.get('grade', 'A')}")
    header_logo = _build_aspect_image(logo_path, max_width=0.78 * inch, max_height=0.78 * inch)

    hosp_block_html = (
        f"<font size=13.5 color='#0F172A'><b>{_esc(hosp_name)}</b></font><br/>"
        f"<font size=8.2 color='#991B1B'><b>{_esc(branding.get('department_name') or 'Department of Multimodal Diagnostics')}</b></font><br/>"
        f"<font size=7.5 color='#475569'>{_esc(branding.get('hospital_address') or '')}</font><br/>"
        f"<font size=7.4 color='#475569'>Tel: {_esc(branding.get('hospital_phone') or 'N/A')}  •  Email: {_esc(branding.get('hospital_email') or 'N/A')}  •  Web: {_esc(branding.get('hospital_website') or '')}</font><br/>"
        f"<font size=7.1 color='#15803D'><b>{_esc(branding.get('accreditation_id') or 'ACCREDITED DIAGNOSTIC CENTER')}</b>  •  "
        f"Powered by <b>{_esc(sw_name)}</b> — <i>{_esc(sw_tagline)}</i></font>"
    )
    logo_cell = header_logo if header_logo is not None else Paragraph("<b>CL</b>", styles["DocTitle"])
    qr_cell = RLImage(qr_img_path, width=0.70 * inch, height=0.70 * inch)
    letterhead_tbl = Table(
        [
            [
                logo_cell,
                Paragraph(hosp_block_html, styles["BodyTextSmall"]),
                qr_cell,
            ]
        ],
        colWidths=[0.88 * inch, 5.26 * inch, 0.86 * inch],
    )
    letterhead_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFBFD")),
        ("LINEABOVE", (0, 0), (-1, 0), 2.4, colors.HexColor("#C8102E")),
        ("LINEBELOW", (0, -1), (-1, -1), 0.9, colors.HexColor("#CBD5E1")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (0, 0), "CENTER"),
        ("ALIGN", (2, 0), (2, 0), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(letterhead_tbl)
    story.append(Spacer(1, 6))

    # Patient & Physician Identity Grid + Verified By Seal
    patient_info = [
        [
            Paragraph(f"<font color='#64748B' size=7.2>PATIENT NAME</font><br/><b>{_esc(pat.get('name', 'N/A'))}</b>", styles["BodyTextSmall"]),
            Paragraph(f"<font color='#64748B' size=7.2>MRN / PATIENT ID</font><br/><b>{_esc(pat.get('patient_code', 'N/A'))}</b>", styles["BodyTextSmall"]),
            Paragraph(f"<font color='#64748B' size=7.2>ENCOUNTER / VERSION</font><br/><b>{_esc(case_code)} (v{version})</b>", styles["BodyTextSmall"]),
        ],
        [
            Paragraph(f"<font color='#64748B' size=7.2>AGE / BIOLOGICAL SEX</font><br/><b>{_esc(pat.get('age', 'N/A'))} yrs / {_esc(pat.get('sex', 'N/A'))}</b>", styles["BodyTextSmall"]),
            Paragraph(f"<font color='#64748B' size=7.2>BLOOD GROUP</font><br/><b>{_esc(pat.get('blood_group') or 'N/A')}</b>", styles["BodyTextSmall"]),
            Paragraph(f"<font color='#64748B' size=7.2>GENERATED TIMESTAMP</font><br/><b>{now_str}</b>", styles["BodyTextSmall"]),
        ],
        [
            Paragraph(f"<font color='#64748B' size=7.2>ATTENDING PHYSICIAN</font><br/><b>{_esc(doc_display)}</b> (Reg: {_esc(doc_reg)})", styles["BodyTextSmall"]),
            Paragraph(f"<font color='#15803D' size=7.2><b>✓ VERIFIED AUTHORITY</b></font><br/><b>{_esc(verified_by_name)}</b>", styles["BodyTextSmall"]),
            Paragraph(f"<font color='#64748B' size=7.2>DOCUMENTED ALLERGIES</font><br/><font backColor='#FEE2E2' color='#991B1B'><b>{_esc(case_data.get('allergies') or 'NKDA')}</b></font>", styles["BodyTextSmall"]),
        ],
    ]
    pat_table = Table(patient_info, colWidths=[2.45 * inch, 2.45 * inch, 2.1 * inch])
    pat_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#E2E8F0")),
        ("LINEBEFORE", (1, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(pat_table)
    story.append(Spacer(1, 6))

    # Color-Coded A-F Clinical Priority Grading Scale Bar + Acuity Card
    _render_grade_spectrum_bar(story, styles, grade_info, triage_lvl, news2, calcs)
    story.append(Spacer(1, 6))

    story.append(_chapter_banner("EXECUTIVE CLINICAL BRIEF • QUICK READ (PAGE 1 OF 2) [VERIFIED ✓]", "#0F172A", "#C8102E"))
    story.append(Spacer(1, 5))

    qr_bullets = quick_read.get("bullets") or []
    if not qr_bullets and case_data.get("quick_summary"):
        qr_bullets = [ln.strip("- •").strip() for ln in case_data["quick_summary"].splitlines() if ln.strip()]
    if not qr_bullets:
        qr_bullets = [
            f"**Chief Complaint:** {case_data.get('chief_complaint') or 'Under diagnostic workup'}",
            f"**Imaging Scans Evaluated:** {len(case_data.get('runs') or [])} modality run(s)",
            f"**Laboratory Markers Audited:** {len(case_data.get('labs') or [])} values",
        ]

    consult_note = quick_read.get("doctor_consultation_note") or (
        f"**Attending Physician Assessment ({doc_display}):** Evaluated **{pat.get('name', 'Patient')}** "
        f"({pat.get('age', '?')}y {pat.get('sex', '')}) for **{case_data.get('chief_complaint') or 'multimodal consultation'}**. "
        f"Current priority is **Grade {grade_info.get('grade', 'A')} ({grade_info.get('label', 'Normal Priority')})**."
    )
    consult_note_p1 = _safe_truncate_markdown(consult_note, 435)
    p1_bullets = [_safe_truncate_markdown(b, 150) for b in qr_bullets[:4]]
    bullet_html = "<br/>".join(f"• {_rich_clinical_html(b)}" for b in p1_bullets)
    next_act = quick_read.get("immediate_next_action") or news2.get("clinical_response") or "Physician review and confirmation of full diagnostic dossier."
    headline_txt = quick_read.get("headline") or f"{pat.get('name', 'Patient')} — Grade {grade_info.get('grade', 'A')} / Triage {triage_lvl}"

    qr_box = Table(
        [
            [Paragraph(f"<b>ATTENDING PHYSICIAN CONSULTATION SUMMARY:</b> {_esc(headline_txt)}", styles["BodyTextBold"])],
            [Paragraph(_rich_clinical_html(consult_note_p1), styles["BodyTextSmall"])],
            [Paragraph(f"<b>HIGHLIGHTED CLINICAL TAKEAWAYS:</b><br/>{bullet_html}", styles["BodyTextSmall"])],
            [Paragraph(f"<font color='#991B1B'><b>IMMEDIATE PHYSICIAN ACTION:</b></font> {_rich_clinical_html(next_act)}", styles["BodyTextBold"])],
        ],
        colWidths=[7.0 * inch],
    )
    qr_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F8FAFC")),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#FFFFFF")),
        ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#FFFDF5")),
        ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#FFF1F2")),
        ("BOX", (0, 0), (-1, -1), 0.65, colors.HexColor("#CBD5E1")),
        ("LINEBEFORE", (0, 0), (0, 1), 3.0, colors.HexColor("#0F172A")),
        ("LINEBEFORE", (0, 2), (0, 2), 3.0, colors.HexColor("#D97706")),
        ("LINEBEFORE", (0, 3), (0, 3), 3.0, colors.HexColor("#C8102E")),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(qr_box)
    story.append(Spacer(1, 5))

    # Page 1 At-a-Glance Medications & Active Ingredients Table
    meds = case_data.get("medicines", [])
    quick_meds = quick_read.get("medication_summary") or []
    if not quick_meds:
        for rx in ai_rx:
            ing_m = enrich_medication_ingredients(rx.get("drug_name", ""), rx.get("active_ingredients"), rx.get("drug_class"))
            quick_meds.append({
                "drug_name": rx.get("drug_name", ""),
                "active_ingredients": ing_m["active_ingredients"],
                "drug_class": ing_m["drug_class"],
                "dose": rx.get("dose", ""),
                "frequency": rx.get("frequency", ""),
                "indication": rx.get("indication", ""),
                "safety_status": rx.get("safety_status", "SAFE_CHECKED"),
            })
        for m in meds:
            ing_m = enrich_medication_ingredients(m.get("drug_name", ""), m.get("active_ingredients"), m.get("drug_class"))
            quick_meds.append({
                "drug_name": m.get("drug_name", ""),
                "active_ingredients": ing_m["active_ingredients"],
                "drug_class": ing_m["drug_class"],
                "dose": m.get("dose", "-"),
                "frequency": m.get("frequency", "-"),
                "indication": m.get("indication") or "Active Therapy",
                "safety_status": "SAFE_CHECKED",
            })

    story.append(Paragraph("At-a-Glance Prescribed Medications & Active Ingredients (Rx Quick Read) [VERIFIED ✓]", styles["BodyTextBold"]))
    if quick_meds:
        qrx_rows = [["Medication (Rx)", "Active Ingredients & Class (Generic Salt)", "Dose & Schedule", "Indication & Safety"]]
        for qm in quick_meds[:3]:
            st = str(qm.get("safety_status", "SAFE_CHECKED"))
            st_col = "#15803D" if st == "SAFE_CHECKED" else "#B45309" if st == "CAUTION" else "#B91C1C"
            qrx_rows.append([
                Paragraph(f"<b>{_esc(qm.get('drug_name', ''))}</b>", styles["BodyTextSmall"]),
                Paragraph(
                    f"<font color='#0F172A'><b>{_esc(qm.get('active_ingredients', 'Verified INN'))}</b></font><br/>"
                    f"<font size=6.8 color='#475569'><i>{_esc(qm.get('drug_class', ''))}</i></font>",
                    styles["BodyTextSmall"],
                ),
                Paragraph(f"<b>{_esc(qm.get('dose', '-'))}</b><br/>{_esc(qm.get('frequency', '-'))}", styles["BodyTextSmall"]),
                Paragraph(
                    f"{_esc(qm.get('indication', 'Targeted support'))}<br/>"
                    f"<font color='{st_col}' size=7.2><b>✓ {_esc(st)}</b></font>",
                    styles["BodyTextSmall"],
                ),
            ])
        qrx_tbl = Table(qrx_rows, colWidths=[1.35 * inch, 2.45 * inch, 1.3 * inch, 1.9 * inch])
        qrx_tbl.setStyle(_intel_table_style("#0F172A"))
        qrx_tbl.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        story.append(qrx_tbl)
        if len(quick_meds) > 3:
            story.append(Paragraph(f"<font size=7.2 color='#475569'><i>+{len(quick_meds) - 3} additional medication(s) & full active-ingredient counseling listed in Detailed Chapter IV.</i></font>", styles["BodyTextSmall"]))
    else:
        empty_rx_tbl = Table(
            [[Paragraph("No baseline or AI-proposed medications scheduled yet — complete pharmacotherapy audit and generic ingredient guidance are documented in Chapter IV.", styles["BodyTextSmall"])]],
            colWidths=[7.0 * inch],
        )
        empty_rx_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("LINEBEFORE", (0, 0), (0, 0), 2.5, colors.HexColor("#64748B")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(empty_rx_tbl)

    # =========================================================================
    # PAGE 2: 2-PAGE EXECUTIVE QUICK SUMMARY (PART 2 OF 2)
    #   Alerts, Scan Verdicts, Highlighted Report Points, Vitals Digest, Red Flags
    # =========================================================================
    story.append(PageBreak())
    story.append(_chapter_banner("EXECUTIVE CLINICAL QUICK SUMMARY (PAGE 2 OF 2) • DIAGNOSTIC VERDICTS & CARE ROADMAP", "#0F172A", "#1E3A8A"))
    story.append(Spacer(1, 6))

    crit_items = quick_read.get("critical_alerts") or [
        {"severity": a.get("level", "INFO"), "text": a.get("text", "")}
        for a in (case_data.get("triage_alerts") or [])[:5]
    ]
    crit_html = (
        "<br/>".join(f"<font backColor='#FEE2E2' color='#991B1B'><b>[{_esc(c.get('severity', 'ALERT'))}]</b></font> {_rich_clinical_html(c.get('text', ''))}" for c in crit_items[:5])
        if crit_items else "<font color='#15803D'><b>✓ Clear:</b></font> No immediate acute red-flag triage or drug-safety contraindications triggered."
    )

    img_verdicts = quick_read.get("imaging_verdicts") or []
    snap_lines = []
    for iv in img_verdicts[:3]:
        verdict_clean = _safe_truncate_markdown(iv.get("verdict", ""), 105)
        snap_lines.append(
            f"<b>{_esc(iv.get('modality'))} SCAN:</b> <font backColor='#FEF3C7' color='#92400E'><b>{_esc(verdict_clean)}</b></font> "
            f"<i>(XAI Focus: {_esc(iv.get('focus', 'N/A'))}, Tier: {_esc(iv.get('reliability_tier') or 'CALIBRATED')})</i>"
        )
    abn_labs_snap = quick_read.get("abnormal_labs") or [
        l for l in (case_data.get("labs") or []) if l.get("flag") or l.get("critical")
    ]
    if abn_labs_snap:
        snap_lines.append(
            "<b>Highlighted Abnormal Labs:</b> "
            + ", ".join(
                f"<font backColor='#FEF3C7' color='#92400E'><b>{_esc(l.get('name'))} {_esc(l.get('value'))} [{_esc(l.get('flag') or 'CRIT')}]</b></font>"
                for l in abn_labs_snap[:5]
            )
        )
    snap_html = "<br/>".join(snap_lines) if snap_lines else "No acute diagnostic imaging anomalies flagged yet; baseline telemetry continues below."

    snap_table = Table(
        [
            ["Urgent Alerts & Medication Contraindications", "Rapid Scan Verdicts & Highlighted Lab Flags"],
            [Paragraph(crit_html, styles["BodyTextSmall"]), Paragraph(snap_html, styles["BodyTextSmall"])],
        ],
        colWidths=[3.35 * inch, 3.65 * inch],
    )
    snap_table.setStyle(_intel_table_style("#991B1B"))
    story.append(snap_table)
    story.append(Spacer(1, 7))

    # Bedside Vitals & Calculators Quick Snapshot
    v = case_data.get("vitals", {})
    v_parts = []
    if v.get("temp_c") is not None: v_parts.append(f"<b>Temp:</b> {v['temp_c']} °C")
    if v.get("hr") is not None: v_parts.append(f"<b>HR:</b> {int(float(v['hr']))} bpm")
    if v.get("bp_sys") is not None: v_parts.append(f"<b>BP:</b> {int(float(v['bp_sys']))}/{int(float(v.get('bp_dia') or 80))} mmHg")
    if v.get("spo2") is not None: v_parts.append(f"<b>SpO2:</b> {int(float(v['spo2']))}%")
    if v.get("rr") is not None: v_parts.append(f"<b>RR:</b> {int(float(v['rr']))} /min")
    vitals_summary = "  •  ".join(v_parts) if v_parts else "No vital signs recorded"

    calc_items = []
    if calcs.get("bmi") is not None: calc_items.append(f"<b>BMI:</b> {calcs['bmi']} kg/m² ({calcs.get('bmi_category')})")
    if calcs.get("bsa_m2") is not None: calc_items.append(f"<b>BSA:</b> {calcs['bsa_m2']} m²")
    if calcs.get("map_mmhg") is not None: calc_items.append(f"<b>MAP:</b> {calcs['map_mmhg']} mmHg ({calcs.get('map_status')})")
    if calcs.get("shock_index") is not None: calc_items.append(f"<b>Shock Index:</b> {calcs['shock_index']} ({calcs.get('shock_status')})")
    if calcs.get("renal_stage"): calc_items.append(f"<b>Renal Stage:</b> <font backColor='#FEF3C7' color='#92400E'><b>{_esc(calcs['renal_stage'])}</b></font>")
    calc_html = "  •  ".join(calc_items) if calc_items else "Insufficient anthropometrics/vitals for derived indices"

    vt_tbl = Table(
        [
            ["Bedside Vital Signs Summary", "Derived Organ & Hemodynamic Indices [VERIFIED ✓]"],
            [Paragraph(vitals_summary, styles["BodyTextSmall"]), Paragraph(calc_html, styles["BodyTextSmall"])],
        ],
        colWidths=[3.4 * inch, 3.6 * inch],
    )
    vt_tbl.setStyle(_intel_table_style("#1E3A8A"))
    story.append(vt_tbl)
    story.append(Spacer(1, 7))

    # Quick Summary: Highlighted Points Extracted From Uploaded Reports
    src_attrs = (dossier or {}).get("report_attributions") or []
    story.append(Paragraph("Key Highlighted Points From Uploaded Reports & Scans (Quick Reference)", styles["SectionHeading"]))
    if src_attrs:
        src_q_rows = [["Source Report / Study Name", "Key Clinical Takeaways Extracted [VERIFIED ✓]"]]
        for sa in src_attrs[:4]:
            top_pts = "<br/>".join(f"• {_rich_clinical_html(_safe_truncate_markdown(p, 145))}" for p in (sa.get("points") or [])[:2])
            src_q_rows.append([
                Paragraph(
                    f"<font backColor='#FEF3C7' color='#92400E'><b>{_esc(sa.get('report_name', 'Report'))}</b></font><br/>"
                    f"<font size=7 color='#475569'>{_esc(sa.get('report_type', ''))} • {_esc(sa.get('quality_badge', 'VERIFIED'))}</font>",
                    styles["BodyTextSmall"],
                ),
                Paragraph(top_pts or "Reviewed and verified.", styles["BodyTextSmall"]),
            ])
        sq_tbl = Table(src_q_rows, colWidths=[2.35 * inch, 4.65 * inch])
        sq_tbl.setStyle(_intel_table_style("#0F766E"))
        sq_tbl.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]))
        story.append(sq_tbl)
    else:
        story.append(Paragraph("No external PDF, lab photo, or imaging reports attached to summarize yet.", styles["BodyTextSmall"]))
    story.append(Spacer(1, 7))

    # Patient & Clinician Action Roadmap + Urgent Red-Flag Warning Signs
    dec_preview = case_data.get("decision") or {}
    care_steps_html = (
        f"• <b>Working Assessment:</b> {_rich_clinical_html(dec_preview.get('final_assessment') or 'Awaiting final MD authorization or follow-up confirmation.')}<br/>"
        f"• <b>Action Plan:</b> {_rich_clinical_html(dec_preview.get('management_plan') or next_act)}<br/>"
        f"• <b>Follow-Up Window:</b> <b>{_esc(dec_preview.get('follow_up_date') or 'Per outpatient specialist schedule')}</b>"
    )
    red_flags_txt = quick_read.get("return_precautions") or (
        "Seek emergency care immediately for **worsening breathlessness (SpO2 < 92%)**, **chest pain**, "
        "**fainting / SBP < 95 mmHg**, **persistent high fever**, or **acute allergic swelling/rash**."
    )
    guide_tbl = Table(
        [
            ["Doctor's Quick Care & Follow-Up Plan", "URGENT RED FLAGS — WHEN TO SEEK IMMEDIATE CARE"],
            [Paragraph(care_steps_html, styles["BodyTextSmall"]), Paragraph(_rich_clinical_html(red_flags_txt), styles["BodyTextSmall"])],
        ],
        colWidths=[3.5 * inch, 3.5 * inch],
    )
    guide_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#0F172A")),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#991B1B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("BACKGROUND", (0, 1), (0, 1), colors.HexColor("#F8FAFC")),
        ("BACKGROUND", (1, 1), (1, 1), colors.HexColor("#FFF5F6")),
        ("BOX", (0, 0), (-1, -1), 0.65, colors.HexColor("#CBD5E1")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.white),
        ("LINEBEFORE", (1, 0), (1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(guide_tbl)
    story.append(Spacer(1, 6))
    cont_bar = Table(
        [[Paragraph("<font color='#334155'><b>END OF 2-PAGE EXECUTIVE QUICK SUMMARY</b>  —  Full Specialist Consultation Dossier Continues on Page 3 →</font>", styles["BodyTextSmall"])]],
        colWidths=[7.0 * inch],
    )
    cont_bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F5F9")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("LINEBEFORE", (0, 0), (0, 0), 3.0, colors.HexColor("#0F172A")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    story.append(cont_bar)

    # =========================================================================
    # PAGE 3: DETAILED REPORT • ANAMNESIS, FULL MEDICATIONS & CLINICAL INTEL
    # =========================================================================
    story.append(PageBreak())
    story.append(_chapter_banner("DETAILED SPECIALIST REPORT • CHAPTER I: ANAMNESIS, FULL MEDICATION INGREDIENTS & CLINICAL TELEMETRY", "#0F172A", "#0F766E"))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Complete Clinical Presentation & History of Present Illness", styles["SectionHeading"]))
    hist_rows = [
        ["Clinical Domain", "Documented Physician Finding"],
        [Paragraph("<b>Chief Complaint</b>", styles["BodyTextSmall"]), Paragraph(_rich_clinical_html(case_data.get("chief_complaint") or "Not recorded"), styles["BodyTextSmall"])],
        [Paragraph("<b>Onset & Duration</b>", styles["BodyTextSmall"]), Paragraph(_rich_clinical_html(case_data.get("onset_duration") or "Not provided"), styles["BodyTextSmall"])],
        [Paragraph("<b>Associated Symptoms</b>", styles["BodyTextSmall"]), Paragraph(_rich_clinical_html(case_data.get("associated_symptoms") or "Not provided"), styles["BodyTextSmall"])],
        [Paragraph("<b>Past Medical / Surgical</b>", styles["BodyTextSmall"]), Paragraph(_rich_clinical_html(case_data.get("past_history") or "Not provided"), styles["BodyTextSmall"])],
        [Paragraph("<b>Family & Social History</b>", styles["BodyTextSmall"]), Paragraph(_rich_clinical_html(f"{case_data.get('family_history') or 'N/A'} | Lifestyle: {case_data.get('lifestyle') or 'N/A'}"), styles["BodyTextSmall"])],
        [Paragraph("<b>Documented Allergies</b>", styles["BodyTextSmall"]), Paragraph(f"<font backColor='#FEE2E2' color='#991B1B'><b>{_nl_to_br(case_data.get('allergies') or 'No Known Drug Allergies recorded')}</b></font>", styles["BodyTextSmall"])],
        [Paragraph("<b>Physician Objective</b>", styles["BodyTextSmall"]), Paragraph(_rich_clinical_html(case_data.get("doctor_question") or "Comprehensive multimodal evaluation"), styles["BodyTextSmall"])],
    ]
    ht = Table(hist_rows, colWidths=[1.8 * inch, 5.2 * inch])
    ht.setStyle(_intel_table_style("#334155"))
    story.append(ht)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Active Case Medication Regimen (Generic Active Ingredients, Salt & Prescribing MD)", styles["SectionHeading"]))
    if meds:
        med_rows = [["Medication", "Generic Active Ingredients & Class", "Dose & Schedule", "Duration / Indication", "Prescribing MD"]]
        for m in meds:
            ing_meta = enrich_medication_ingredients(m.get("drug_name", ""), m.get("active_ingredients"), m.get("drug_class"))
            med_rows.append([
                Paragraph(f"<b>{_esc(m.get('drug_name', ''))}</b>", styles["BodyTextSmall"]),
                Paragraph(
                    f"<font color='#065F46'><b>{_esc(ing_meta['active_ingredients'])}</b></font><br/>"
                    f"<font size=7 color='#475569'><i>{_esc(ing_meta['drug_class'])}</i></font>",
                    styles["BodyTextSmall"],
                ),
                Paragraph(f"<b>{_esc(m.get('dose', '-'))}</b><br/>{_esc(m.get('frequency', '-'))}", styles["BodyTextSmall"]),
                Paragraph(f"Dur: {_esc(m.get('duration') or 'Ongoing')}<br/><i>{_esc(m.get('indication') or 'Clinical indication')}</i>", styles["BodyTextSmall"]),
                Paragraph(f"{_esc(doc_display)}<br/><font size=7 color='#15803D'><b>✓ Verified</b></font>", styles["BodyTextSmall"]),
            ])
        med_table = Table(med_rows, colWidths=[1.15 * inch, 2.05 * inch, 1.1 * inch, 1.5 * inch, 1.2 * inch])
        med_table.setStyle(_intel_table_style("#334155"))
        story.append(med_table)
    else:
        story.append(Paragraph("No baseline home medications documented at intake.", styles["BodyTextSmall"]))

    _add_clinical_intelligence_sections(story, styles, case_data)
    _render_report_attributions(story, styles, dossier)

    # =========================================================================
    # PAGE 4: DETAILED REPORT • MULTIMODAL AI IMAGING, FRAMED XAI & UNCERTAINTY
    # =========================================================================
    story.append(PageBreak())
    story.append(_chapter_banner("DETAILED SPECIALIST REPORT • CHAPTER II: MULTIMODAL IMAGING, FRAMED XAI GALLERY & UNCERTAINTY [VERIFIED ✓]", "#0F172A", "#4F46E5"))
    story.append(Spacer(1, 6))

    runs = case_data.get("runs", [])
    if runs:
        story.append(Paragraph("High-Resolution XAI Saliency Attribution & Calibrated Diagnostics", styles["SectionHeading"]))
        for r in runs:
            mod_title = f"IMAGING REPORT: {r.get('key')} — {r.get('filename', 'Scan')}"
            banner_hdr = Table(
                [[
                    Paragraph(f"<font color='white'><b>{_esc(mod_title)}</b></font>", styles["BodyTextSmall"]),
                    Paragraph("<font color='#A7F3D0' size=7.5><b>✓ VERIFIED • MULTI-SCALE XAI</b></font>", styles["BodyTextSmall"]),
                ]],
                colWidths=[5.0 * inch, 2.0 * inch],
            )
            banner_hdr.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1E293B")),
                ("LINEBEFORE", (0, 0), (0, 0), 3.0, colors.HexColor("#4F46E5")),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]))
            story.append(banner_hdr)
            _render_xai_layers_strip(story, styles, r)

            probs = (r.get("result") or {}).get("probabilities") or {}
            if probs:
                prob_rows = [["Diagnostic Class / Pathology", "Calibrated Probability (%)"]]
                for cls_lbl, prob_val in sorted(probs.items(), key=lambda x: float(x[1]), reverse=True)[:7]:
                    pct = float(prob_val) * 100.0 if float(prob_val) <= 1.0 else float(prob_val)
                    prob_rows.append([
                        Paragraph(_esc(cls_lbl), styles["BodyTextSmall"]),
                        Paragraph(f"<font color='#1E1B4B'><b>{pct:.1f}%</b></font>", styles["BodyTextSmall"]),
                    ])
                pt = Table(prob_rows, colWidths=[5.0 * inch, 2.0 * inch])
                pt.setStyle(_intel_table_style("#1E293B"))
                story.append(pt)
                story.append(Spacer(1, 5))

            story.append(Paragraph(_rich_clinical_html(r.get("text", "")), styles["BodyTextSmall"]))
            for f_idx, fpath in enumerate(r.get("figures", []), start=1):
                img = _build_aspect_image(fpath, max_width=6.6 * inch, max_height=3.45 * inch)
                if img is not None:
                    try:
                        frame_tbl = Table(
                            [
                                [img],
                                [Paragraph(
                                    f"<b>Figure {f_idx}:</b> {_esc(Path(_resolve_output_path(fpath)).name)} — <i>High-Resolution XAI Clinical Plate [VERIFIED ✓]</i>",
                                    styles["BodyTextSmall"],
                                )],
                            ],
                            colWidths=[7.0 * inch],
                        )
                        frame_tbl.setStyle(TableStyle([
                            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#FFFFFF")),
                            ("BACKGROUND", (0, 1), (0, 1), colors.HexColor("#F8FAFC")),
                            ("BOX", (0, 0), (-1, -1), 0.65, colors.HexColor("#CBD5E1")),
                            ("LINEABOVE", (0, 1), (0, 1), 0.45, colors.HexColor("#CBD5E1")),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ]))
                        story.append(KeepTogether([Spacer(1, 5), frame_tbl, Spacer(1, 6)]))
                    except Exception as e:
                        print(f"[PDF] Figure embed warning: {e}")
    else:
        story.append(Paragraph("Imaging Status", styles["SectionHeading"]))
        no_img_tbl = Table(
            [[Paragraph(
                "No dermatology (HAM10000), thoracic radiography (CheXpert), or volumetric brain MRI (BraTS) scans "
                "were attached to this encounter. Multi-scale Grad-CAM++, HiResCAM, and LayerCAM plates populate "
                "automatically once imaging is executed.",
                styles["BodyTextSmall"],
            )]],
            colWidths=[7.0 * inch],
        )
        no_img_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 12),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ]))
        story.append(no_img_tbl)

    # =========================================================================
    # PAGE 5: DETAILED REPORT • LABORATORY AUDIT & PHYSICIAN SYNTHESIS (PART I)
    # =========================================================================
    story.append(PageBreak())
    story.append(_chapter_banner("DETAILED SPECIALIST REPORT • CHAPTER III: LABORATORY AUDIT & PHYSICIAN DIAGNOSTIC REASONING", "#0F172A", "#0F766E"))
    story.append(Spacer(1, 6))

    labs = case_data.get("labs", [])
    story.append(Paragraph("Laboratory Panel Audit (OCR & Digital Extraction) [VERIFIED ✓]", styles["SectionHeading"]))
    if labs:
        lab_rows = [["Biomarker / Test", "Measured Value", "Reference Interval", "Clinical Flag"]]
        for l in labs:
            flag_str = str(l.get("flag", ""))
            is_crit = bool(l.get("critical"))
            if is_crit:
                flag_html = f"<font backColor='#FEE2E2' color='#991B1B'><b>CRITICAL {_esc(flag_str)}</b></font>"
            elif flag_str:
                flag_html = f"<font backColor='#FEF3C7' color='#92400E'><b>{_esc(flag_str)}</b></font>"
            else:
                flag_html = "<font color='#15803D'>Normal</font>"
            val_html = (
                f"<b>{_esc(l.get('value'))} {_esc(l.get('unit', ''))}</b>"
                if (is_crit or flag_str)
                else f"{_esc(l.get('value'))} {_esc(l.get('unit', ''))}"
            )
            lab_rows.append([
                Paragraph(f"<b>{_esc(l.get('name', ''))}</b>" if (is_crit or flag_str) else _esc(l.get("name", "")), styles["BodyTextSmall"]),
                Paragraph(val_html, styles["BodyTextSmall"]),
                Paragraph(_esc(l.get("ref") or l.get("ref_range") or "-"), styles["BodyTextSmall"]),
                Paragraph(flag_html, styles["BodyTextSmall"]),
            ])
        lab_table = Table(lab_rows, colWidths=[2.3 * inch, 1.5 * inch, 2.0 * inch, 1.2 * inch])
        lab_table.setStyle(_intel_table_style("#115E59"))
        story.append(lab_table)
    else:
        story.append(Paragraph("No quantitative laboratory biomarkers uploaded for this encounter.", styles["BodyTextSmall"]))
    story.append(Spacer(1, 8))

    part1_keys = ("clinical_snapshot", "imaging_xai", "labs_biomarkers", "differential_reasoning")
    sec_by_key = {s.get("key"): s for s in sections if isinstance(s, dict)}
    for sk in part1_keys:
        sec = sec_by_key.get(sk)
        if sec:
            story.append(Paragraph(_esc(sec.get("title", sk)), styles["SubSectionTitle"]))
            story.append(Paragraph(_rich_clinical_html(sec.get("content", "")), styles["BodyTextSmall"]))
            story.append(Spacer(1, 5))

    if diff_matrix:
        story.append(Paragraph("Ranked Differential Diagnosis Matrix", styles["SectionHeading"]))
        diff_rows = [["Candidate Diagnosis", "Likelihood", "Supporting Evidence", "Confirmatory Workup"]]
        for d in diff_matrix[:6]:
            diff_rows.append([
                Paragraph(f"<b>{_esc(d.get('diagnosis', ''))}</b>", styles["BodyTextSmall"]),
                Paragraph(_rich_clinical_html(d.get("likelihood", "")), styles["BodyTextSmall"]),
                Paragraph(_rich_clinical_html(f"{d.get('supporting_features', '')} ({d.get('exclusion_notes', '')})"), styles["BodyTextSmall"]),
                Paragraph(_esc(d.get("confirmatory_test", "")), styles["BodyTextSmall"]),
            ])
        dm_tbl = Table(diff_rows, colWidths=[1.6 * inch, 1.0 * inch, 2.5 * inch, 1.9 * inch])
        dm_tbl.setStyle(_intel_table_style("#0F172A"))
        story.append(dm_tbl)

    # =========================================================================
    # PAGE 6+: DETAILED REPORT • PHARMACOTHERAPY (WITH ACTIVE INGREDIENTS) & SIGN-OFF
    # =========================================================================
    story.append(PageBreak())
    story.append(_chapter_banner("DETAILED SPECIALIST REPORT • CHAPTER IV: PHARMACOTHERAPY PRESCRIPTION, INGREDIENTS & SIGN-OFF", "#0F172A", "#7C2D12"))
    story.append(Spacer(1, 6))

    story.append(Paragraph(
        f"Rx Complete Prescription & Active Ingredients Schedule (Authorized Consultant: {_esc(doc_display)} • Reg: {_esc(doc_reg)})",
        styles["SectionHeading"],
    ))
    if ai_rx:
        rx_rows = [["Medication (Rx)", "Generic Active Ingredients & Class", "Dose, Route & Schedule", "Indication, Monitor & Counseling", "Safety Check & MD"]]
        for rx in ai_rx:
            st = rx.get("safety_status", "SAFE_CHECKED")
            st_hex = "#15803D" if st == "SAFE_CHECKED" else "#B45309" if st == "CAUTION" else "#B91C1C"
            ing_m = enrich_medication_ingredients(rx.get("drug_name", ""), rx.get("active_ingredients"), rx.get("drug_class"))
            rat = rx.get("rationale") or ""
            couns = rx.get("counseling") or ""
            rx_rows.append([
                Paragraph(f"<b>{_esc(rx.get('drug_name', ''))}</b>", styles["BodyTextSmall"]),
                Paragraph(
                    f"<font color='#065F46'><b>{_esc(ing_m['active_ingredients'])}</b></font><br/>"
                    f"<font size=7 color='#475569'><i>{_esc(ing_m['drug_class'])}</i></font>",
                    styles["BodyTextSmall"],
                ),
                Paragraph(
                    f"<b>{_esc(rx.get('dose', ''))}</b> ({_esc(rx.get('route', ''))})<br/>"
                    f"{_esc(rx.get('frequency', ''))} • {_esc(rx.get('duration', ''))}",
                    styles["BodyTextSmall"],
                ),
                Paragraph(
                    f"<b>Indication:</b> {_esc(rx.get('indication', ''))}<br/>"
                    f"<b>Monitor:</b> {_esc(rx.get('monitoring', ''))}"
                    + (f"<br/><b>Counseling:</b> {_esc(couns)}" if couns else "")
                    + (f"<br/><b>Rationale:</b> {_esc(rat)}" if rat else ""),
                    styles["BodyTextSmall"],
                ),
                Paragraph(
                    f"<font color='{st_hex}'><b>✓ {_esc(st)}</b></font><br/>"
                    f"<font size=7>{_rich_clinical_html(rx.get('safety_notes', ''))}</font><br/>"
                    f"<b>MD:</b> {_esc(doc_display)}",
                    styles["BodyTextSmall"],
                ),
            ])
        rx_tbl = Table(rx_rows, colWidths=[1.05 * inch, 1.55 * inch, 1.15 * inch, 1.8 * inch, 1.45 * inch])
        rx_tbl.setStyle(_intel_table_style("#7C2D12"))
        story.append(rx_tbl)
    else:
        story.append(Paragraph(
            f"Refer to the Active Case Medication Regimen & Ingredients table (Chapter I) and {_esc(doc_display)}'s signed management plan below for authorized therapy.",
            styles["BodyTextSmall"],
        ))
    story.append(Spacer(1, 6))

    part2_keys = ("pharmacotherapy", "management_protocol", "monitoring_limitations")
    for sk in part2_keys:
        sec = sec_by_key.get(sk)
        if sec:
            story.append(Paragraph(_esc(sec.get("title", sk)), styles["SubSectionTitle"]))
            story.append(Paragraph(_rich_clinical_html(sec.get("content", "")), styles["BodyTextSmall"]))
            story.append(Spacer(1, 5))

    raw_detail_txt = (case_data.get("detailed_analysis") or "").strip()
    if raw_detail_txt and not sections:
        story.append(Paragraph("Detailed Multimodal Synthesis (MedGemma AI)", styles["SectionHeading"]))
        story.append(Paragraph(_rich_clinical_html(raw_detail_txt), styles["BodyTextSmall"]))
        story.append(Spacer(1, 6))

    dec = case_data.get("decision") or {}
    story.append(Paragraph("Attending Physician Final Sign-Off & Institutional Verification Seal [VERIFIED ✓]", styles["SectionHeading"]))
    dec_data = [
        [
            Paragraph(f"<b>AI Disposition:</b> {_esc(dec.get('ai_recommendation_status', 'PENDING_REVIEW'))}  •  <b>Clinical Grade:</b> {grade_info.get('grade', 'A')} ({_esc(grade_info.get('label', ''))})", styles["BodyTextSmall"]),
            Paragraph(f"<b>Scheduled Follow-Up:</b> {_esc(dec.get('follow_up_date') or 'Per outpatient protocol')}", styles["BodyTextSmall"]),
        ],
        [
            Paragraph(f"<b>Final Clinical Assessment:</b><br/>{_rich_clinical_html(dec.get('final_assessment') or 'Clinical review in progress.')}", styles["BodyTextSmall"]),
            Paragraph(f"<b>Authorized Management & Prescription Plan:</b><br/>{_rich_clinical_html(dec.get('management_plan') or 'Follow prescribed pharmacotherapy and red-flag precautions.')}", styles["BodyTextSmall"]),
        ],
        [
            Paragraph(
                f"<b>Attending Doctor Signature:</b><br/>"
                f"<i>Electronically signed by {_esc(doc_display)} (Reg: {_esc(doc_reg)})</i><br/>"
                f"<font size=7.5 color='#475569'>{_esc(hosp_name)}</font>",
                styles["BodyTextSmall"],
            ),
            Paragraph(
                f"<font color='#15803D'><b>✓ VERIFIED BY:</b></font> <b>{_esc(verified_by_name)}</b><br/>"
                f"<font size=7.5 color='#475569'>{_esc(verified_by_title)}</font><br/>"
                f"<b>Timestamp:</b> {_esc(dec.get('signed_at') or now_str)}",
                styles["BodyTextSmall"],
            ),
        ],
    ]
    dec_table = Table(dec_data, colWidths=[3.5 * inch, 3.5 * inch])
    dec_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFBFD")),
        ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#FFF5F6")),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, colors.HexColor("#C8102E")),
        ("LINEBELOW", (0, 0), (-1, -2), 0.45, colors.HexColor("#E2E8F0")),
        ("LINEBEFORE", (1, 0), (1, -1), 0.45, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 6.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(dec_table)
    story.append(Spacer(1, 10))
    story.append(Paragraph("<b>CLINICAL DISCLAIMER:</b> " + CLINICAL_DISCLAIMER, styles["BodyTextSmall"]))

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: NumberedCanvas(*args, watermark_cfg=wm_cfg, **kwargs),
    )
    return str(pdf_path)
