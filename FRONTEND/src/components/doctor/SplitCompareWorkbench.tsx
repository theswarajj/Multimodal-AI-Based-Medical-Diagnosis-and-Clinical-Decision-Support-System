import React, { useState } from 'react';
import { Spatial3DCard } from '../ui/LuxuryPrimitives';
import {
  Activity,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ExternalLink,
  Layers,
  LayoutGrid,
  Sliders,
  Sparkles,
} from 'lucide-react';

interface SplitCompareWorkbenchProps {
  modKey: string;
  modResult: any | null;
  sliderPos: number;
  onSliderChange: (val: number) => void;
  activeLayerId: string;
  onLayerChange: (layerId: string) => void;
  hasUploads: boolean;
}

interface ComparisonPair {
  id: string;
  label: string;
  shortTag: string;
  description: string;
  originalUrl: string;
  overlayUrl: string;
}

const isCompositeFigureUrl = (url: string): boolean => {
  const low = url.toLowerCase();
  return (
    low.includes('dashboard') ||
    low.includes('clinical_report') ||
    low.includes('triplanar') ||
    low.includes('modalities')
  );
};

export const SplitCompareWorkbench: React.FC<SplitCompareWorkbenchProps> = ({
  modKey,
  modResult,
  sliderPos,
  onSliderChange,
  activeLayerId,
  onLayerChange,
  hasUploads,
}) => {
  const [compareMode, setCompareMode] = useState<'one_by_one' | 'all_grid'>('one_by_one');
  const [perCardSliders, setPerCardSliders] = useState<Record<string, number>>({});
  const [showDashboards, setShowDashboards] = useState(false);

  if (!modResult) {
    return (
      <div className="glass-panel rounded-[14px] p-6 text-center text-xs text-graphite-muted">
        <Activity className="w-7 h-7 mx-auto mb-2 text-graphite-muted/40" />
        <p className="font-semibold text-graphite">No {modKey.toUpperCase()} Inference Executed Yet</p>
        <p className="mt-1">
          {hasUploads
            ? `Click "Run ${modKey.toUpperCase()} Model" above to generate separate Grad-CAM++ / LayerCAM / HiResCAM overlays and Original vs. XAI one-by-one split comparisons.`
            : `Upload a ${modKey.toUpperCase()} scan above to run deep CNN & Multi-Scale XAI inference.`}
        </p>
      </div>
    );
  }

  const xaiLayers = modResult.result?.xai_layers || {};
  const xaiSum = modResult.result?.xai_summary || {};
  const uq = modResult.result?.uncertainty || {};
  const probs = modResult.result?.probabilities || {};

  const fallbackRawUrl = xaiLayers.original || '';

  // Build ordered standalone Original vs Individual XAI comparison pairs (never composite dashboards)
  const rawPairs: ComparisonPair[] = [
    xaiLayers.gradcam_pp && fallbackRawUrl
      ? {
          id: 'gradcam_pp',
          label: 'Grad-CAM++ Attribution',
          shortTag: 'Grad-CAM++',
          description: 'Pixel-weighted positive gradients highlighting primary diagnostic focus regions.',
          originalUrl: fallbackRawUrl,
          overlayUrl: xaiLayers.gradcam_pp,
        }
      : null,
    xaiLayers.layercam && fallbackRawUrl
      ? {
          id: 'layercam',
          label: 'Multi-Scale LayerCAM',
          shortTag: 'LayerCAM',
          description: 'Deep + mid-level spatial feature fusion capturing fine lesion texture and boundaries.',
          originalUrl: fallbackRawUrl,
          overlayUrl: xaiLayers.layercam,
        }
      : null,
    xaiLayers.hirescam && fallbackRawUrl
      ? {
          id: 'hirescam',
          label: 'HiResCAM Localization',
          shortTag: 'HiResCAM',
          description: 'High-resolution element-wise gradient attention without global average pooling blur.',
          originalUrl: fallbackRawUrl,
          overlayUrl: xaiLayers.hirescam,
        }
      : null,
    xaiLayers.contours && fallbackRawUrl
      ? {
          id: 'contours',
          label: 'ROI Contours & BBox Fusion',
          shortTag: 'ROI Contours',
          description: 'Hybrid edge-refined consensus with 50%/75% iso-salience contours & quantitative ROIs.',
          originalUrl: fallbackRawUrl,
          overlayUrl: xaiLayers.contours,
        }
      : null,
    xaiLayers.coronal_gradcam_pp && xaiLayers.coronal_original
      ? {
          id: 'coronal_gradcam_pp',
          label: 'Coronal Plane (3D Grad-CAM++)',
          shortTag: 'Coronal CAM',
          description: 'Coronal slice at tumor/peak salience center with 3D Grad-CAM++ attribution.',
          originalUrl: xaiLayers.coronal_original,
          overlayUrl: xaiLayers.coronal_gradcam_pp,
        }
      : null,
    xaiLayers.sagittal_gradcam_pp && xaiLayers.sagittal_original
      ? {
          id: 'sagittal_gradcam_pp',
          label: 'Sagittal Plane (3D Grad-CAM++)',
          shortTag: 'Sagittal CAM',
          description: 'Sagittal slice at tumor/peak salience center with 3D Grad-CAM++ attribution.',
          originalUrl: xaiLayers.sagittal_original,
          overlayUrl: xaiLayers.sagittal_gradcam_pp,
        }
      : null,
  ].filter(Boolean) as ComparisonPair[];

  // Append per-pathology X-ray overlays if present
  const findingOverlays = Array.isArray(xaiLayers.findings) ? xaiLayers.findings : [];
  findingOverlays.forEach((fItem: any, idx: number) => {
    if (fItem?.url && fallbackRawUrl) {
      const pctTxt = fItem.probability ? ` (${(Number(fItem.probability) * 100).toFixed(0)}%)` : '';
      rawPairs.push({
        id: `finding_${idx}`,
        label: `Pathology Focus: ${fItem.label}${pctTxt}`,
        shortTag: fItem.label,
        description: `Class-specific attribution isolating features driving the ${fItem.label} prediction.`,
        originalUrl: fallbackRawUrl,
        overlayUrl: fItem.url,
      });
    }
  });

  const comparisonPairs = rawPairs;
  const activeIdxRaw = comparisonPairs.findIndex((p) => p.id === activeLayerId);
  const activeIdx = activeIdxRaw >= 0 ? activeIdxRaw : 0;
  const currentPair = comparisonPairs[activeIdx] || null;
  const focusCov = xaiSum.focus_coverage_pct ?? xaiSum.focus_volume_pct;

  // Separate composite dashboards from standalone images
  const allFigures: string[] = Array.isArray(modResult.figures) ? modResult.figures : [];
  const compositeDashboards = allFigures.filter((u) => isCompositeFigureUrl(u));

  // Extract concise mini clinical bullets from model text
  const rawLines = String(modResult.text || '')
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean);
  const miniHeadline = rawLines[0] || `${modKey} model diagnostic inference complete.`;
  const miniDetails = rawLines.slice(1, 4);

  const sortedProbs = Object.entries(probs)
    .map(([label, p]) => [label, Number(p)] as [string, number])
    .sort((a, b) => b[1] - a[1]);

  const handleStep = (delta: number) => {
    if (comparisonPairs.length === 0) return;
    const nextIdx = (activeIdx + delta + comparisonPairs.length) % comparisonPairs.length;
    onLayerChange(comparisonPairs[nextIdx].id);
  };

  return (
    <div className="space-y-6">
      {/* SECTION 1: Clinical Summary, XAI Telemetry & Class Probabilities */}
      <div className="glass-panel border-cardinal/20 rounded-[14px] p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-hairline">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[#1F7A5C]" />
            <h4 className="text-sm font-bold text-graphite">
              {modResult.key} Diagnostic Findings &amp; Clinical Telemetry
            </h4>
          </div>
          <div className="flex items-center gap-2 text-[11px] font-mono text-graphite-muted">
            <span>{modResult.filename}</span>
            {modResult.duration != null && (
              <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-[#1F7A5C] border border-emerald-200 font-semibold">
                {modResult.duration}s GPU
              </span>
            )}
          </div>
        </div>

        {/* Porcelain-White 3D Mini Verdict Banner */}
        <Spatial3DCard
          maxTilt={4.5}
          accentColor="cardinal"
          className="!h-auto"
          innerClassName="!rounded-[14px] p-4 space-y-2 !bg-gradient-to-r !from-[#FFF5F6] !via-white !to-[#F8FAFC] border-l-4 border-l-cardinal"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[10px] font-bold uppercase tracking-wider text-cardinal">
              Mini Clinical Verdict ({modResult.key})
            </span>
            {uq.reliability_tier && (
              <span
                className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${
                  uq.reliability_tier === 'HIGH_RELIABILITY'
                    ? 'bg-emerald-50 text-[#15803D] border-emerald-200'
                    : uq.reliability_tier === 'MODERATE_CAUTION'
                    ? 'bg-amber-50 text-amber-800 border-amber-200'
                    : 'bg-blush text-cardinal border-red-200'
                }`}
              >
                {uq.reliability_tier}
              </span>
            )}
          </div>
          <p className="text-sm font-bold text-graphite leading-snug">{miniHeadline}</p>
          {miniDetails.length > 0 && (
            <div className="text-xs text-graphite-muted space-y-0.5 pt-0.5">
              {miniDetails.map((d, idx) => (
                <p key={idx} className="leading-snug">
                  {d}
                </p>
              ))}
            </div>
          )}
        </Spatial3DCard>

        {/* Quantitative XAI + Epistemic UQ Telemetry */}
        {(Object.keys(xaiSum).length > 0 || Object.keys(uq).length > 0) && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 bg-parchment/60 border border-hairline rounded-[10px] p-3">
            <div>
              <span className="text-[10px] uppercase tracking-wider text-graphite-muted block">Epistemic Uncertainty</span>
              <span className="text-xs font-bold text-graphite block mt-0.5">
                {uq.reliability_tier || 'CALIBRATED'}
              </span>
              {uq.epistemic_std != null && (
                <span className="text-[10px] text-graphite-muted block">
                  SD: {Number(uq.epistemic_std).toFixed(4)} • H: {Number(uq.predictive_entropy ?? 0).toFixed(3)}
                </span>
              )}
            </div>
            <div>
              <span className="text-[10px] uppercase tracking-wider text-graphite-muted block">Anatomical Focus</span>
              <span className="text-xs font-bold text-graphite block mt-0.5">
                {xaiSum.quadrant || xaiSum.anatomical_focus || 'Localized ROI'}
              </span>
              <span className="text-[10px] text-graphite-muted">
                Pattern: {xaiSum.localization_pattern || 'Multi-Scale'}
              </span>
            </div>
            <div>
              <span className="text-[10px] uppercase tracking-wider text-graphite-muted block">Saliency Coverage</span>
              <span className="text-xs font-bold text-graphite block mt-0.5">
                {focusCov != null ? `${focusCov}% of field` : 'N/A'}
              </span>
              {xaiSum.bboxes?.length > 0 && (
                <span className="text-[10px] text-graphite-muted">{xaiSum.bboxes.length} detected ROI(s)</span>
              )}
            </div>
            <div>
              <span className="text-[10px] uppercase tracking-wider text-graphite-muted block">Multi-CAM Consensus</span>
              <span className="text-xs font-bold text-graphite block mt-0.5">
                {xaiSum.cam_agreement_score != null
                  ? `${(Number(xaiSum.cam_agreement_score) * 100).toFixed(1)}% IoU`
                  : 'Single-Scale'}
              </span>
              {uq.confidence_stability != null && (
                <span className="text-[10px] text-graphite-muted">
                  Stability: {(Number(uq.confidence_stability) * 100).toFixed(1)}%
                </span>
              )}
            </div>
          </div>
        )}

        {/* Probabilities & Full Model Telemetry */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {sortedProbs.length > 0 && (
            <div className="lg:col-span-6 p-4 bg-snow rounded-[10px] border border-hairline space-y-2.5">
              <span className="text-[11px] font-bold text-graphite uppercase tracking-wider flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-cardinal" />
                <span>Differential Class Probabilities</span>
              </span>
              <div className="space-y-2">
                {sortedProbs.slice(0, 7).map(([label, prob]) => {
                  const pct = prob <= 1 ? prob * 100 : prob;
                  return (
                    <div key={label} className="space-y-1">
                      <div className="flex justify-between text-[11px]">
                        <span className="font-medium text-graphite">{label}</span>
                        <span className="font-mono font-semibold text-graphite">{pct.toFixed(1)}%</span>
                      </div>
                      <div className="h-1.5 w-full bg-porcelain rounded-full overflow-hidden border border-hairline">
                        <div
                          className={`h-full rounded-full ${pct >= 50 ? 'bg-cardinal' : pct >= 25 ? 'bg-amber-500' : 'bg-slate-400'}`}
                          style={{ width: `${Math.min(100, Math.max(2, pct))}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className={`${sortedProbs.length > 0 ? 'lg:col-span-6' : 'lg:col-span-12'} p-4 bg-snow rounded-[10px] border border-hairline space-y-1.5`}>
            <span className="text-[10px] font-bold text-graphite-muted uppercase tracking-wider block">
              Full Model Technical Telemetry
            </span>
            <p className="text-[11px] text-graphite leading-relaxed whitespace-pre-wrap font-sans max-h-56 overflow-y-auto">
              {modResult.text}
            </p>
          </div>
        </div>
      </div>

      {/* SECTION 2: ORIGINAL VS INDIVIDUAL GRAD-CAM — ONE-BY-ONE SPLIT COMPARISON */}
      {comparisonPairs.length > 0 && currentPair && (
        <div className="glass-panel rounded-[14px] p-5 sm:p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-hairline">
            <div>
              <h4 className="text-sm font-bold text-graphite flex items-center gap-2">
                <Sliders className="w-4 h-4 text-cardinal" />
                <span>Original Scan vs. Individual Grad-CAM — One-by-One Split Comparison</span>
              </h4>
              <p className="text-[11px] text-graphite-muted mt-0.5">
                Compare the unedited raw scan directly against each individual Grad-CAM &amp; XAI layer one by one.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setCompareMode('one_by_one')}
                className={`px-3 py-1.5 text-[11px] inline-flex items-center gap-1.5 ${
                  compareMode === 'one_by_one' ? 'pill-btn-active' : 'pill-btn'
                }`}
              >
                <Sliders className="w-3.5 h-3.5" />
                <span>1-by-1 Focused Split</span>
              </button>
              <button
                type="button"
                onClick={() => setCompareMode('all_grid')}
                className={`px-3 py-1.5 text-[11px] inline-flex items-center gap-1.5 ${
                  compareMode === 'all_grid' ? 'pill-btn-active' : 'pill-btn'
                }`}
              >
                <LayoutGrid className="w-3.5 h-3.5" />
                <span>Compare All 1-by-1 ({comparisonPairs.length})</span>
              </button>
            </div>
          </div>

          {compareMode === 'one_by_one' ? (
            <div className="space-y-4">
              {/* Step-by-Step Navigation Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 bg-snow p-2.5 rounded-[10px] border border-hairline">
                <div className="flex flex-wrap items-center gap-1.5">
                  {comparisonPairs.map((pair, idx) => {
                    const active = idx === activeIdx;
                    return (
                      <button
                        key={pair.id}
                        type="button"
                        onClick={() => onLayerChange(pair.id)}
                        className={`px-2.5 py-1 text-[11px] transition-all ${
                          active ? 'pill-btn-active' : 'pill-btn'
                        }`}
                      >
                        {idx + 1}. {pair.shortTag}
                      </button>
                    );
                  })}
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleStep(-1)}
                    className="pill-btn px-2.5 py-1 text-[11px] inline-flex items-center gap-1"
                    title="Previous Grad-CAM comparison"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                    <span>Prev</span>
                  </button>
                  <span className="text-[11px] font-mono font-bold text-graphite px-2">
                    {activeIdx + 1} / {comparisonPairs.length}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleStep(1)}
                    className="pill-btn px-2.5 py-1 text-[11px] inline-flex items-center gap-1"
                    title="Next Grad-CAM comparison"
                  >
                    <span>Next</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {/* Active Pair Header & Interactive Split Curtain + Side-by-Side Reference */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
                <div className="lg:col-span-7 space-y-3 bg-snow border border-hairline rounded-[12px] p-4">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="text-xs font-bold text-graphite block">
                        Original vs. {currentPair.label}
                      </span>
                      <span className="text-[11px] text-graphite-muted">{currentPair.description}</span>
                    </div>
                  </div>

                  <div className="relative w-full aspect-square max-h-[380px] mx-auto rounded-[10px] overflow-hidden border border-hairline bg-slate-950 select-none">
                    <img
                      src={currentPair.originalUrl}
                      alt="Original Scan"
                      className="absolute inset-0 w-full h-full object-contain"
                    />
                    <img
                      src={currentPair.overlayUrl}
                      alt={currentPair.label}
                      className="absolute inset-0 w-full h-full object-contain"
                      style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}
                    />
                    <div
                      className="absolute top-0 bottom-0 w-0.5 bg-white shadow-[0_0_8px_rgba(255,255,255,0.9)] pointer-events-none"
                      style={{ left: `${sliderPos}%` }}
                    >
                      <div className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 px-2 py-0.5 rounded-full bg-cardinal text-white text-[10px] font-bold shadow">
                        ⇆
                      </div>
                    </div>
                    <span className="absolute top-2.5 left-2.5 px-2 py-0.5 rounded bg-black/75 text-white text-[10px] font-semibold">
                      {currentPair.shortTag} ({sliderPos}%)
                    </span>
                    <span className="absolute top-2.5 right-2.5 px-2 py-0.5 rounded bg-black/75 text-slate-200 text-[10px]">
                      Original Scan
                    </span>
                  </div>

                  <div className="space-y-1">
                    <input
                      type="range"
                      min="0"
                      max="100"
                      value={sliderPos}
                      onChange={(e) => onSliderChange(Number(e.target.value))}
                      className="w-full accent-cardinal cursor-pointer"
                    />
                    <div className="flex justify-between text-[10px] text-graphite-muted">
                      <span>0% Original Raw</span>
                      <span className="font-semibold text-graphite">Split Curtain: {sliderPos}%</span>
                      <span>100% {currentPair.shortTag}</span>
                    </div>
                  </div>
                </div>

                {/* Right: Direct Unclipped Side-by-Side (Original | Isolated Active Grad-CAM) */}
                <div className="lg:col-span-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-1 gap-3">
                  <div className="card-3d rounded-[10px] p-3 space-y-2">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-bold text-graphite">Unedited Original Scan</span>
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-mono text-[10px]">BASELINE</span>
                    </div>
                    <img
                      src={currentPair.originalUrl}
                      alt="Original Scan Baseline"
                      className="w-full aspect-square max-h-[168px] object-contain rounded-[8px] bg-slate-950 border border-hairline"
                    />
                  </div>
                  <div className="card-3d rounded-[10px] p-3 space-y-2">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-bold text-cardinal">{currentPair.label}</span>
                      <span className="px-1.5 py-0.5 rounded bg-blush text-cardinal font-mono text-[10px]">XAI LAYER</span>
                    </div>
                    <img
                      src={currentPair.overlayUrl}
                      alt={currentPair.label}
                      className="w-full aspect-square max-h-[168px] object-contain rounded-[8px] bg-slate-950 border border-hairline"
                    />
                  </div>
                </div>
              </div>
            </div>
          ) : (
            /* Compare All 1-by-1 Simultaneously: Every Grad-CAM gets its own Original vs Overlay Split Curtain */
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {comparisonPairs.map((pair, idx) => {
                const pos = perCardSliders[pair.id] ?? 55;
                return (
                  <div key={pair.id} className="card-3d rounded-[12px] p-4 space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="text-xs font-bold text-graphite block">
                          {idx + 1}. Original vs. {pair.label}
                        </span>
                        <span className="text-[10px] text-graphite-muted">{pair.description}</span>
                      </div>
                    </div>

                    <div className="relative w-full aspect-square max-h-[260px] mx-auto rounded-[8px] overflow-hidden border border-hairline bg-slate-950 select-none">
                      <img
                        src={pair.originalUrl}
                        alt="Original Scan"
                        className="absolute inset-0 w-full h-full object-contain"
                      />
                      <img
                        src={pair.overlayUrl}
                        alt={pair.label}
                        className="absolute inset-0 w-full h-full object-contain"
                        style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}
                      />
                      <div
                        className="absolute top-0 bottom-0 w-0.5 bg-white shadow-[0_0_6px_rgba(255,255,255,0.9)] pointer-events-none"
                        style={{ left: `${pos}%` }}
                      />
                      <span className="absolute top-2 left-2 px-1.5 py-0.5 rounded bg-black/75 text-white text-[9px] font-semibold">
                        {pair.shortTag} ({pos}%)
                      </span>
                      <span className="absolute top-2 right-2 px-1.5 py-0.5 rounded bg-black/75 text-slate-200 text-[9px]">
                        Original
                      </span>
                    </div>

                    <input
                      type="range"
                      min="0"
                      max="100"
                      value={pos}
                      onChange={(e) =>
                        setPerCardSliders((prev) => ({ ...prev, [pair.id]: Number(e.target.value) }))
                      }
                      className="w-full accent-cardinal cursor-pointer"
                    />
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* SECTION 3: SEPARATE INDIVIDUAL GRAD-CAM & XAI IMAGES SECTION */}
      {comparisonPairs.length > 0 && (
        <div className="glass-panel rounded-[14px] p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-hairline">
            <div>
              <h4 className="text-sm font-bold text-graphite flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-cardinal" />
                <span>Separate Grad-CAM &amp; Individual XAI Images ({comparisonPairs.length + (fallbackRawUrl ? 1 : 0)})</span>
              </h4>
              <p className="text-[11px] text-graphite-muted mt-0.5">
                Each Grad-CAM attribution layer is rendered and displayed individually rather than merged into a single figure.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {fallbackRawUrl && (
              <div className="card-3d rounded-[12px] p-3.5 space-y-2.5 flex flex-col justify-between">
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-graphite">0. Original Scan</span>
                    <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 border border-hairline">
                      RAW INPUT
                    </span>
                  </div>
                  <img
                    src={fallbackRawUrl}
                    alt="Original Scan"
                    className="w-full aspect-square max-h-52 rounded-[8px] border border-hairline object-contain bg-slate-950"
                  />
                  <p className="text-[11px] text-graphite-muted leading-snug">
                    Clean unaltered diagnostic scan at model evaluation resolution.
                  </p>
                </div>
                <a
                  href={fallbackRawUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="pill-btn w-full py-1.5 text-[11px] inline-flex items-center justify-center gap-1"
                >
                  <ExternalLink className="w-3 h-3" />
                  <span>Open Full Resolution</span>
                </a>
              </div>
            )}

            {comparisonPairs.map((pair, idx) => {
              const isSelected = currentPair?.id === pair.id;
              return (
                <div
                  key={pair.id}
                  className={`card-3d rounded-[12px] p-3.5 space-y-2.5 flex flex-col justify-between ${
                    isSelected ? 'ring-2 ring-cardinal/50' : ''
                  }`}
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-graphite">
                        {idx + 1}. {pair.label}
                      </span>
                      <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-blush text-cardinal border border-cardinal/25">
                        {pair.shortTag}
                      </span>
                    </div>
                    <img
                      src={pair.overlayUrl}
                      alt={pair.label}
                      className="w-full aspect-square max-h-52 rounded-[8px] border border-hairline object-contain bg-slate-950"
                    />
                    <p className="text-[11px] text-graphite-muted leading-snug">{pair.description}</p>
                  </div>

                  <div className="flex items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        onLayerChange(pair.id);
                        setCompareMode('one_by_one');
                      }}
                      className={`flex-1 py-1.5 text-[11px] inline-flex items-center justify-center gap-1 ${
                        isSelected ? 'pill-btn-active' : 'pill-btn'
                      }`}
                    >
                      <Sliders className="w-3 h-3" />
                      <span>Split vs Original</span>
                    </button>
                    <a
                      href={pair.overlayUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="pill-btn px-2.5 py-1.5 text-[11px] inline-flex items-center justify-center"
                      title="Open image in new tab"
                    >
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* SECTION 4: COMPOSITE CLINICAL DASHBOARDS (Separated Below) */}
      {compositeDashboards.length > 0 && (
        <div className="glass-panel rounded-[14px] p-4 sm:p-5 space-y-3">
          <button
            type="button"
            onClick={() => setShowDashboards((prev) => !prev)}
            className="w-full flex items-center justify-between gap-2 text-left"
          >
            <div>
              <span className="text-xs font-bold text-graphite block">
                Composite Clinical Dashboards &amp; Summary Charts ({compositeDashboards.length})
              </span>
              <span className="text-[11px] text-graphite-muted">
                Combined multi-panel quantitative dashboards kept separate from individual Grad-CAM overlays.
              </span>
            </div>
            <span className="pill-btn px-2.5 py-1 text-[11px] inline-flex items-center gap-1 shrink-0">
              {showDashboards ? (
                <>
                  <ChevronUp className="w-3.5 h-3.5" />
                  <span>Hide</span>
                </>
              ) : (
                <>
                  <ChevronDown className="w-3.5 h-3.5" />
                  <span>View Charts</span>
                </>
              )}
            </span>
          </button>

          {showDashboards && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-hairline">
              {compositeDashboards.map((figUrl, idx) => (
                <div key={idx} className="bg-snow p-3 rounded-[10px] border border-hairline space-y-2">
                  <img
                    src={figUrl}
                    alt={`Clinical Summary Dashboard ${idx + 1}`}
                    className="w-full rounded-[6px] border border-hairline object-contain max-h-72 bg-slate-950"
                  />
                  <div className="flex items-center justify-between text-[10px] text-graphite-muted">
                    <span className="font-mono">{figUrl.split('/').pop()}</span>
                    <a
                      href={figUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="text-cardinal hover:underline inline-flex items-center gap-1"
                    >
                      <ExternalLink className="w-3 h-3" />
                      <span>Open</span>
                    </a>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
