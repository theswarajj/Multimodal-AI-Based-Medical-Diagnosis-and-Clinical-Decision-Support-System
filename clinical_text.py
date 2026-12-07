"""
clinical_text.py - local text extraction, CV OCR enhancement & clinical parsing
===============================================================================
Reads lab reports, prescriptions and notes from PDF, image (OCR), TXT, CSV or
DOCX and turns them into structured clinical data for decision support and
MedGemma synthesis. Nothing leaves the PC.

Capabilities:
  - OpenCV multi-stage OCR preprocessing (auto-deskew, illumination/shadow
    normalization, CLAHE adaptive contrast, bilateral denoising, unsharp mask)
  - Dual-pass OCR confidence scoring & low-confidence numeric line flagging
  - Deterministic rule-based lab parsing across 32+ core biomarkers
  - Clinical entity extraction (medications, vitals mentions, allergies, impressions)
"""

import re
import csv
import threading
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

TEXT_EXTS = (".txt", ".md", ".csv", ".log")
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff")
DOC_EXTS = TEXT_EXTS + IMAGE_EXTS + (".pdf", ".docx")

# =============================================================================
#  ROW RECONSTRUCTION  (turns scattered words/boxes back into table rows)
# =============================================================================

def rows_from_items(items):
    """items: list of (x_left, y_center, height, text[, conf]). Returns list of row strings."""
    if not items:
        return []
    items = sorted(items, key=lambda t: t[1])
    heights = sorted(t[2] for t in items)
    med = heights[len(heights) // 2] or 10.0
    rows, cur, cur_y = [], [], None
    for it in items:
        if cur_y is None or abs(it[1] - cur_y) <= 0.6 * med:
            cur.append(it)
            cur_y = sum(i[1] for i in cur) / len(cur)
        else:
            rows.append(cur)
            cur, cur_y = [it], it[1]
    rows.append(cur)
    return ["  ".join(i[3] for i in sorted(r, key=lambda t: t[0])) for r in rows]


def _rows_with_conf(items):
    """Returns (row_strings, row_conf_pairs) preserving per-row minimum/mean OCR confidence."""
    if not items:
        return [], []
    items = sorted(items, key=lambda t: t[1])
    heights = sorted(t[2] for t in items)
    med = heights[len(heights) // 2] or 10.0
    rows, cur, cur_y = [], [], None
    for it in items:
        if cur_y is None or abs(it[1] - cur_y) <= 0.6 * med:
            cur.append(it)
            cur_y = sum(i[1] for i in cur) / len(cur)
        else:
            rows.append(cur)
            cur, cur_y = [it], it[1]
    rows.append(cur)

    row_strings = []
    row_meta = []
    for r in rows:
        ordered = sorted(r, key=lambda t: t[0])
        line_str = "  ".join(i[3] for i in ordered)
        confs = [float(i[4]) for i in ordered if len(i) > 4 and i[4] is not None]
        mean_c = sum(confs) / len(confs) if confs else 1.0
        row_strings.append(line_str)
        row_meta.append({"line": line_str, "confidence": round(mean_c, 3)})
    return row_strings, row_meta

# =============================================================================
#  OCR + OPENCV PREPROCESSING
# =============================================================================

_OCR = None
_OCR_LOCK = threading.Lock()


def _get_ocr():
    """Return run(np_array) -> [(box, text, conf)]. Tries RapidOCR, then EasyOCR."""
    global _OCR
    if _OCR is not None:
        return _OCR
    with _OCR_LOCK:
        if _OCR is not None:
            return _OCR
        try:
            from rapidocr_onnxruntime import RapidOCR
            eng = RapidOCR()

            def run(img):
                res, _ = eng(img)
                out = []
                for r in (res or []):
                    conf = float(r[2]) if len(r) > 2 and r[2] is not None else 0.90
                    out.append((r[0], r[1], conf))
                return out
            _OCR = run
            return _OCR
        except ImportError:
            pass
        try:
            from rapidocr import RapidOCR
            eng = RapidOCR()

            def run(img):
                out = eng(img)
                boxes = getattr(out, "boxes", None)
                txts = getattr(out, "txts", None)
                scores = getattr(out, "scores", None)
                if boxes is None or txts is None:
                    return []
                res = []
                for idx, (b, t) in enumerate(zip(boxes, txts)):
                    conf = float(scores[idx]) if scores is not None and idx < len(scores) else 0.90
                    res.append((b.tolist() if hasattr(b, "tolist") else b, t, conf))
                return res
            _OCR = run
            return _OCR
        except ImportError:
            pass
        try:
            import easyocr
            reader = easyocr.Reader(["en"], gpu=False, verbose=False)

            def run(img):
                return [(b, t, float(c)) for b, t, c in reader.readtext(img)]
            _OCR = run
            return _OCR
        except ImportError:
            pass
    raise RuntimeError("No OCR engine installed. Run:  python -m pip install rapidocr-onnxruntime")


def _preprocess_for_ocr(arr):
    """
    Applies OpenCV medical document enhancement:
      1. Resolution normalization (1600-2800px longest side)
      2. Deskew correction via morphological minAreaRect
      3. Illumination / shadow normalization
      4. CLAHE adaptive contrast enhancement
      5. Bilateral denoising + crisp unsharp mask
    Returns (enhanced_rgb_array, steps_list).
    """
    import numpy as np
    steps: List[str] = []

    try:
        import cv2
    except ImportError:
        return arr, ["pil_fallback"]

    img = arr.copy()
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)

    h, w = img.shape[:2]
    longest = max(h, w)
    if longest < 1600:
        s = 1600.0 / max(longest, 1)
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_CUBIC)
        steps.append(f"upscale({s:.1f}x)")
    elif longest > 2800:
        s = 2800.0 / longest
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        steps.append("downscale")

    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)

    # Deskew small camera tilt (0.4 deg to 18 deg)
    try:
        _, bin_inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        # Connect words along horizontal lines so minAreaRect aligns to text lines
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 3))
        dilated = cv2.dilate(bin_inv, kernel, iterations=1)
        coords = np.column_stack(np.where(dilated > 0))
        if len(coords) > 200:
            angle = cv2.minAreaRect(coords)[-1]
            if angle < -45:
                angle = -(90 + angle)
            else:
                angle = -angle
            if 0.4 <= abs(angle) <= 18.0:
                gh, gw = gray.shape
                M = cv2.getRotationMatrix2D((gw / 2.0, gh / 2.0), angle, 1.0)
                gray = cv2.warpAffine(gray, M, (gw, gh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
                steps.append(f"deskew({angle:+.1f}deg)")
    except Exception:
        pass

    # Uneven illumination / shadow division normalization
    try:
        ksize = max(31, (min(gray.shape[:2]) // 25) | 1)
        bg = cv2.medianBlur(gray, min(ksize, 51))
        norm = cv2.divide(gray, bg, scale=255)
        steps.append("illumination_norm")
    except Exception:
        norm = gray

    # CLAHE contrast boost for faint print/ink
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    contrast = clahe.apply(norm)
    steps.append("clahe")

    # Edge-preserving bilateral denoise + subtle unsharp mask
    denoised = cv2.bilateralFilter(contrast, d=5, sigmaColor=40, sigmaSpace=40)
    blur = cv2.GaussianBlur(denoised, (0, 0), sigmaX=1.0)
    sharpened = cv2.addWeighted(denoised, 1.35, blur, -0.35, 0)
    steps.extend(["bilateral_denoise", "sharpen"])

    return cv2.cvtColor(sharpened, cv2.COLOR_GRAY2RGB), steps


def _run_ocr_with_telemetry(arr):
    """Runs OCR and returns (row_strings, telemetry_dict)."""
    raw_items = []
    confs = []
    for res_item in _get_ocr()(arr):
        box = res_item[0]
        text = res_item[1]
        conf = float(res_item[2]) if len(res_item) > 2 else 0.90
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        raw_items.append((min(xs), (min(ys) + max(ys)) / 2.0, max(ys) - min(ys), str(text), conf))
        confs.append(conf)

    row_strings, row_meta = _rows_with_conf(raw_items)
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    low_lines = [
        rm for rm in row_meta
        if rm["confidence"] < 0.75 and re.search(r"\d", rm["line"])
    ]

    if mean_conf >= 0.88:
        grade = "HIGH_FIDELITY"
    elif mean_conf >= 0.72:
        grade = "MODERATE"
    else:
        grade = "LOW_QUALITY_REVIEW"

    return row_strings, {
        "mean_confidence": round(mean_conf, 3),
        "word_count": len(confs),
        "quality_grade": grade,
        "low_confidence_lines": low_lines[:8],
    }


def ocr_array(arr):
    rows, _ = _run_ocr_with_telemetry(arr)
    return rows


def ocr_image_file(path, return_telemetry: bool = False):
    from PIL import Image
    import numpy as np

    img = Image.open(str(path)).convert("RGB")
    raw_arr = np.array(img)
    enhanced_arr, steps = _preprocess_for_ocr(raw_arr)
    rows_enh, tel_enh = _run_ocr_with_telemetry(enhanced_arr)

    # Smart dual-pass verification: fallback to clean resized original if enhanced pass dropped content
    best_rows, best_tel, chosen_steps = rows_enh, tel_enh, steps
    score_enh = tel_enh["word_count"] * max(tel_enh["mean_confidence"], 0.1)
    if tel_enh["mean_confidence"] < 0.76 or tel_enh["word_count"] < 5:
        w, h = img.size
        longest = max(w, h)
        if longest < 1400:
            s = 1400.0 / max(longest, 1)
            raw_resized = np.array(img.resize((int(w * s), int(h * s))))
        else:
            raw_resized = raw_arr
        rows_raw, tel_raw = _run_ocr_with_telemetry(raw_resized)
        score_raw = tel_raw["word_count"] * max(tel_raw["mean_confidence"], 0.1)
        if score_raw > score_enh * 1.05:
            best_rows, best_tel, chosen_steps = rows_raw, tel_raw, ["dual_pass_raw_selected"]
        else:
            chosen_steps.append("dual_pass_enhanced_selected")

    best_tel["preprocessing_steps"] = chosen_steps
    if return_telemetry:
        return best_rows, best_tel
    return best_rows

# =============================================================================
#  FILE READERS
# =============================================================================

def _read_pdf(path):
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            raise RuntimeError("PDF support needs PyMuPDF:  python -m pip install pymupdf")
    import numpy as np

    doc = fitz.open(str(path))
    lines, ocr_pages, n_pages = [], 0, len(doc)
    ocr_confs: List[float] = []
    low_conf_lines: List[Dict[str, Any]] = []
    steps_seen: List[str] = []

    for page in doc:
        words = page.get_text("words")
        items = [(w[0], (w[1] + w[3]) / 2.0, (w[3] - w[1]), w[4]) for w in words]
        page_lines = rows_from_items(items)
        if sum(len(l) for l in page_lines) < 40:          # scanned page -> CV preprocess + OCR
            pix = page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5), alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            enh_arr, steps = _preprocess_for_ocr(arr)
            page_lines, tel = _run_ocr_with_telemetry(enh_arr)
            ocr_confs.append(tel["mean_confidence"])
            low_conf_lines.extend(tel.get("low_confidence_lines", []))
            for st in steps:
                if st not in steps_seen:
                    steps_seen.append(st)
            ocr_pages += 1
        lines.extend(page_lines)
        lines.append("")
    doc.close()

    if ocr_pages == 0:
        method = "pdf-text"
        tel_out = {
            "mean_confidence": 1.0,
            "quality_grade": "HIGH_FIDELITY",
            "preprocessing_steps": ["native_pdf_text"],
            "low_confidence_lines": [],
            "ocr_pages": 0,
            "total_pages": n_pages,
        }
    else:
        method = "pdf-ocr" if ocr_pages == n_pages else "pdf-text+ocr"
        mean_c = sum(ocr_confs) / len(ocr_confs) if ocr_confs else 0.85
        tel_out = {
            "mean_confidence": round(mean_c, 3),
            "quality_grade": "HIGH_FIDELITY" if mean_c >= 0.88 else "MODERATE" if mean_c >= 0.72 else "LOW_QUALITY_REVIEW",
            "preprocessing_steps": steps_seen,
            "low_confidence_lines": low_conf_lines[:8],
            "ocr_pages": ocr_pages,
            "total_pages": n_pages,
        }
    return "\n".join(lines), method, tel_out


def _read_docx(path):
    try:
        import docx
    except ImportError:
        raise RuntimeError("DOCX support needs python-docx:  python -m pip install python-docx")
    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for table in d.tables:
        for row in table.rows:
            parts.append("  ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def _read_csv(path):
    rows = []
    with open(str(path), newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f):
            rows.append("  ".join(c.strip() for c in row))
    return "\n".join(rows)


def extract_text_detailed(path):
    """Returns (text, method, telemetry_dict)."""
    path = Path(path)
    ext = path.suffix.lower()
    default_tel = {
        "mean_confidence": 1.0,
        "quality_grade": "HIGH_FIDELITY",
        "preprocessing_steps": [],
        "low_confidence_lines": [],
    }
    if ext == ".csv":
        return _read_csv(path), "csv", default_tel
    if ext in TEXT_EXTS:
        return path.read_text(encoding="utf-8", errors="replace"), "text", default_tel
    if ext == ".docx":
        return _read_docx(path), "docx", default_tel
    if ext == ".pdf":
        return _read_pdf(path)
    if ext in IMAGE_EXTS:
        rows, tel = ocr_image_file(path, return_telemetry=True)
        return "\n".join(rows), "ocr-cv", tel
    raise ValueError("Unsupported file type: %s" % ext)


def extract_text(path):
    text, method, _ = extract_text_detailed(path)
    return text, method

# =============================================================================
#  LAB PARSING (32+ CORE BIOMARKERS + OCR NORMALIZATION)
# =============================================================================

_NUM = r"\d[\d,]*\.?\d*"
LINE_RE = re.compile(
    r"^\s*(?P<name>[A-Za-z][A-Za-z0-9 ()/%.,'+\-]{1,48}?)\s*[:|]?\s+"
    r"(?P<value>[<>]?\s*" + _NUM + r")(?P<tail>.*)$")
RANGE_RE = re.compile(r"(%s)\s*(?:-|\u2013|\u2014|to)\s*(%s)" % (_NUM, _NUM))
UPPER_RE = re.compile(r"(?:<=|<|\u2264|up\s*to|upto)\s*(%s)" % _NUM, re.I)
LOWER_RE = re.compile(r"(?:>=|>|\u2265)\s*(%s)" % _NUM)
FLAG_RE = re.compile(r"(?<![A-Za-z])(HH|LL|H|L|HIGH|LOW|High|Low|CRITICAL|ABNORMAL)(?![A-Za-z])")
DATE_RE = re.compile(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b")
BLOCK_RE = re.compile(
    r"^(date|age|page|phone|mobile|reg|registration|id|sample|collected|received|reported|bill|"
    r"lab|dr|ref|patient|name|sex|gender|doctor|barcode|accession|time|no|sr)\b", re.I)
HEADER_RE = re.compile(r"(range|interval|normal|reference|method|specimen|remarks|note)", re.I)

# (low, high) critical limits are applied only when the unit is recognised.
ANALYTES = [
    {"name": "HbA1c", "pat": r"hba1c|a1c|glyc(o)?sylated|glycated", "units": ("%",),
     "range": (4.0, 5.6), "crit": (None, None)},
    {"name": "Hemoglobin", "pat": r"^(hemoglobin|haemoglobin|hb|hgb)\b(?!.*(corpuscular|mch|a1c))",
     "units": ("g/dl", "gm/dl", "g%", "gms/dl"),
     "range": {"M": (13.0, 17.0), "F": (12.0, 15.5)}, "crit": (7.0, None)},
    {"name": "RBC", "pat": r"^(rbc|red blood cell|erythrocyte)", "units": ("106/ul", "mill/mm3", "1012/l", "m/ul"),
     "range": {"M": (4.5, 5.9), "F": (4.1, 5.1)}, "crit": (None, None)},
    {"name": "Hematocrit", "pat": r"^(hematocrit|haematocrit|hct|pcv)\b", "units": ("%",),
     "range": {"M": (40.0, 52.0), "F": (36.0, 48.0)}, "crit": (20.0, 60.0)},
    {"name": "MCV", "pat": r"^mcv\b|mean corpuscular volume", "units": ("fl",),
     "range": (80.0, 100.0), "crit": (None, None)},
    {"name": "WBC", "pat": r"^(wbc|tlc|total (leu[ck]ocyte|wbc)( count)?|white blood cell)",
     "units": "count", "range": (4.0, 11.0), "crit": (1.0, 30.0)},
    {"name": "Neutrophils", "pat": r"^neutrophil", "units": ("%",),
     "range": (40.0, 75.0), "crit": (None, None)},
    {"name": "Lymphocytes", "pat": r"^lymphocyte", "units": ("%",),
     "range": (20.0, 45.0), "crit": (None, None)},
    {"name": "Platelets", "pat": r"^(platelet|plt)(?!.*(width|volume|ratio|distribution))",
     "units": "count", "range": (150.0, 450.0), "crit": (20.0, 1000.0)},
    {"name": "ESR", "pat": r"^esr\b|erythrocyte sedimentation", "units": ("mm/hr", "mm/h"),
     "range": (0.0, 20.0), "crit": (None, None)},
    {"name": "BUN", "pat": r"^bun\b|blood urea nitrogen", "units": ("mg/dl",),
     "range": (7.0, 20.0), "crit": (None, 100.0)},
    {"name": "Urea", "pat": r"^(blood |serum )?urea\b(?!.*nitrogen)", "units": ("mg/dl",),
     "range": (15.0, 45.0), "crit": (None, None)},
    {"name": "Creatinine", "pat": r"^(serum )?creatinine(?!.*(clearance|ratio|urine))",
     "units": ("mg/dl",), "range": (0.6, 1.3), "crit": (None, 5.0)},
    {"name": "eGFR", "pat": r"^egfr\b|estimated gfr", "units": ("ml/min", "ml/min/1.73m2"),
     "range": (60.0, 140.0), "crit": (15.0, None)},
    {"name": "Uric Acid", "pat": r"^(serum )?uric acid", "units": ("mg/dl",),
     "range": {"M": (3.4, 7.0), "F": (2.4, 6.0)}, "crit": (None, None)},
    {"name": "ALT", "pat": r"^(alt|sgpt|alanine)", "units": ("u/l", "iu/l"),
     "range": (0.0, 40.0), "crit": (None, 500.0)},
    {"name": "AST", "pat": r"^(ast|sgot|aspartate)", "units": ("u/l", "iu/l"),
     "range": (0.0, 40.0), "crit": (None, 500.0)},
    {"name": "ALP", "pat": r"^(alp|alkaline phosphatase)", "units": ("u/l", "iu/l"),
     "range": (35.0, 130.0), "crit": (None, None)},
    {"name": "Total bilirubin", "pat": r"^(total bilirubin|bilirubin,? total|bilirubin)$",
     "units": ("mg/dl",), "range": (0.1, 1.2), "crit": (None, 15.0)},
    {"name": "Direct bilirubin", "pat": r"^(direct bilirubin|bilirubin,? direct|conjugated bilirubin)",
     "units": ("mg/dl",), "range": (0.0, 0.3), "crit": (None, None)},
    {"name": "Albumin", "pat": r"^(serum )?albumin\b", "units": ("g/dl",),
     "range": (3.5, 5.2), "crit": (1.5, None)},
    {"name": "Total Protein", "pat": r"^total protein", "units": ("g/dl",),
     "range": (6.0, 8.3), "crit": (None, None)},
    {"name": "Sodium", "pat": r"^(serum )?(sodium|na\+?)$", "units": ("mmol/l", "meq/l"),
     "range": (135.0, 145.0), "crit": (120.0, 160.0)},
    {"name": "Potassium", "pat": r"^(serum )?(potassium|k\+?)$", "units": ("mmol/l", "meq/l"),
     "range": (3.5, 5.1), "crit": (2.5, 6.0)},
    {"name": "Chloride", "pat": r"^(serum )?(chloride|cl\-?)$", "units": ("mmol/l", "meq/l"),
     "range": (96.0, 106.0), "crit": (80.0, 120.0)},
    {"name": "Calcium", "pat": r"^(serum )?(calcium|ca\+?)$", "units": ("mg/dl",),
     "range": (8.5, 10.5), "crit": (6.5, 13.0)},
    {"name": "Total Cholesterol", "pat": r"^(total )?cholesterol", "units": ("mg/dl",),
     "range": (0.0, 200.0), "crit": (None, None)},
    {"name": "LDL", "pat": r"^ldl( cholesterol)?", "units": ("mg/dl",),
     "range": (0.0, 100.0), "crit": (None, None)},
    {"name": "HDL", "pat": r"^hdl( cholesterol)?", "units": ("mg/dl",),
     "range": (40.0, 120.0), "crit": (None, None)},
    {"name": "Triglycerides", "pat": r"^triglyceride", "units": ("mg/dl",),
     "range": (0.0, 150.0), "crit": (None, 1000.0)},
    {"name": "TSH", "pat": r"^tsh|thyroid stimulating", "units": ("miu/l", "uiu/ml", "miu/ml"),
     "range": (0.4, 4.0), "crit": (None, None)},
    {"name": "CRP", "pat": r"^(crp|c[- ]reactive)", "units": ("mg/l", "mg/dl"),
     "range": (0.0, 5.0), "crit": (None, None)},
    {"name": "Troponin", "pat": r"^troponin", "units": ("ng/ml", "ng/l", "pg/ml"),
     "range": None, "crit": (None, None)},
    {"name": "D-Dimer", "pat": r"^d[- ]?dimer", "units": ("ug/ml", "ng/ml", "mg/l"),
     "range": (0.0, 0.5), "crit": (None, None)},
    {"name": "BNP", "pat": r"^(nt[- ]?pro[- ]?bnp|bnp)\b", "units": ("pg/ml",),
     "range": (0.0, 125.0), "crit": (None, None)},
    {"name": "Glucose", "pat": r"glucose|^fbs$|^rbs$|^ppbs$|blood sugar", "units": ("mg/dl",),
     "range": (70.0, 140.0), "crit": (40.0, 450.0)},
]


def _f(s):
    return float(s.replace(",", "").rstrip(".").strip())


def _normalize_ocr_line(line: str) -> str:
    """Repairs common OCR artifacts in unit strings while leaving medical words intact."""
    line = re.sub(r"\bmg/d[1lI]\b", "mg/dL", line, flags=re.I)
    line = re.sub(r"\bg/d[1lI]\b", "g/dL", line, flags=re.I)
    line = re.sub(r"\bmmo[1lI]/[l1I]\b", "mmol/L", line, flags=re.I)
    line = re.sub(r"\buIU/m[1lI]\b", "uIU/mL", line, flags=re.I)
    return line


def norm_unit(u):
    u = (u or "").lower().replace("\u00b5", "u").replace("\u03bc", "u").replace("\u00b3", "3")
    u = u.replace(" ", "").replace("^", "").replace("*", "")
    return re.sub(r"^x", "", u)


def _count_to_thousands(value, unit):
    """WBC / platelet value -> x10^3/uL, or None if the unit is unclear."""
    u = norm_unit(unit)
    if any(s in u for s in ("103/ul", "103/mm3", "109/l", "thou", "k/ul")):
        return value
    if "lakh" in u:
        return value * 100.0
    if any(s in u for s in ("/cumm", "/mm3", "/ul")):
        return value / 1000.0
    return None


def _convert(an, value, unit):
    if an["units"] == "count":
        return _count_to_thousands(value, unit)
    return value if norm_unit(unit) in an["units"] else None


def match_analyte(name):
    n = re.sub(r"[^a-z0-9+%,/ ]", " ", name.lower())
    n = " ".join(n.split())
    for an in ANALYTES:
        if re.search(an["pat"], n):
            return an
    return None


def _evaluate(lab, an, sex):
    v, unit = lab["value"], lab["unit"]
    lo, hi = lab["ref_low"], lab["ref_high"]
    flag, src = "", ""
    if lo is not None or hi is not None:
        src = "report"
        if lo is not None and v < lo:
            flag = "L"
        elif hi is not None and v > hi:
            flag = "H"
    elif lab["flag_ocr"]:
        raw_f = lab["flag_ocr"].upper()
        if raw_f in ("H", "HH", "HIGH"):
            flag = "H"
        elif raw_f in ("L", "LL", "LOW"):
            flag = "L"
        else:
            flag = raw_f[0]
        src = "report-flag"
    elif an and an.get("range"):
        conv = _convert(an, v, unit)
        rng = an["range"]
        if isinstance(rng, dict):
            rng = rng.get(sex)
        if conv is not None and rng:
            src = "generic"
            lab["ref"] = "%g-%g (generic adult range)" % rng
            if conv < rng[0]:
                flag = "L"
            elif conv > rng[1]:
                flag = "H"
    crit = False
    if an:
        conv = _convert(an, v, unit)
        c_lo, c_hi = an["crit"]
        if conv is not None:
            if c_lo is not None and conv < c_lo:
                crit, flag = True, "L"
            elif c_hi is not None and conv > c_hi:
                crit, flag = True, "H"
    lab["flag"], lab["ref_source"], lab["critical"] = flag, src, crit


def parse_labs(text, sex=None):
    """sex: 'M', 'F' or None. Returns a list of lab dicts."""
    labs, seen = [], set()
    for raw in text.splitlines():
        line = _normalize_ocr_line(" ".join(raw.replace("|", "  ").split()))
        if len(line) < 4 or DATE_RE.search(line):
            continue
        m = LINE_RE.match(line)
        if not m:
            continue
        name = m.group("name").strip(" .:-,")
        if (not name or len(name.split()) > 6 or BLOCK_RE.match(name) or HEADER_RE.search(name)):
            continue
        try:
            value = _f(m.group("value").lstrip("<>").strip())
        except ValueError:
            continue
        tail = m.group("tail").strip()
        unit, rest = "", tail
        if tail:
            first, _, remainder = tail.partition(" ")
            if (re.search(r"[A-Za-z\u00b5\u03bc%]", first) and not FLAG_RE.fullmatch(first.strip("()[]"))
                    and first.lower() not in ("to", "up", "upto", "normal", "low", "high")):
                unit, rest = first.strip("()[]"), remainder
        lo = hi = None
        rm = RANGE_RE.search(rest)
        if rm:
            try:
                a, b = _f(rm.group(1)), _f(rm.group(2))
                if a < b:
                    lo, hi = a, b
            except ValueError:
                pass
        if lo is None and hi is None:
            um = UPPER_RE.search(rest)
            lm = LOWER_RE.search(rest)
            try:
                if um:
                    hi = _f(um.group(1))
                elif lm:
                    lo = _f(lm.group(1))
            except ValueError:
                pass
        fm = FLAG_RE.search(rest)
        an = match_analyte(name)
        if an is None and lo is None and hi is None:
            continue
        key = (name.lower(), value)
        if key in seen:
            continue
        seen.add(key)
        if lo is not None and hi is not None:
            ref = "%g-%g" % (lo, hi)
        elif hi is not None:
            ref = "<%g" % hi
        elif lo is not None:
            ref = ">%g" % lo
        else:
            ref = ""
        lab = {"name": name, "value": value, "unit": unit, "ref": ref,
               "ref_low": lo, "ref_high": hi, "flag_ocr": fm.group(1) if fm else "",
               "flag": "", "ref_source": "", "critical": False}
        _evaluate(lab, an, sex)
        labs.append(lab)
    return labs


def extract_clinical_entities(text: str) -> Dict[str, List[str]]:
    """
    Deterministic clinical entity extraction from OCR / typed medical documents.
    Extracts medication regimens, vital mentions, allergies, and impression lines.
    """
    meds: List[str] = []
    vitals_mentions: List[str] = []
    allergies: List[str] = []
    impressions: List[str] = []

    med_re = re.compile(
        r"\b(?:Tab\.?|Cap\.?|Syp\.?|Inj\.?|Rx)?\s*([A-Z][a-zA-Z0-9\-]{2,24}\s+\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|IU)(?:\s+(?:OD|BD|BID|TDS|TID|QID|HS|PRN|SOS|daily|twice daily))?)",
        re.I,
    )
    vital_re = re.compile(
        r"\b(?:BP|Blood Pressure|SpO2|HR|Heart Rate|Temp|Temperature|RR)\s*[:=]?\s*\d{2,3}(?:/\d{2,3}|\.\d+)?\s*(?:%|mmHg|bpm|C|F|/min)?",
        re.I,
    )

    for line in (text or "").splitlines():
        clean = " ".join(line.split())
        if not clean:
            continue
        for m in med_re.findall(clean):
            val = m.strip()
            if val not in meds and len(meds) < 12:
                meds.append(val)
        for v in vital_re.findall(clean):
            val = v.strip()
            if val not in vitals_mentions and len(vitals_mentions) < 10:
                vitals_mentions.append(val)
        if re.search(r"\b(allerg|nkda|hypersensitiv)", clean, re.I) and len(allergies) < 6:
            allergies.append(clean[:140])
        if re.search(r"\b(impression|conclusion|diagnosis|assessment|critical|urgent)\b", clean, re.I) and len(impressions) < 6:
            impressions.append(clean[:180])

    return {
        "medications": meds,
        "vitals_mentions": vitals_mentions,
        "allergies": allergies,
        "impressions": impressions,
    }


def _lab_str(l):
    s = "%s %g%s" % (l["name"], l["value"], (" " + l["unit"]) if l["unit"] else "")
    bits = []
    if l["flag"]:
        bits.append({"H": "HIGH", "L": "LOW"}.get(l["flag"], l["flag"]))
    if l["critical"]:
        bits.append("CRITICAL")
    if l["ref"]:
        bits.append("ref " + l["ref"])
    return s + (" (" + "; ".join(bits) + ")" if bits else "")


def labs_to_text(labs, max_each=25):
    if not labs:
        return ""
    crit = [l for l in labs if l["critical"]]
    abn = [l for l in labs if l["flag"] and not l["critical"]]
    nrm = [l for l in labs if not l["flag"]]
    out = ["LAB RESULTS (auto-extracted by rules; verify against the source report)"]
    if crit:
        out.append("- CRITICAL: " + "; ".join(_lab_str(l) for l in crit[:max_each]))
    if abn:
        out.append("- Abnormal: " + "; ".join(_lab_str(l) for l in abn[:max_each]))
    if nrm:
        out.append("- No abnormal flag: " + ", ".join("%s %g" % (l["name"], l["value"]) for l in nrm[:max_each]))
    return "\n".join(out)


def lab_table(labs):
    """Plain-text table for the saved report."""
    if not labs:
        return []
    rows = ["  %-28s %-14s %-26s %s" % ("Test", "Value", "Reference", "Flag")]
    for l in labs:
        val = "%g %s" % (l["value"], l["unit"])
        flag = {"H": "HIGH", "L": "LOW"}.get(l["flag"], "")
        if l["critical"]:
            flag = "CRITICAL " + flag
        rows.append("  %-28s %-14s %-26s %s" % (l["name"][:28], val[:14], (l["ref"] or "-")[:26], flag))
    return rows

# =============================================================================
#  DOCUMENT PROCESSING
# =============================================================================

def classify(text, labs, filename=""):
    if len(labs) >= 3:
        return "labs"
    meds = len(re.findall(r"\b(tab|tablet|cap|capsule|syp|syrup|inj|mg|mcg|bd|od|tds|qid|bid|sos)\b",
                          text, re.I))
    if meds >= 3 or re.search(r"prescri|\brx\b|medic|drug", filename, re.I):
        return "medication"
    return "report"


def _finish(name, text, method, sex, ocr_telemetry=None):
    labs = parse_labs(text, sex)
    entities = extract_clinical_entities(text)
    return {
        "file": name,
        "method": method,
        "text": text,
        "labs": labs,
        "kind": classify(text, labs, name),
        "ocr_telemetry": ocr_telemetry or {
            "mean_confidence": 1.0,
            "quality_grade": "HIGH_FIDELITY",
            "preprocessing_steps": [],
            "low_confidence_lines": [],
        },
        "entities": entities,
        "error": None,
    }


def process_document(path, sex=None):
    path = Path(path)
    try:
        text, method, tel = extract_text_detailed(path)
        return _finish(path.name, text, method, sex, tel)
    except Exception as e:
        return {
            "file": path.name,
            "method": "",
            "text": "",
            "labs": [],
            "kind": "report",
            "ocr_telemetry": {
                "mean_confidence": 0.0,
                "quality_grade": "ERROR",
                "preprocessing_steps": [],
                "low_confidence_lines": [],
            },
            "entities": {"medications": [], "vitals_mentions": [], "allergies": [], "impressions": []},
            "error": str(e),
        }


def process_typed(text, sex=None):
    return _finish("typed input", text, "typed", sex, {
        "mean_confidence": 1.0,
        "quality_grade": "HIGH_FIDELITY",
        "preprocessing_steps": ["direct_text"],
        "low_confidence_lines": [],
    })


def _clip(text, n):
    text = text.strip()
    return text if len(text) <= n else text[:n].rstrip() + " ... [truncated]"


def docs_to_prompt(docs, total_chars=3000):
    """Text block for the LLM: lab summary first, extracted entities, then clipped free text."""
    labs = [l for d in docs for l in d.get("labs", [])]
    out = []
    lt = labs_to_text(labs)
    if lt:
        out.append(lt)
    budget = total_chars
    for d in docs:
        if d.get("error") or d["kind"] == "labs" or not d["text"].strip():
            continue
        title = {"medication": "PRESCRIPTION / MEDICATION TEXT", "report": "OTHER REPORT / NOTES TEXT"}[d["kind"]]
        chunk = _clip(d["text"], max(300, min(1500, budget)))
        out.append("%s (%s; OCR/extraction may contain errors):\n%s" % (title, d["file"], chunk))
        budget -= len(chunk)
        if budget <= 0:
            break
    return "\n\n".join(out)
