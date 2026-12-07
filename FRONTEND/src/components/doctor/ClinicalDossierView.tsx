import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, FileText, Pill, Shield, Sparkles } from 'lucide-react';
import { Button } from '../ui/Button';

interface ClinicalDossierViewProps {
  dossier: any;
  triageLevel: string;
  clinicalIntel: any;
  doctorName?: string;
  doctorReg?: string;
  branding?: any;
  onAdoptPrescriptions?: (rxRows: any[]) => void;
  isAdoptingRx?: boolean;
  showQuickReadMode?: 'both' | 'quick_only' | 'full_only';
}

const HL_TOKEN_RE =
  /(\*\*[^*]+\*\*|\bCRITICAL(?:\s+[A-Z]+)?\b|\bCONTRAINDICATED\b|\bANAPHYLAXIS\b|\bURGENT\b|\bGRADE\s+[EF]\b|\bNEWS2\s+(?:Score\s+)?\d+\b|\bSHOCK\s+INDEX\s*[:=]?\s*\d+(?:\.\d+)?\b|\[(?:CRITICAL\s+)?[HL]\]|\b(?:CAUTION|ABNORMAL|ELEVATED|SpO2\s*\d+%|eGFR\s*\d+|Creatinine\s*[:=]?\s*\d+(?:\.\d+)?|Potassium\s*[:=]?\s*\d+(?:\.\d+)?|Active\s+Ingredients?)\b)/gi;

const ClinicalRichText: React.FC<{ text: string }> = ({ text }) => {
  if (!text) return null;
  const parts = String(text).split(HL_TOKEN_RE);
  return (
    <>
      {parts.map((part, idx) => {
        if (!part) return null;
        if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
          return (
            <strong key={idx} className="font-bold text-graphite">
              {part.slice(2, -2)}
            </strong>
          );
        }
        if (/critical|contraindicated|anaphylaxis|urgent|grade\s+[ef]|shock\s+index/i.test(part)) {
          return (
            <mark
              key={idx}
              className="px-1 py-0.5 rounded bg-rose-100 text-rose-900 font-bold"
            >
              {part}
            </mark>
          );
        }
        if (/\[(?:critical\s+)?[hl]\]|caution|abnormal|elevated|spo2|egfr|creatinine|potassium|news2/i.test(part)) {
          return (
            <mark
              key={idx}
              className="px-1 py-0.5 rounded bg-amber-100 text-amber-900 font-semibold"
            >
              {part}
            </mark>
          );
        }
        if (/active\s+ingredients?/i.test(part)) {
          return (
            <span key={idx} className="font-bold text-emerald-800">
              {part}
            </span>
          );
        }
        return <React.Fragment key={idx}>{part}</React.Fragment>;
      })}
    </>
  );
};

export const ClinicalDossierView: React.FC<ClinicalDossierViewProps> = ({
  dossier,
  triageLevel,
  clinicalIntel,
  doctorName = 'Attending Physician',
  doctorReg = '',
  branding = null,
  onAdoptPrescriptions,
  isAdoptingRx = false,
  showQuickReadMode = 'both',
}) => {
  const [viewMode, setViewMode] = useState<'both' | 'quick_only' | 'full_only'>(showQuickReadMode);
  const quickRead = dossier?.quick_read || {};
  const sections: any[] = dossier?.sections || [];
  const diffMatrix: any[] = dossier?.differential_matrix || [];
  const aiRx: any[] = dossier?.ai_prescriptions || [];
  const reportAttributions: any[] = dossier?.report_attributions || [];

  const [selectedRxIndices, setSelectedRxIndices] = useState<number[]>(() =>
    aiRx
      .map((rx, idx) => (rx.safety_status !== 'CONTRAINDICATED' ? idx : -1))
      .filter((idx) => idx >= 0)
  );

  const toggleRxIdx = (idx: number) => {
    setSelectedRxIndices((prev) =>
      prev.includes(idx) ? prev.filter((i) => i !== idx) : [...prev, idx]
    );
  };

  const news2 = clinicalIntel?.news2 || {};

  return (
    <div className="space-y-6">
      {/* View Switcher Bar */}
      <div className="glass-panel rounded-[12px] p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-bold text-graphite">
          <Sparkles className="w-4 h-4 text-cardinal" />
          <span>Structured Clinical Summary &amp; Executive Brief</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: 'both', label: 'Executive Brief + Full Dossier' },
            { id: 'quick_only', label: 'Executive Brief Only' },
            { id: 'full_only', label: 'Deep Multi-Section Report' },
          ].map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setViewMode(m.id as any)}
              className={`px-3 py-1.5 text-[11px] transition-all ${
                viewMode === m.id ? 'pill-btn-active' : 'pill-btn'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      {/* ===================================================================== */}
      {/* DEDICATED 1-PAGE EXECUTIVE QUICK-READ SHEET                           */}
      {/* ===================================================================== */}
      {viewMode !== 'full_only' && (() => {
        const gradeObj = clinicalIntel?.clinical_grade || {};
        const activeGrade = String(gradeObj.grade || 'A').toUpperCase();
        const scaleItems: any[] = gradeObj.scale || [
          { grade: 'A', label: 'Normal Priority', color_hex: '#15803D', bg_hex: '#ECFDF5' },
          { grade: 'B', label: 'Low Concern', color_hex: '#0D9488', bg_hex: '#F0FDFA' },
          { grade: 'C', label: 'Moderate', color_hex: '#CA8A04', bg_hex: '#FEFCE8' },
          { grade: 'D', label: 'Elevated', color_hex: '#EA580C', bg_hex: '#FFF7ED' },
          { grade: 'E', label: 'Urgent', color_hex: '#DC2626', bg_hex: '#FEF2F2' },
          { grade: 'F', label: 'Severe / Critical', color_hex: '#881337', bg_hex: '#FFE4E6' },
        ];
        return (
        <div className="rounded-[14px] border-2 border-cardinal/35 bg-gradient-to-br from-[#FFFFFF] via-[#FFF9FA] to-[#FFF1F3] p-6 shadow-panel space-y-5">
          {branding && (
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-hairline text-xs">
              <div className="flex items-center gap-3">
                {branding.logo_url && (
                  <img src={branding.logo_url} alt="Hospital emblem" className="w-10 h-10 object-contain rounded border border-hairline bg-white p-1" />
                )}
                <div>
                  <span className="font-bold text-graphite block">{branding.hospital_name}</span>
                  <span className="text-[11px] text-graphite-muted">
                    {branding.software_name} • {branding.software_tagline}
                  </span>
                </div>
              </div>
              <div className="text-right text-[11px]">
                <span className="font-semibold text-emerald-700 block">
                  ✓ Verified By: {branding.verified_by_name}
                </span>
                <span className="text-graphite-muted">
                  Attending: Dr. {doctorName}{doctorReg ? ` (${doctorReg})` : ''}
                </span>
              </div>
            </div>
          )}

          {/* Color-Coded A-F Clinical Priority Grading Scale */}
          <div className="space-y-2">
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
              {scaleItems.map((gItem: any) => {
                const isCurr = gItem.grade === activeGrade;
                return (
                  <div
                    key={gItem.grade}
                    className="rounded-[8px] px-2 py-1.5 text-center transition-all"
                    style={{
                      backgroundColor: isCurr ? gItem.color_hex : gItem.bg_hex,
                      color: isCurr ? '#FFFFFF' : gItem.color_hex,
                      border: isCurr ? '2px solid #0F172A' : '1px solid #E2E8F0',
                    }}
                  >
                    <span className="block text-xs font-black">
                      {isCurr ? `★ GRADE ${gItem.grade}` : gItem.grade}
                    </span>
                    <span className="block text-[9px] font-semibold truncate">{gItem.label}</span>
                  </div>
                );
              })}
            </div>
            {gradeObj.rationale && (
              <p className="text-[11px] text-graphite-muted italic">
                Grade {activeGrade} Rationale: {gradeObj.rationale}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-cardinal/20">
            <div>
              <span className="inline-block px-2.5 py-0.5 rounded-full bg-cardinal text-white text-[10px] font-bold uppercase tracking-wider mb-1">
                2-Page Executive Clinical Summary (Quick Read • Pages 1–2 of PDF)
              </span>
              <h3 className="text-base font-bold text-graphite">
                {quickRead.headline || 'Executive Encounter Summary'}
              </h3>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <span
                className="px-2.5 py-1 rounded-full font-bold uppercase text-[11px] text-white"
                style={{ backgroundColor: gradeObj.color_hex || '#15803D' }}
              >
                Grade {activeGrade}
              </span>
              <span
                className={`px-2.5 py-1 rounded-full font-bold uppercase text-[11px] ${
                  triageLevel === 'URGENT'
                    ? 'bg-red-600 text-white'
                    : triageLevel === 'PRIORITY'
                    ? 'bg-amber-500 text-slate-950'
                    : 'bg-emerald-600 text-white'
                }`}
              >
                Triage: {triageLevel || 'ROUTINE'}
              </span>
              {news2.parameters_evaluated > 0 && (
                <span className="px-2.5 py-1 rounded-full bg-white text-graphite border border-hairline font-bold text-[11px] shadow-subtle">
                  NEWS2: {news2.score} ({news2.risk_level})
                </span>
              )}
            </div>
          </div>

          {/* Attending Physician Consultation Summary Narrative + Key Highlighted Takeaways */}
          {quickRead.doctor_consultation_note && (
            <div className="p-4 rounded-[10px] bg-white border-l-4 border-l-cardinal border border-hairline shadow-subtle space-y-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-cardinal block">
                Doctor&apos;s Bedside Consultation Overview (Highlighted Key Findings)
              </span>
              <p className="text-xs text-graphite leading-relaxed whitespace-pre-wrap">
                <ClinicalRichText text={quickRead.doctor_consultation_note} />
              </p>
            </div>
          )}

          {/* Executive Key Points */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-7 space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-cardinal">
                High-Priority Clinical Takeaways (Highlighted)
              </h4>
              <ul className="space-y-2 text-xs text-graphite">
                {(quickRead.bullets || []).map((b: string, i: number) => (
                  <li key={i} className="flex items-start gap-2 bg-white/90 border border-hairline rounded-[8px] p-2.5">
                    <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-cardinal/10 text-cardinal font-bold text-[10px]">
                      {i + 1}
                    </span>
                    <span className="leading-relaxed">
                      <ClinicalRichText text={b} />
                    </span>
                  </li>
                ))}
              </ul>

              {quickRead.medication_summary?.length > 0 && (
                <div className="p-3.5 rounded-[10px] bg-white border border-hairline space-y-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-graphite flex items-center gap-1.5">
                    <Pill className="w-3.5 h-3.5 text-emerald-700" />
                    <span>Quick-Read Medications &amp; Active Ingredients</span>
                  </span>
                  <div className="space-y-1.5">
                    {quickRead.medication_summary.map((qm: any, qIdx: number) => (
                      <div key={qIdx} className="text-[11px] p-2 rounded bg-snow border border-hairline flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="font-bold text-graphite">{qm.drug_name}</span>{' '}
                          <span className="text-graphite-muted">({qm.dose}, {qm.frequency})</span>
                          <span className="block text-[10px] font-semibold text-emerald-800">
                            Active Ingredients: {qm.active_ingredients}
                          </span>
                        </div>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[9px] font-bold ${
                            qm.safety_status === 'SAFE_CHECKED'
                              ? 'bg-emerald-100 text-emerald-800'
                              : qm.safety_status === 'CAUTION'
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-red-100 text-red-800'
                          }`}
                        >
                          {qm.safety_status}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {quickRead.immediate_next_action && (
                <div className="p-3.5 rounded-[10px] bg-cardinal text-white text-xs space-y-0.5 shadow-subtle">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-rose-100 block">
                    Immediate Clinician Action
                  </span>
                  <p className="font-semibold leading-snug">{quickRead.immediate_next_action}</p>
                </div>
              )}

              {quickRead.return_precautions && (
                <div className="p-3 rounded-[10px] bg-rose-50 border border-rose-200 text-xs space-y-0.5">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-rose-900 block">
                    Red-Flag Emergency Return Precautions (Executive Page 2)
                  </span>
                  <p className="text-[11px] text-rose-950 leading-relaxed">
                    <ClinicalRichText text={quickRead.return_precautions} />
                  </p>
                </div>
              )}
            </div>

            {/* Right Snapshot Column: Critical Alerts, Imaging Verdicts & Abnormal Labs */}
            <div className="lg:col-span-5 space-y-3">
              <div className="p-3.5 rounded-[10px] bg-white border border-hairline space-y-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-graphite flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-cardinal" />
                  <span>Priority Alerts & Contraindications</span>
                </span>
                {quickRead.critical_alerts?.length > 0 ? (
                  <div className="space-y-1.5">
                    {quickRead.critical_alerts.map((al: any, idx: number) => (
                      <div key={idx} className="text-[11px] p-2 rounded bg-rose-50 border border-rose-200 text-rose-950">
                        <span className="font-bold">[{al.severity}]</span> {al.text}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-graphite-muted">No acute red-flag triage or drug-safety alerts raised.</p>
                )}
              </div>

              {quickRead.imaging_verdicts?.length > 0 && (
                <div className="p-3.5 rounded-[10px] bg-white border border-hairline space-y-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-graphite block">
                    Imaging Verdicts Snapshot
                  </span>
                  {quickRead.imaging_verdicts.map((iv: any, idx: number) => (
                    <div key={idx} className="text-[11px] p-2 rounded bg-snow border border-hairline">
                      <div className="font-bold text-graphite flex justify-between">
                        <span>{iv.modality}</span>
                        <span className="text-graphite-muted font-normal">{iv.focus}</span>
                      </div>
                      <p className="text-graphite-muted mt-0.5">{iv.verdict}</p>
                    </div>
                  ))}
                </div>
              )}

              {quickRead.abnormal_labs?.length > 0 && (
                <div className="p-3.5 rounded-[10px] bg-white border border-hairline space-y-1.5">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-graphite block">
                    Flagged Abnormal Labs ({quickRead.abnormal_labs.length})
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {quickRead.abnormal_labs.map((l: any, idx: number) => (
                      <span
                        key={idx}
                        className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                          l.critical ? 'bg-red-100 text-red-800' : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {l.name}: {l.value} {l.unit} ({l.flag || 'CRIT'})
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
        );
      })()}

      {/* ===================================================================== */}
      {/* COMPREHENSIVE 7-SECTION CLINICAL DOSSIER + DIFFERENTIAL + AI RX       */}
      {/* ===================================================================== */}
      {viewMode !== 'quick_only' && (
        <div className="space-y-5">
          {/* AI-Recommended Prescription Plan with Safety Cross-Audit */}
          <div className="bg-porcelain border border-hairline rounded-[12px] p-5 shadow-panel space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-hairline">
              <div>
                <h4 className="text-sm font-bold text-graphite flex items-center gap-2">
                  <Pill className="w-4 h-4 text-cardinal" />
                  <span>AI-Recommended Pharmacotherapy & Prescription Plan (Safety Cross-Audited)</span>
                </h4>
                <p className="text-xs text-graphite-muted mt-0.5">
                  Every proposed medication is deterministically verified against patient allergies, renal creatinine/eGFR, electrolytes, LFTs, HR, and BP.
                </p>
              </div>
              {onAdoptPrescriptions && aiRx.length > 0 && (
                <Button
                  type="button"
                  variant="premium"
                  size="sm"
                  onClick={() => onAdoptPrescriptions(aiRx.filter((_, idx) => selectedRxIndices.includes(idx)))}
                  isLoading={isAdoptingRx}
                  disabled={selectedRxIndices.length === 0}
                >
                  <CheckCircle2 className="w-3.5 h-3.5 mr-1.5" />
                  Adopt Checked Rx ({selectedRxIndices.length}) to Patient Chart
                </Button>
              )}
            </div>

            {aiRx.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-snow text-graphite-muted text-[10px] uppercase">
                    <tr>
                      {onAdoptPrescriptions && <th className="px-3 py-2 w-8">Select</th>}
                      <th className="px-3 py-2">Medication</th>
                      <th className="px-3 py-2">Active Ingredients &amp; Class</th>
                      <th className="px-3 py-2">Dose &amp; Route</th>
                      <th className="px-3 py-2">Frequency &amp; Duration</th>
                      <th className="px-3 py-2">Indication, Monitoring &amp; Counseling</th>
                      <th className="px-3 py-2">Safety &amp; Prescribing MD</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-hairline">
                    {aiRx.map((rx: any, idx: number) => {
                      const st = rx.safety_status || 'SAFE_CHECKED';
                      const checked = selectedRxIndices.includes(idx);
                      return (
                        <tr key={idx} className={st === 'CONTRAINDICATED' ? 'bg-red-50/70' : 'hover:bg-snow/60'}>
                          {onAdoptPrescriptions && (
                            <td className="px-3 py-2.5">
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => toggleRxIdx(idx)}
                                className="rounded accent-cardinal cursor-pointer"
                              />
                            </td>
                          )}
                          <td className="px-3 py-2.5 font-bold text-graphite">{rx.drug_name}</td>
                          <td className="px-3 py-2.5">
                            <span className="font-bold text-emerald-800 block">
                              {rx.active_ingredients || 'Standard INN Formulation'}
                            </span>
                            {rx.drug_class && (
                              <span className="text-[10px] text-graphite-muted italic block">{rx.drug_class}</span>
                            )}
                          </td>
                          <td className="px-3 py-2.5">
                            <span className="font-semibold block">{rx.dose}</span>
                            <span className="text-[11px] text-graphite-muted">{rx.route}</span>
                          </td>
                          <td className="px-3 py-2.5">
                            <span className="block">{rx.frequency}</span>
                            <span className="text-[11px] text-graphite-muted">{rx.duration}</span>
                          </td>
                          <td className="px-3 py-2.5">
                            <span className="block font-semibold text-graphite">{rx.indication}</span>
                            <span className="text-[10px] text-graphite-muted block">{rx.monitoring}</span>
                            {rx.counseling && (
                              <span className="text-[10px] text-indigo-800 block mt-0.5">Counseling: {rx.counseling}</span>
                            )}
                            {rx.rationale && (
                              <span className="text-[10px] text-slate-600 italic block mt-0.5">{rx.rationale}</span>
                            )}
                          </td>
                          <td className="px-3 py-2.5">
                            <span
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                st === 'SAFE_CHECKED'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : st === 'CAUTION'
                                  ? 'bg-amber-100 text-amber-800'
                                  : 'bg-red-100 text-red-800'
                              }`}
                            >
                              <Shield className="w-3 h-3" />
                              ✓ {st}
                            </span>
                            <p className="text-[10px] text-graphite-muted mt-1">{rx.safety_notes}</p>
                            <span className="block text-[10px] font-semibold text-graphite mt-0.5">
                              Dr. {doctorName}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-graphite-muted">
                Run MedGemma Clinical Synthesis to generate structured, safety-audited pharmacotherapy recommendations tailored to this encounter.
              </p>
            )}
          </div>

          {/* Highlighted Traceable Findings Extracted From Each Source Report */}
          {reportAttributions.length > 0 && (
            <div className="bg-porcelain border border-hairline rounded-[12px] p-5 shadow-panel space-y-3">
              <h4 className="text-sm font-bold text-graphite flex items-center gap-2 pb-2 border-b border-hairline">
                <CheckCircle2 className="w-4 h-4 text-[#15803D]" />
                <span>Points Extracted Per Source Report (Verified Provenance)</span>
              </h4>
              <div className="space-y-3">
                {reportAttributions.map((src: any, rIdx: number) => (
                  <div key={rIdx} className="card-3d rounded-[12px] overflow-hidden">
                    <div className="bg-gradient-to-r from-[#FFF5F6] via-white to-[#F8FAFC] text-graphite border-b border-hairline px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="px-2 py-0.5 rounded-full bg-cardinal text-white text-[10px] font-bold uppercase">
                          {src.report_type}
                        </span>
                        <span className="font-bold text-graphite">{src.report_name}</span>
                        <span className="text-[10px] text-graphite-muted">({src.quality_badge})</span>
                      </div>
                      <span className="text-[10px] font-bold text-[#15803D] bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">✓ {src.verified_by}</span>
                    </div>
                    <ul className="p-3 space-y-1 text-xs text-graphite">
                      {(src.points || []).map((pt: string, pIdx: number) => (
                        <li key={pIdx} className="flex items-start gap-2">
                          <span className="text-cardinal font-bold">•</span>
                          <span>
                            <ClinicalRichText text={pt} />
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Ranked Differential Diagnosis Matrix */}
          {diffMatrix.length > 0 && (
            <div className="bg-porcelain border border-hairline rounded-[12px] p-5 shadow-panel space-y-3">
              <h4 className="text-sm font-bold text-graphite flex items-center gap-2 pb-2 border-b border-hairline">
                <FileText className="w-4 h-4 text-cardinal" />
                <span>Differential Diagnosis Matrix</span>
              </h4>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-snow text-graphite-muted text-[10px] uppercase">
                    <tr>
                      <th className="px-3 py-2">Candidate Diagnosis</th>
                      <th className="px-3 py-2">Likelihood</th>
                      <th className="px-3 py-2">Supporting Evidence / Caveats</th>
                      <th className="px-3 py-2">Confirmatory Test / Next Step</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-hairline">
                    {diffMatrix.map((d: any, i: number) => (
                      <tr key={i} className="hover:bg-snow/50">
                        <td className="px-3 py-2 font-bold text-graphite">{d.diagnosis}</td>
                        <td className="px-3 py-2">
                          <span className="px-2 py-0.5 rounded bg-blush text-cardinal font-semibold text-[11px]">
                            {d.likelihood}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-graphite">
                          <span>{d.supporting_features}</span>
                          {d.exclusion_notes && (
                            <span className="block text-[11px] text-graphite-muted mt-0.5">{d.exclusion_notes}</span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-graphite-muted">{d.confirmatory_test}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Structured 7-Section Clinical Dossier Cards */}
          <div className="grid grid-cols-1 gap-4">
            {sections.map((sec: any, idx: number) => (
              <div
                key={sec.key || idx}
                className="bg-porcelain border border-hairline rounded-[12px] p-5 shadow-subtle space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-hairline">
                  <h4 className="text-sm font-bold text-graphite">{sec.title}</h4>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                      sec.source === 'medgemma'
                        ? 'bg-indigo-50 text-indigo-700 border border-indigo-200'
                        : 'bg-slate-100 text-slate-700'
                    }`}
                  >
                    {sec.source === 'medgemma' ? 'MedGemma Clinical AI' : 'Grounded Case Telemetry'}
                  </span>
                </div>
                <div className="text-xs text-graphite leading-relaxed whitespace-pre-wrap font-sans">
                  <ClinicalRichText text={sec.content} />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
