"""
backend/xai_engine.py - Next-Generation 2D/3D Explainable AI & Uncertainty Engine
================================================================================
Provides multi-algorithm gradient-based attribution (Grad-CAM++, HiResCAM,
Multi-Scale LayerCAM, and Guided Edge-Refined Hybrid Consensus), OpenCV
quantitative contour/bounding-box localization, and epistemic/aleatoric
uncertainty quantification across 2D (Skin, Chest X-ray) and 3D (Brain MRI) models.

Runs 100% locally in pure PyTorch + NumPy + OpenCV with full float32 numerical
stability on backward passes (safe for 4 GB VRAM GPUs and CPU fallback).
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


def _normalize_map(arr: np.ndarray) -> np.ndarray:
    arr = np.nan_to_num(arr.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    mn, mx = float(arr.min()), float(arr.max())
    if mx - mn > 1e-8:
        return (arr - mn) / (mx - mn)
    return np.zeros_like(arr, dtype=np.float32)


def _normalize_tensor_map(t: torch.Tensor) -> torch.Tensor:
    mn = t.min()
    mx = t.max()
    diff = mx - mn
    if float(diff.item()) > 1e-8:
        return (t - mn) / diff
    return torch.zeros_like(t)


def _compute_gradcam_pp_nd(acts: torch.Tensor, grads: torch.Tensor, spatial_dims: Tuple[int, ...]) -> torch.Tensor:
    """Exact Grad-CAM++ formulation for arbitrary spatial dimensionality (2D or 3D)."""
    g2 = grads.pow(2)
    g3 = grads.pow(3)
    sum_ag3 = (acts * g3).sum(dim=spatial_dims, keepdim=True)
    denom = 2.0 * g2 + sum_ag3 + 1e-7
    alpha = torch.where(grads != 0, g2 / denom, torch.zeros_like(grads))
    weights = (alpha * F.relu(grads)).sum(dim=spatial_dims, keepdim=True)
    cam = (weights * acts).sum(dim=1, keepdim=True)
    return F.relu(cam)


def _compute_hirescam_nd(acts: torch.Tensor, grads: torch.Tensor) -> torch.Tensor:
    """Exact HiResCAM element-wise gradient-activation map (avoids global pooling blur)."""
    cam = (grads * acts).sum(dim=1, keepdim=True)
    return F.relu(cam)


def _compute_layercam_nd(acts: torch.Tensor, grads: torch.Tensor) -> torch.Tensor:
    """Exact LayerCAM pixel/voxel-wise positive gradient weighting."""
    pos_grads = F.relu(grads)
    cam = (pos_grads * acts).sum(dim=1, keepdim=True)
    return F.relu(cam)


def _edge_refine_2d(consensus: np.ndarray, input_grad_2d: Optional[np.ndarray]) -> np.ndarray:
    """Refines smooth CAM maps with normalized input-gradient edges & bilateral smoothing."""
    smooth = cv2.GaussianBlur(consensus.astype(np.float32), (0, 0), sigmaX=2.2)
    if input_grad_2d is not None and input_grad_2d.shape == smooth.shape:
        edge_map = cv2.GaussianBlur(input_grad_2d.astype(np.float32), (0, 0), sigmaX=1.2)
        edge_map = _normalize_map(edge_map)
        # Preserve localization mass while sharpening lesion/pathology borders
        refined = smooth * (0.78 + 0.32 * edge_map)
        return _normalize_map(refined)
    return _normalize_map(smooth)


class MultiScaleXAI2D:
    """
    Single-pass Multi-Layer XAI Attribution Engine for 2D CNNs
    (EfficientNet-B3, DenseNet-121, etc.).
    Simultaneously computes Grad-CAM++, HiResCAM, Multi-Scale LayerCAM, and
    Edge-Refined Hybrid Consensus maps.
    """

    def __init__(self, model: nn.Module, deep_layer: nn.Module, mid_layer: Optional[nn.Module] = None):
        self.model = model
        self.deep_layer = deep_layer
        self.mid_layer = mid_layer
        self._acts: Dict[str, torch.Tensor] = {}
        self._grads: Dict[str, torch.Tensor] = {}
        self._hooks: List[Any] = []

        self._register_layer("deep", deep_layer)
        if mid_layer is not None and mid_layer is not deep_layer:
            self._register_layer("mid", mid_layer)

    def _register_layer(self, key: str, layer: nn.Module):
        def fwd_hook(_mod, _inp, out):
            self._acts[key] = out.detach().float()

        def bwd_hook(_mod, _gin, gout):
            if gout and gout[0] is not None:
                self._grads[key] = gout[0].detach().float()

        self._hooks.append(layer.register_forward_hook(fwd_hook))
        self._hooks.append(layer.register_full_backward_hook(bwd_hook))

    def _build_cam_dict(
        self,
        deep_a: torch.Tensor,
        deep_g: torch.Tensor,
        mid_a: Optional[torch.Tensor],
        mid_g: Optional[torch.Tensor],
        x_grad: Optional[torch.Tensor],
        out_size: Tuple[int, int],
    ) -> Dict[str, np.ndarray]:
        """Fuse multi-scale 2D CAM activations and optional input-gradient edge map."""
        spatial_dims = (2, 3)
        gpp_deep = _compute_gradcam_pp_nd(deep_a, deep_g, spatial_dims)
        hires_deep = _compute_hirescam_nd(deep_a, deep_g)
        lcam_deep = _compute_layercam_nd(deep_a, deep_g)

        gpp_up = _normalize_tensor_map(
            F.interpolate(gpp_deep, size=out_size, mode="bilinear", align_corners=False)[0, 0]
        )
        hires_up = _normalize_tensor_map(
            F.interpolate(hires_deep, size=out_size, mode="bilinear", align_corners=False)[0, 0]
        )
        lcam_deep_up = _normalize_tensor_map(
            F.interpolate(lcam_deep, size=out_size, mode="bilinear", align_corners=False)[0, 0]
        )

        # Fuse intermediate LayerCAM stage if available for crisp multi-scale detail
        if mid_a is not None and mid_g is not None:
            lcam_mid = _compute_layercam_nd(mid_a, mid_g)
            lcam_mid_up = _normalize_tensor_map(
                F.interpolate(lcam_mid, size=out_size, mode="bilinear", align_corners=False)[0, 0]
            )
            layercam_t = _normalize_tensor_map(0.58 * lcam_deep_up + 0.42 * lcam_mid_up)
        else:
            layercam_t = lcam_deep_up

        gpp_np = gpp_up.cpu().numpy()
        hires_np = hires_up.cpu().numpy()
        layer_np = layercam_t.cpu().numpy()

        # Input-gradient magnitude for edge-aware guided boundary sharpening
        input_grad_2d = None
        if x_grad is not None:
            g_in = x_grad.detach().abs().max(dim=1)[0][0].cpu().numpy()
            if g_in.shape != out_size:
                g_in = cv2.resize(g_in, (out_size[1], out_size[0]), interpolation=cv2.INTER_LINEAR)
            input_grad_2d = _normalize_map(g_in)

        raw_fusion = _normalize_map(0.45 * gpp_np + 0.30 * hires_np + 0.25 * layer_np)
        fusion_np = _edge_refine_2d(raw_fusion, input_grad_2d)

        return {
            "gradcam_pp": _normalize_map(gpp_np),
            "hirescam": _normalize_map(hires_np),
            "layercam": _normalize_map(layer_np),
            "fusion": fusion_np,
        }

    def generate(
        self,
        input_tensor: torch.Tensor,
        target_class: Optional[int],
        out_size: Tuple[int, int],
    ) -> Tuple[Dict[str, np.ndarray], int]:
        """
        Runs float32 forward + backward pass and returns:
            (maps_dict, target_class)
        where maps_dict has keys:
            'gradcam_pp', 'hirescam', 'layercam', 'fusion'
        """
        self._acts.clear()
        self._grads.clear()
        self.model.zero_grad(set_to_none=True)

        x = input_tensor.detach().float().clone().requires_grad_(True)
        with torch.enable_grad():
            # Disable autocast during gradient attribution to preserve numerical stability on G^3
            with torch.autocast(device_type=x.device.type, enabled=False):
                logits = self.model(x)
                if target_class is None:
                    target_class = int(logits.argmax(dim=1).item())
                score = logits[0, target_class]
                score.backward()

        deep_a = self._acts.get("deep")
        deep_g = self._grads.get("deep")
        if deep_a is None or deep_g is None:
            empty = np.zeros(out_size, dtype=np.float32)
            return {
                "gradcam_pp": empty,
                "hirescam": empty,
                "layercam": empty,
                "fusion": empty,
            }, int(target_class)

        maps = self._build_cam_dict(
            deep_a=deep_a,
            deep_g=deep_g,
            mid_a=self._acts.get("mid"),
            mid_g=self._grads.get("mid"),
            x_grad=x.grad,
            out_size=out_size,
        )
        return maps, int(target_class)

    def generate_multi(
        self,
        input_tensor: torch.Tensor,
        target_classes: List[int],
        out_size: Tuple[int, int],
    ) -> List[Dict[str, np.ndarray]]:
        """
        Single forward-pass multi-target XAI attribution: shares one CNN forward activation graph
        across multiple positive pathologies (`retain_graph` until last target).
        """
        if not target_classes:
            return []
        if len(target_classes) == 1:
            maps, _ = self.generate(input_tensor, int(target_classes[0]), out_size)
            return [maps]

        self._acts.clear()
        self._grads.clear()
        self.model.zero_grad(set_to_none=True)

        x = input_tensor.detach().float().clone().requires_grad_(True)
        with torch.enable_grad():
            with torch.autocast(device_type=x.device.type, enabled=False):
                logits = self.model(x)

        deep_a = self._acts.get("deep")
        mid_a = self._acts.get("mid")
        if deep_a is None:
            empty = np.zeros(out_size, dtype=np.float32)
            return [
                {"gradcam_pp": empty, "hirescam": empty, "layercam": empty, "fusion": empty}
                for _ in target_classes
            ]

        outputs: List[Dict[str, np.ndarray]] = []
        n_targets = len(target_classes)
        for idx_pos, cls_idx in enumerate(target_classes):
            self._grads.clear()
            self.model.zero_grad(set_to_none=True)
            if x.grad is not None:
                x.grad.zero_()
            with torch.enable_grad():
                logits[0, int(cls_idx)].backward(retain_graph=(idx_pos < n_targets - 1))

            deep_g = self._grads.get("deep")
            if deep_g is None:
                empty = np.zeros(out_size, dtype=np.float32)
                outputs.append({"gradcam_pp": empty, "hirescam": empty, "layercam": empty, "fusion": empty})
                continue

            outputs.append(
                self._build_cam_dict(
                    deep_a=deep_a,
                    deep_g=deep_g,
                    mid_a=mid_a,
                    mid_g=self._grads.get("mid"),
                    x_grad=x.grad,
                    out_size=out_size,
                )
            )

        return outputs

    def remove_hooks(self):
        for h in self._hooks:
            h.remove()
        self._hooks.clear()


class MultiScaleXAI3D:
    """
    3D Volumetric Multi-Algorithm XAI Engine for 3D CNNs (e.g. 3D ResNet-18 on BraTS MRI).
    Computes 3D Grad-CAM++, 3D HiResCAM, 3D Multi-Scale LayerCAM, and volumetric fusion.
    Uses surgical subgraph gradient activation at earliest target block so frozen stem/early
    3D stages execute without storing multi-million-voxel backward graphs.
    """

    def __init__(self, model: nn.Module, deep_layer: nn.Module, mid_layer: Optional[nn.Module] = None):
        self.model = model
        self._acts: Dict[str, torch.Tensor] = {}
        self._grads: Dict[str, torch.Tensor] = {}
        self._hooks: List[Any] = []
        self._grad_enabled = False

        self._register_layer("deep", deep_layer)
        if mid_layer is not None and mid_layer is not deep_layer:
            self._register_layer("mid", mid_layer)

        entry_layer = mid_layer if (mid_layer is not None and mid_layer is not deep_layer) else deep_layer

        def _entry_pre_hook(_mod, inp):
            if self._grad_enabled and inp and isinstance(inp[0], torch.Tensor) and not inp[0].requires_grad:
                return (inp[0].detach().requires_grad_(True),) + inp[1:]
            return inp

        self._hooks.append(entry_layer.register_forward_pre_hook(_entry_pre_hook))

    def _register_layer(self, key: str, layer: nn.Module):
        def fwd_hook(_mod, _inp, out):
            self._acts[key] = out.detach().float()

        def bwd_hook(_mod, _gin, gout):
            if gout and gout[0] is not None:
                self._grads[key] = gout[0].detach().float()

        self._hooks.append(layer.register_forward_hook(fwd_hook))
        self._hooks.append(layer.register_full_backward_hook(bwd_hook))

    def generate(
        self,
        input_tensor: torch.Tensor,
        target_class: Optional[int],
        out_shape: Tuple[int, int, int],
    ) -> Tuple[Dict[str, np.ndarray], int]:
        self._acts.clear()
        self._grads.clear()
        self.model.zero_grad(set_to_none=True)

        # Keep full-volume input detached so early 3D stem/layer1/layer2 run forward-only
        x = input_tensor.detach()
        self._grad_enabled = True
        try:
            with torch.enable_grad():
                with torch.autocast(device_type=x.device.type, enabled=False):
                    logits = self.model(x.float())
                    if target_class is None:
                        target_class = int(logits.argmax(dim=1).item())
                    score = logits[0, target_class]
                    score.backward()
        finally:
            self._grad_enabled = False

        deep_a = self._acts.get("deep")
        deep_g = self._grads.get("deep")
        if deep_a is None or deep_g is None:
            empty = np.zeros(out_shape, dtype=np.float32)
            return {
                "gradcam_pp": empty,
                "hirescam": empty,
                "layercam": empty,
                "fusion": empty,
            }, int(target_class)

        spatial_dims = (2, 3, 4)
        gpp = _compute_gradcam_pp_nd(deep_a, deep_g, spatial_dims)
        hires = _compute_hirescam_nd(deep_a, deep_g)
        lcam_deep = _compute_layercam_nd(deep_a, deep_g)

        gpp_up = _normalize_tensor_map(
            F.interpolate(gpp, size=out_shape, mode="trilinear", align_corners=False)[0, 0]
        )
        hires_up = _normalize_tensor_map(
            F.interpolate(hires, size=out_shape, mode="trilinear", align_corners=False)[0, 0]
        )
        lcam_deep_up = _normalize_tensor_map(
            F.interpolate(lcam_deep, size=out_shape, mode="trilinear", align_corners=False)[0, 0]
        )

        mid_a = self._acts.get("mid")
        mid_g = self._grads.get("mid")
        if mid_a is not None and mid_g is not None:
            lcam_mid = _compute_layercam_nd(mid_a, mid_g)
            lcam_mid_up = _normalize_tensor_map(
                F.interpolate(lcam_mid, size=out_shape, mode="trilinear", align_corners=False)[0, 0]
            )
            layer_t = _normalize_tensor_map(0.60 * lcam_deep_up + 0.40 * lcam_mid_up)
        else:
            layer_t = lcam_deep_up

        gpp_np = gpp_up.cpu().numpy()
        hires_np = hires_up.cpu().numpy()
        layer_np = layer_t.cpu().numpy()
        fusion_np = _normalize_map(0.45 * gpp_np + 0.30 * hires_np + 0.25 * layer_np)

        return {
            "gradcam_pp": _normalize_map(gpp_np),
            "hirescam": _normalize_map(hires_np),
            "layercam": _normalize_map(layer_np),
            "fusion": fusion_np,
        }, int(target_class)

    def remove_hooks(self):
        for h in self._hooks:
            h.remove()
        self._hooks.clear()


def _spatial_agreement(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity in [0, 1] between two spatial attribution maps."""
    va = a.ravel().astype(np.float64)
    vb = b.ravel().astype(np.float64)
    na = np.linalg.norm(va)
    nb = np.linalg.norm(vb)
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.clip(np.dot(va, vb) / (na * nb), 0.0, 1.0))


def analyze_saliency_map_2d(maps: Dict[str, np.ndarray], focus_threshold: float = 0.50) -> Dict[str, Any]:
    """Extracts quantitative localization metrics, quadrant, and contour bboxes from 2D CAM maps."""
    fusion = maps.get("fusion")
    if fusion is None or fusion.size == 0:
        return {
            "focus_coverage_pct": 0.0,
            "localization_pattern": "Indeterminate",
            "peak_coords": {"x": 0.5, "y": 0.5},
            "quadrant": "Central",
            "cam_agreement_score": 0.0,
            "bboxes": [],
        }

    h, w = fusion.shape[:2]
    salient_mask = (fusion >= focus_threshold).astype(np.uint8)
    coverage = float(salient_mask.mean() * 100.0)

    if coverage < 12.0:
        pattern = "Focal"
    elif coverage < 30.0:
        pattern = "Regional"
    else:
        pattern = "Diffuse"

    peak_idx = np.unravel_index(int(np.argmax(fusion)), fusion.shape)
    py_norm = float(peak_idx[0]) / max(h - 1, 1)
    px_norm = float(peak_idx[1]) / max(w - 1, 1)

    v_pos = "Upper" if py_norm < 0.36 else "Lower" if py_norm > 0.64 else "Mid"
    h_pos = "Left" if px_norm < 0.36 else "Right" if px_norm > 0.64 else "Central"
    quadrant = "Central" if (v_pos == "Mid" and h_pos == "Central") else f"{v_pos}-{h_pos}"

    contours, _ = cv2.findContours(salient_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    bboxes: List[Dict[str, float]] = []
    min_area = max(16.0, 0.004 * h * w)
    for cnt in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(cnt)
        if area < min_area:
            continue
        x0, y0, bw, bh = cv2.boundingRect(cnt)
        peak_val = float(fusion[y0 : y0 + bh, x0 : x0 + bw].max())
        bboxes.append({
            "x1": round(x0 / w, 4),
            "y1": round(y0 / h, 4),
            "x2": round((x0 + bw) / w, 4),
            "y2": round((y0 + bh) / h, 4),
            "area_pct": round((area / (h * w)) * 100.0, 2),
            "peak_salience": round(peak_val, 3),
        })
        if len(bboxes) >= 3:
            break

    gpp = maps.get("gradcam_pp", fusion)
    lcam = maps.get("layercam", fusion)
    hcam = maps.get("hirescam", fusion)
    agreement = round(0.5 * _spatial_agreement(gpp, lcam) + 0.5 * _spatial_agreement(gpp, hcam), 4)

    return {
        "focus_coverage_pct": round(coverage, 2),
        "localization_pattern": pattern,
        "peak_coords": {"x": round(px_norm, 3), "y": round(py_norm, 3)},
        "quadrant": quadrant,
        "cam_agreement_score": agreement,
        "bboxes": bboxes,
        "methods": ["Grad-CAM++", "HiResCAM", "Multi-Layer LayerCAM", "Guided Edge Fusion"],
    }


def analyze_saliency_volume_3d(maps: Dict[str, np.ndarray], focus_threshold: float = 0.50) -> Dict[str, Any]:
    """Extracts quantitative 3D localization telemetry from volumetric MRI CAM maps."""
    fusion = maps.get("fusion")
    if fusion is None or fusion.size == 0:
        return {
            "focus_volume_pct": 0.0,
            "peak_voxel": {"D": 0, "H": 0, "W": 0},
            "laterality": "Indeterminate",
            "cam_agreement_score": 0.0,
            "methods": ["3D Grad-CAM++", "3D HiResCAM", "3D LayerCAM"],
        }

    D, H, W = fusion.shape
    salient = fusion >= focus_threshold
    vol_pct = float(salient.mean() * 100.0)
    pd, ph, pw = np.unravel_index(int(np.argmax(fusion)), fusion.shape)

    rel_w = float(pw) / max(W - 1, 1)
    rel_d = float(pd) / max(D - 1, 1)
    laterality = "Right hemisphere" if rel_w < 0.40 else "Left hemisphere" if rel_w > 0.60 else "Midline / bilateral"
    axial = "Inferior" if rel_d < 0.33 else "Superior" if rel_d > 0.66 else "Central"

    gpp = maps.get("gradcam_pp", fusion)
    lcam = maps.get("layercam", fusion)
    hcam = maps.get("hirescam", fusion)
    agreement = round(0.5 * _spatial_agreement(gpp, lcam) + 0.5 * _spatial_agreement(gpp, hcam), 4)

    return {
        "focus_volume_pct": round(vol_pct, 2),
        "peak_voxel": {"D": int(pd), "H": int(ph), "W": int(pw)},
        "anatomical_focus": f"{axial} {laterality.lower()}",
        "laterality": laterality,
        "cam_agreement_score": agreement,
        "methods": ["3D Grad-CAM++", "3D HiResCAM", "3D Multi-Layer LayerCAM"],
    }


def compute_uncertainty_metrics(
    probs_stack: np.ndarray,
    task_type: str = "multiclass",
    target_idx: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Computes epistemic & aleatoric uncertainty metrics from K stochastic / TTA passes.
    probs_stack: shape (K, C) with probabilities in [0, 1].
    """
    probs_stack = np.asarray(probs_stack, dtype=np.float64)
    if probs_stack.ndim == 1:
        probs_stack = probs_stack[None, :]

    mean_p = np.mean(probs_stack, axis=0)
    idx = int(np.argmax(mean_p)) if target_idx is None else int(target_idx)
    eps = 1e-8

    if task_type == "multilabel":
        p_t = np.clip(mean_p[idx], eps, 1.0 - eps)
        pred_ent = float(-(p_t * np.log(p_t) + (1.0 - p_t) * np.log(1.0 - p_t)) / np.log(2.0))
        pass_ents = [
            -(np.clip(pk, eps, 1.0 - eps) * np.log(np.clip(pk, eps, 1.0 - eps))
              + (1.0 - np.clip(pk, eps, 1.0 - eps)) * np.log(1.0 - np.clip(pk, eps, 1.0 - eps))) / np.log(2.0)
            for pk in probs_stack[:, idx]
        ]
        aleatoric = float(np.mean(pass_ents))
        epistemic_std = float(np.std(probs_stack[:, idx]))
    else:
        n_cls = max(mean_p.shape[0], 2)
        p_safe = np.clip(mean_p, eps, 1.0)
        p_safe = p_safe / p_safe.sum()
        pred_ent = float(-np.sum(p_safe * np.log(p_safe)) / np.log(n_cls))
        pass_ents = []
        for row in probs_stack:
            r = np.clip(row, eps, 1.0)
            r = r / r.sum()
            pass_ents.append(-np.sum(r * np.log(r)) / np.log(n_cls))
        aleatoric = float(np.mean(pass_ents))
        epistemic_std = float(np.std(probs_stack[:, idx]))

    bald_mi = max(0.0, pred_ent - aleatoric)
    stability = float(np.clip(1.0 - epistemic_std * 3.0, 0.0, 1.0))

    if epistemic_std >= 0.12 or pred_ent >= 0.72:
        tier = "HIGH_UNCERTAINTY_REVIEW"
    elif epistemic_std >= 0.05 or pred_ent >= 0.48:
        tier = "MODERATE_CAUTION"
    else:
        tier = "HIGH_RELIABILITY"

    return {
        "passes": int(probs_stack.shape[0]),
        "epistemic_std": round(epistemic_std, 4),
        "predictive_entropy": round(float(np.clip(pred_ent, 0.0, 1.0)), 4),
        "aleatoric_entropy": round(float(np.clip(aleatoric, 0.0, 1.0)), 4),
        "mutual_information": round(bald_mi, 4),
        "confidence_stability": round(stability, 4),
        "reliability_tier": tier,
    }


def _render_heatmap_blend(base_rgb: np.ndarray, cam_2d: np.ndarray, alpha: float = 0.52) -> np.ndarray:
    """Renders a sleek, clean clinical jet/turbo/inferno style overlay onto RGB uint8 image."""
    h, w = base_rgb.shape[:2]
    cam_resized = cv2.resize(cam_2d.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    cam_resized = _normalize_map(cam_resized)

    # Mask subtle background noise (< 0.15) so healthy anatomy remains crisp
    weight_mask = np.clip((cam_resized - 0.12) / 0.88, 0.0, 1.0) * alpha
    heat_u8 = np.clip(cam_resized * 255.0, 0, 255).astype(np.uint8)
    colored_bgr = cv2.applyColorMap(heat_u8, cv2.COLORMAP_TURBO)
    colored_rgb = cv2.cvtColor(colored_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)

    base_f = base_rgb.astype(np.float32)
    blended = base_f * (1.0 - weight_mask[..., None]) + colored_rgb * weight_mask[..., None]
    return np.clip(blended, 0, 255).astype(np.uint8)


_FAST_PNG_PARAMS = [int(cv2.IMWRITE_PNG_COMPRESSION), 1]


def save_single_xai_overlay_2d(
    image_rgb: np.ndarray,
    cam_2d: np.ndarray,
    out_path: str,
    alpha: float = 0.55,
    save_raw_to: Optional[str] = None,
) -> str:
    """Saves a standalone single-algorithm or single-finding XAI overlay PNG quickly via OpenCV."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if image_rgb.ndim == 2:
        base = cv2.cvtColor(image_rgb, cv2.COLOR_GRAY2RGB)
    else:
        base = image_rgb.copy()
    if base.dtype != np.uint8:
        base = np.clip(base, 0, 255).astype(np.uint8)

    if save_raw_to:
        cv2.imwrite(save_raw_to, cv2.cvtColor(base, cv2.COLOR_RGB2BGR), _FAST_PNG_PARAMS)

    overlay = _render_heatmap_blend(base, cam_2d, alpha=alpha)
    cv2.imwrite(out_path, cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR), _FAST_PNG_PARAMS)
    return out_path


def save_xai_layer_overlays_2d(
    image_rgb: np.ndarray,
    maps: Dict[str, np.ndarray],
    metrics: Dict[str, Any],
    output_dir: str,
    prefix: str,
) -> Dict[str, str]:
    """
    Saves crisp individual XAI visual layers for both PDF embedding and the interactive
    split-curtain / layer-switcher UI in PatientWorkspace.
    Returns dict mapping layer key -> absolute file path.
    """
    os.makedirs(output_dir, exist_ok=True)
    if image_rgb.ndim == 2:
        base = cv2.cvtColor(image_rgb, cv2.COLOR_GRAY2RGB)
    else:
        base = image_rgb.copy()
    if base.dtype != np.uint8:
        base = np.clip(base, 0, 255).astype(np.uint8)

    h, w = base.shape[:2]
    saved: Dict[str, str] = {}

    def _save_rgb(name_key: str, img_rgb: np.ndarray):
        out_path = os.path.join(output_dir, f"{prefix}_xai_{name_key}.png")
        cv2.imwrite(out_path, cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR), _FAST_PNG_PARAMS)
        saved[name_key] = out_path

    # 1. Clean original aligned to model dimensions
    _save_rgb("original", base)

    # 2. Grad-CAM++, HiResCAM, LayerCAM overlays
    for key in ("gradcam_pp", "hirescam", "layercam"):
        if key in maps:
            _save_rgb(key, _render_heatmap_blend(base, maps[key], alpha=0.55))

    # 3. Hybrid XAI Fusion + Precision Localization Contours & Bounding Boxes
    fusion = maps.get("fusion", maps.get("gradcam_pp"))
    if fusion is not None:
        contour_img = _render_heatmap_blend(base, fusion, alpha=0.48)
        cam_resized = cv2.resize(fusion.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
        cam_resized = _normalize_map(cam_resized)

        # Draw crisp 50% (cyan) & 75% (cardinal crimson) iso-salience contours
        mask_50 = (cam_resized >= 0.50).astype(np.uint8)
        mask_75 = (cam_resized >= 0.75).astype(np.uint8)
        cnt50, _ = cv2.findContours(mask_50, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cnt75, _ = cv2.findContours(mask_75, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(contour_img, cnt50, -1, (0, 229, 255), 2, cv2.LINE_AA)
        cv2.drawContours(contour_img, cnt75, -1, (255, 59, 92), 2, cv2.LINE_AA)

        # Draw peak crosshair + top bounding boxes
        for idx, box in enumerate(metrics.get("bboxes", [])[:2]):
            x1 = int(box["x1"] * w)
            y1 = int(box["y1"] * h)
            x2 = int(box["x2"] * w)
            y2 = int(box["y2"] * h)
            cv2.rectangle(contour_img, (x1, y1), (x2, y2), (255, 215, 0), 1, cv2.LINE_AA)
            label = f"ROI#{idx + 1} ({box['peak_salience']:.2f})"
            cv2.putText(
                contour_img,
                label,
                (x1, max(14, y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.42,
                (255, 235, 130),
                1,
                cv2.LINE_AA,
            )

        peak = metrics.get("peak_coords")
        if peak:
            px = int(peak["x"] * (w - 1))
            py = int(peak["y"] * (h - 1))
            cv2.drawMarker(contour_img, (px, py), (255, 255, 255), cv2.MARKER_CROSS, 12, 1, cv2.LINE_AA)

        _save_rgb("contours", contour_img)

    return saved
