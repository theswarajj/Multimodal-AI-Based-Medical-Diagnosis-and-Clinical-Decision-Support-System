import os
import sys
import json
import time
import threading
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

# Ensure project root is on sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import clinical_text as ct
import app as cli_app
from backend.clinical_intelligence import build_clinical_intelligence_bundle
from backend.clinical_dossier import (
    apply_doctor_suggestions_to_dossier,
    build_structured_clinical_dossier,
)


def extract_document_text(file_path: str, sex_letter: Optional[str] = None) -> Dict[str, Any]:
    """Wraps clinical_text.process_document to extract text and parse labs."""
    return ct.process_document(file_path, sex_letter)


def extract_typed_text(text: str, sex_letter: Optional[str] = None) -> Dict[str, Any]:
    """Wraps clinical_text.process_typed."""
    return ct.process_typed(text, sex_letter)


def parse_raw_labs(text: str, sex_letter: Optional[str] = None) -> List[Dict[str, Any]]:
    """Wraps clinical_text.parse_labs."""
    return ct.parse_labs(text, sex_letter)


# =============================================================================
#  IN-MEMORY GPU MODEL CACHE & BACKGROUND STARTUP PRE-WARM ENGINE
# =============================================================================
# Replicates and extends app.py's background pre-warming so first scan is ~1-3s
# instead of waiting 2+ minutes for cold torch/timm/CUDA/checkpoint initialization.

_GPU_MODEL_CACHE: Dict[str, Any] = {}
_CACHE_LOCK = threading.RLock()
_LOAD_LOCKS: Dict[str, threading.RLock] = {
    "XRAY": threading.RLock(),
    "SKIN": threading.RLock(),
    "MRI": threading.RLock(),
}
_TORCH_INIT_LOCK = threading.Lock()
_TORCH_INITIALIZED = False

_WARMUP_LOCK = threading.Lock()
_WARMUP_STATE: Dict[str, Any] = {
    "started": False,
    "ready": False,
    "torch_ready": False,
    "matplotlib_ready": False,
    "loaded_modalities": [],
    "current_step": "idle",
    "errors": {},
    "duration_s": None,
}


def _ensure_torch_and_mpl_warm():
    """Initializes PyTorch, cuDNN benchmark kernels, CUDA context, and Agg Matplotlib once."""
    global _TORCH_INITIALIZED
    with _TORCH_INIT_LOCK:
        if _TORCH_INITIALIZED:
            return
        try:
            import torch
            torch.backends.cudnn.benchmark = True
            if torch.cuda.is_available():
                torch.cuda.init()
                # Lightweight tensor op initializes CUDA context & cuBLAS handle early
                _ = torch.zeros((1, 4, 8, 8), device="cuda")
            _WARMUP_STATE["torch_ready"] = True
        except Exception as e:
            _WARMUP_STATE["errors"]["torch"] = str(e)

        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot  # noqa: F401
            cli_app.cap_figure_dpi(100)
            _WARMUP_STATE["matplotlib_ready"] = True
        except Exception as e:
            _WARMUP_STATE["errors"]["matplotlib"] = str(e)

        _TORCH_INITIALIZED = True


def _freeze_model_for_inference(ctx: Dict[str, Any]):
    """Freeze CNN weights and enable NHWC Tensor-Core layout for 2D models on CUDA (~1.4-5x speedup)."""
    model = ctx.get("model")
    device = ctx.get("device")
    if model is not None:
        try:
            import torch
            for p in model.parameters():
                p.requires_grad_(False)
            if device is not None and getattr(device, "type", "") == "cuda":
                # 2D ConvNets (SKIN, XRAY) accelerate smoothly in channels_last; skip 3D ResNet-18 (MRI uses 5D tensors)
                has_3d = any(m.__class__.__name__.startswith("Conv3d") for m in model.modules())
                if not has_3d:
                    model.to(memory_format=torch.channels_last)
        except Exception:
            pass


def _dummy_kernel_warmup(modality_key: str, ctx: Dict[str, Any]):
    """Runs a forward + XAI backward warmup pass so cuDNN workspace/kernels compile at startup."""
    try:
        import torch
        model = ctx.get("model")
        device = ctx.get("device")
        mod = ctx.get("mod")
        if model is None or device is None or device.type != "cuda":
            return
        if modality_key == "XRAY":
            sz = int(ctx.get("img_size") or 320)
            dummy = torch.zeros((1, 3, sz, sz), device=device).to(memory_format=torch.channels_last)
        elif modality_key == "SKIN":
            dummy = torch.zeros((1, 3, 300, 300), device=device).to(memory_format=torch.channels_last)
        elif modality_key == "MRI":
            dummy = torch.zeros((1, 4, 128, 128, 128), device=device)
        else:
            return
        with torch.inference_mode():
            with torch.autocast(device_type="cuda", enabled=True):
                _ = model(dummy)
        # Warm XAI backward pass once at startup so first real scan has zero cuDNN autotune delay
        if mod is not None and hasattr(mod, "GradCAM"):
            xai = mod.GradCAM(model)
            if modality_key == "XRAY":
                xai.generate_all(dummy, 0, int(ctx.get("img_size") or 320))
            else:
                xai.generate_all(dummy, 0)
            xai.remove_hooks()
        elif modality_key == "MRI" and mod is not None and hasattr(mod, "MultiScaleXAI3D"):
            deep_layer = getattr(model, "layer4", None)
            mid_layer = getattr(model, "layer3", None)
            if deep_layer is not None:
                xai3d = mod.MultiScaleXAI3D(model, deep_layer=deep_layer, mid_layer=mid_layer)
                xai3d.generate(dummy, 1, (128, 128, 128))
                xai3d.remove_hooks()
    except Exception:
        pass


def get_or_load_model_context(modality_key: str, cfg: Dict[str, Any], prep_fn):
    """Retrieves cached GPU model context thread-safely or loads and warms it once."""
    mod_up = modality_key.upper()
    with _CACHE_LOCK:
        if mod_up in _GPU_MODEL_CACHE:
            return _GPU_MODEL_CACHE[mod_up]

    _ensure_torch_and_mpl_warm()

    lock = _LOAD_LOCKS.setdefault(mod_up, threading.RLock())
    with lock:
        with _CACHE_LOCK:
            if mod_up in _GPU_MODEL_CACHE:
                return _GPU_MODEL_CACHE[mod_up]
        ctx = prep_fn(cfg)
        _freeze_model_for_inference(ctx)
        _dummy_kernel_warmup(mod_up, ctx)
        with _CACHE_LOCK:
            _GPU_MODEL_CACHE[mod_up] = ctx
            if mod_up not in _WARMUP_STATE["loaded_modalities"]:
                _WARMUP_STATE["loaded_modalities"].append(mod_up)
        return ctx


def clear_gpu_model_cache():
    """Flushes cached models and frees GPU VRAM (used on CUDA/OOM recovery)."""
    with _CACHE_LOCK:
        _GPU_MODEL_CACHE.clear()
        _WARMUP_STATE["loaded_modalities"] = []
    cli_app.free_gpu()


def get_warmup_status() -> Dict[str, Any]:
    return {
        "started": _WARMUP_STATE["started"],
        "ready": _WARMUP_STATE["ready"],
        "torch_ready": _WARMUP_STATE["torch_ready"],
        "matplotlib_ready": _WARMUP_STATE["matplotlib_ready"],
        "loaded_modalities": list(_WARMUP_STATE["loaded_modalities"]),
        "current_step": _WARMUP_STATE["current_step"],
        "duration_s": _WARMUP_STATE["duration_s"],
    }


def start_background_warmup():
    """Pre-imports PyTorch/timm/Matplotlib and pre-loads XRAY, SKIN, MRI in a background daemon."""
    if os.environ.get("CLINICAL_LENS_SKIP_WARMUP") == "1":
        return

    with _WARMUP_LOCK:
        if _WARMUP_STATE["started"]:
            return
        _WARMUP_STATE["started"] = True
        _WARMUP_STATE["current_step"] = "initializing_runtime"

    def _run_warmup():
        t0 = time.perf_counter()
        try:
            # Brief grace period so initial HTTP health/branding/login requests never hit boot GIL lock
            time.sleep(2.5)
            _ensure_torch_and_mpl_warm()
            time.sleep(0.25)
            mod_configs = {v["key"]: v for v in cli_app.MODALITIES.values()}
            for key in ("XRAY", "SKIN", "MRI"):
                if key not in mod_configs or key not in cli_app.PIPELINES:
                    continue
                _WARMUP_STATE["current_step"] = f"loading_{key.lower()}"
                try:
                    prep_fn, _ = cli_app.PIPELINES[key]
                    get_or_load_model_context(key, mod_configs[key], prep_fn)
                except Exception as exc:
                    _WARMUP_STATE["errors"][key] = str(exc)
                time.sleep(0.25)
            # Pre-warm RapidOCR quietly so first PDF/photo OCR doesn't lag
            _WARMUP_STATE["current_step"] = "warming_ocr"
            try:
                ct._get_ocr()
            except Exception:
                pass
            _WARMUP_STATE["current_step"] = "ready"
            _WARMUP_STATE["ready"] = True
        finally:
            _WARMUP_STATE["duration_s"] = round(time.perf_counter() - t0, 2)

    threading.Thread(target=_run_warmup, name="model-prewarm", daemon=True).start()


def execute_model_inference(
    modality: str,
    file_path: str,
    case_id: str
) -> Tuple[Dict[str, Any], List[str], str]:
    """
    Executes the trained CNN model (SKIN, XRAY, or MRI) directly on GPU using cached VRAM models.
    Returns (result_dict, saved_figure_paths, descriptive_text).
    """
    modality_key = modality.upper()
    mod_configs = {v["key"]: v for v in cli_app.MODALITIES.values()}
    if modality_key not in mod_configs:
        raise ValueError(f"Unknown modality: {modality}. Available: {list(mod_configs.keys())}")

    cfg = mod_configs[modality_key]
    prep_fn, infer_fn = cli_app.PIPELINES[modality_key]

    out_dir = cli_app.OUTPUT_DIR / modality_key / case_id
    out_dir.mkdir(parents=True, exist_ok=True)

    # Serialize per-modality execution with lock so concurrent calls don't collide on hooks
    lock = _LOAD_LOCKS.setdefault(modality_key, threading.RLock())
    with lock:
        try:
            ctx = get_or_load_model_context(modality_key, cfg, prep_fn)
            # Generate fast individual OpenCV XAI overlays synchronously (<60ms); skip multi-second Matplotlib charts here
            try:
                result, fig_job = infer_fn(ctx, Path(file_path), include_composite=False)
            except TypeError:
                result, fig_job = infer_fn(ctx, Path(file_path))
        except Exception as e:
            err_lower = str(e).lower()
            if "out of memory" in err_lower or "cuda" in err_lower:
                clear_gpu_model_cache()
                try:
                    ctx = get_or_load_model_context(modality_key, cfg, prep_fn)
                    try:
                        result, fig_job = infer_fn(ctx, Path(file_path), include_composite=False)
                    except TypeError:
                        result, fig_job = infer_fn(ctx, Path(file_path))
                except Exception as retry_err:
                    raise RuntimeError(f"Inference error in {modality_key}: {retry_err}") from retry_err
            else:
                raise RuntimeError(f"Inference error in {modality_key}: {str(e)}") from e

        # Generate clinical figures & map individual XAI layers cleanly
        fig_paths: List[str] = []
        xai_layers: Dict[str, Any] = {}
        finding_overlays: List[Dict[str, Any]] = []
        raw_findings_meta = result.pop("_finding_overlays", None) or []

        try:
            fig_result = fig_job(out_dir)
            path_to_url: Dict[str, str] = {}
            if fig_result:
                for p in fig_result:
                    url = f"/outputs/{modality_key}/{case_id}/{Path(p).name}"
                    path_to_url[str(Path(p).resolve())] = url
                    fig_paths.append(url)
                    low_name = Path(p).name.lower()
                    if low_name.endswith("_xai_original.png"):
                        xai_layers["original"] = url
                    elif low_name.endswith("_xai_gradcam_pp.png"):
                        xai_layers["gradcam_pp"] = url
                    elif low_name.endswith("_xai_layercam.png"):
                        xai_layers["layercam"] = url
                    elif low_name.endswith("_xai_hirescam.png"):
                        xai_layers["hirescam"] = url
                    elif low_name.endswith("_xai_contours.png"):
                        xai_layers["contours"] = url
                    elif low_name.endswith("_coronal_original.png"):
                        xai_layers["coronal_original"] = url
                    elif low_name.endswith("_coronal_gradcam_pp.png"):
                        xai_layers["coronal_gradcam_pp"] = url
                    elif low_name.endswith("_sagittal_original.png"):
                        xai_layers["sagittal_original"] = url
                    elif low_name.endswith("_sagittal_gradcam_pp.png"):
                        xai_layers["sagittal_gradcam_pp"] = url
                    elif "_xray_finding_" in low_name:
                        # Format: <pid>_xray_finding_<n>_<slug>_<pct>pct.png
                        stem = Path(p).stem
                        part = stem.split("_xray_finding_", 1)[-1]
                        segs = part.split("_")
                        pct_val = 0.0
                        if segs and segs[-1].endswith("pct") and segs[-1][:-3].isdigit():
                            pct_val = float(segs[-1][:-3]) / 100.0
                            segs = segs[:-1]
                        if segs and segs[0].isdigit():
                            segs = segs[1:]
                        lbl = " ".join(s.capitalize() for s in segs) or "Chest Finding"
                        finding_overlays.append({"label": lbl, "probability": pct_val, "url": url})
                    elif "dashboard" in low_name or "clinical_report" in low_name or "triplanar" in low_name:
                        if "dashboard" not in xai_layers:
                            xai_layers["dashboard"] = url

            for fmeta in raw_findings_meta:
                fp = str(Path(fmeta["path"]).resolve())
                if fp in path_to_url:
                    finding_overlays.append({
                        "label": fmeta.get("label", "Finding"),
                        "probability": fmeta.get("probability", 0.0),
                        "url": path_to_url[fp],
                    })
        except Exception as e:
            print(f"[Pipeline] Warning: Figure drawing failed for {modality_key}: {e}")

        if finding_overlays:
            xai_layers["findings"] = finding_overlays
        if xai_layers:
            result["xai_layers"] = xai_layers

        desc_fn = cli_app.DESCRIBERS[modality_key]
        text_desc = desc_fn(result)
        cli_app.save_json(result, out_dir / f"{modality_key}_result.json")

        return result, fig_paths, text_desc


def compute_triage(
    vitals: Dict[str, Any],
    runs: List[Dict[str, Any]],
    labs: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Executes rule-based deterministic triage logic from app.py.
    Returns {'level': 'URGENT'|'PRIORITY'|'ROUTINE', 'alerts': [{'level', 'text'}]}.
    """
    return cli_app.run_triage(vitals, runs, labs)


def compute_clinical_intelligence(
    vitals: Dict[str, Any],
    medicines: List[Dict[str, Any]],
    allergies: Optional[str],
    labs: List[Dict[str, Any]],
    runs: List[Dict[str, Any]],
    docs_meta: Optional[List[Dict[str, Any]]] = None,
    patient: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return build_clinical_intelligence_bundle(
        vitals, medicines, allergies, labs, runs, docs_meta, patient=patient
    )


def compose_structured_dossier(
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
    return build_structured_clinical_dossier(
        patient=patient,
        vitals=vitals,
        clinical=clinical,
        docs_text=docs_text,
        runs=runs,
        labs=labs,
        triage=triage,
        clinical_intelligence=clinical_intelligence,
        detailed_analysis=detailed_analysis,
        quick_summary=quick_summary,
        documents=documents,
        medicines=medicines,
        doctor_name=doctor_name,
    )


def generate_medgemma_summary(
    patient: Dict[str, Any],
    vitals: Dict[str, Any],
    clinical: Dict[str, Any],
    docs_text: str,
    runs: List[Dict[str, Any]],
    triage: Dict[str, Any],
    clinical_intelligence: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Calls local MedGemma model through Ollama using prompts from app.py.
    Returns (detailed_analysis, quick_summary, error_message).
    """
    ok, msg = cli_app.check_llm()
    if not ok:
        return None, None, f"Ollama / {cli_app.LLM_MODEL} not reachable: {msg}"

    user_prompt = cli_app.build_user_prompt(patient, vitals, clinical, docs_text, runs, triage)
    if clinical_intelligence:
        extra_lines = ["", "DETERMINISTIC CLINICAL SAFETY, CALCULATORS & TELEMETRY"]
        news2 = clinical_intelligence.get("news2") or {}
        if news2.get("parameters_evaluated", 0) > 0:
            extra_lines.append(
                f"- NEWS2 Acuity Score: {news2.get('score')} ({news2.get('risk_level')} risk) — {news2.get('clinical_response')}"
            )
        calcs = clinical_intelligence.get("calculators") or {}
        calc_bits = []
        if calcs.get("bmi"): calc_bits.append(f"BMI={calcs['bmi']} ({calcs.get('bmi_category')})")
        if calcs.get("map_mmhg"): calc_bits.append(f"MAP={calcs['map_mmhg']} mmHg ({calcs.get('map_status')})")
        if calcs.get("shock_index"): calc_bits.append(f"Shock Index={calcs['shock_index']} ({calcs.get('shock_status')})")
        if calcs.get("renal_stage"): calc_bits.append(f"Renal={calcs['renal_stage']}")
        if calc_bits:
            extra_lines.append("- Physiological Calculators: " + "; ".join(calc_bits))
        xai_rel = clinical_intelligence.get("xai_reliability") or {}
        if xai_rel.get("worst_uncertainty_tier"):
            extra_lines.append(
                f"- XAI Consensus: CAM Agreement={xai_rel.get('mean_cam_agreement')}, Worst Uncertainty={xai_rel.get('worst_uncertainty_tier')}"
            )
        ocr_fid = clinical_intelligence.get("ocr_fidelity") or {}
        if ocr_fid.get("quality_grade"):
            extra_lines.append(
                f"- OCR Pipeline Quality: {ocr_fid.get('quality_grade')} (mean confidence={ocr_fid.get('mean_confidence')})"
            )
        for da in clinical_intelligence.get("drug_safety_alerts") or []:
            extra_lines.append(f"- [{da.get('severity')}] {da.get('category')}: {da.get('message')}")
        if len(extra_lines) > 2:
            user_prompt = user_prompt + "\n" + "\n".join(extra_lines)

    detail, quick, err = cli_app.generate_analysis(user_prompt, triage)
    return detail, quick, err


def regenerate_medgemma_with_suggestions(
    patient: Dict[str, Any],
    vitals: Dict[str, Any],
    clinical: Dict[str, Any],
    docs_text: str,
    runs: List[Dict[str, Any]],
    triage: Dict[str, Any],
    clinical_intelligence: Optional[Dict[str, Any]],
    previous_detail: Optional[str],
    doctor_suggestions: str,
    focus_area: str = "all",
    doctor_name: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Re-prompts MedGemma via Ollama with the encounter context, prior AI draft, and
    the attending physician's explicit change directives.
    """
    ok, msg = cli_app.check_llm()
    if not ok:
        return None, None, f"Ollama / {cli_app.LLM_MODEL} not reachable: {msg}"

    base_prompt = cli_app.build_user_prompt(patient, vitals, clinical, docs_text, runs, triage)
    if clinical_intelligence:
        news2 = clinical_intelligence.get("news2") or {}
        if news2.get("parameters_evaluated", 0) > 0:
            base_prompt += f"\n\nNEWS2 Acuity: {news2.get('score')} ({news2.get('risk_level')})"
        for da in clinical_intelligence.get("drug_safety_alerts") or []:
            base_prompt += f"\n- [{da.get('severity')}] {da.get('category')}: {da.get('message')}"

    prev_snippet = (previous_detail or "").strip()[:2600]
    revision_block = (
        "\n\nPREVIOUS AI DRAFT SUMMARY (FOR REVISION):\n"
        f"{prev_snippet or '(No prior narrative draft)'}\n\n"
        f"ATTENDING PHYSICIAN REVISION DIRECTIVE (Dr. {doctor_name or 'Consultant'} | Focus: {focus_area}):\n"
        f"{doctor_suggestions}\n\n"
        "MANDATORY INSTRUCTION: Regenerate the complete 7-section physician consultation report, updating diagnostic emphasis, "
        "=== PRESCRIPTION_JSON === (including active_ingredients, drug_class, dosing, counseling), and === DIFFERENTIAL_JSON === "
        "so every change requested by the attending physician is faithfully integrated."
    )
    return cli_app.generate_analysis(base_prompt + revision_block, triage)
