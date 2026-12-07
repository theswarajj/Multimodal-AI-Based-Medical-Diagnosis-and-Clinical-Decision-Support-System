import React, { useState, useEffect, useRef } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { toast } from 'sonner';
import { DoctorLayout } from '../../components/layout/DoctorLayout';
import { StatusChip } from '../../components/ui/StatusChip';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { ClinicalLogo } from '../../components/ui/ClinicalLogo';
import { Spatial3DCard } from '../../components/ui/LuxuryPrimitives';
import { SplitCompareWorkbench } from '../../components/doctor/SplitCompareWorkbench';
import { ClinicalDossierView } from '../../components/doctor/ClinicalDossierView';
import { apiClient } from '../../api/client';
import {
  User,
  Activity,
  UploadCloud,
  FileText,
  Play,
  Download,
  Printer,
  ChevronRight,
  ChevronLeft,
  Shield,
  FileCheck,
  CheckCircle2,
  Sparkles,
  Edit3,
  Pill,
  Plus,
  Trash2,
  RefreshCw,
  MessageSquarePlus,
  ThumbsUp,
} from 'lucide-react';

type PipelineStageId = 'intake' | 'imaging' | 'documents' | 'llm_synthesis' | 'llm_review' | 'summary' | 'report';

const PIPELINE_STAGES: { id: PipelineStageId; num: number; title: string; subtitle: string }[] = [
  { id: 'intake', num: 1, title: 'Patient Details & Vitals', subtitle: 'Demographics, vitals, allergies' },
  { id: 'imaging', num: 2, title: 'Scans & Split Compare', subtitle: 'X-Ray, MRI, Skin XAI' },
  { id: 'documents', num: 3, title: 'PDF / Photos & Labs', subtitle: 'Multi-file OCR & labs' },
  { id: 'llm_synthesis', num: 4, title: 'MedGemma AI & Rx', subtitle: 'Deep synthesis & prescription' },
  { id: 'llm_review', num: 5, title: 'AI Review & Refine', subtitle: 'Accept AI or suggest & regenerate' },
  { id: 'summary', num: 6, title: 'Quick Read & Summary', subtitle: '2-page brief + detailed view' },
  { id: 'report', num: 7, title: 'Sign-Off & Report', subtitle: 'Authorization & certified PDF' },
];

export const PatientWorkspace: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();

  const initialStageParam = searchParams.get('stage') as PipelineStageId | null;
  const [activeStage, setActiveStage] = useState<PipelineStageId>(
    initialStageParam && PIPELINE_STAGES.some((s) => s.id === initialStageParam)
      ? initialStageParam
      : 'imaging'
  );

  // Selected imaging modality inside Stage 2 ('XRAY' | 'MRI' | 'SKIN')
  const [selectedModality, setSelectedModality] = useState<'XRAY' | 'MRI' | 'SKIN'>('XRAY');

  // Stage 1: Editable Patient Profile, Vitals & Clinical History
  const [intakeForm, setIntakeForm] = useState({
    age: '',
    sex: 'Male',
    blood_group: '',
    height_cm: '',
    weight_kg: '',
    phone: '',
    temp_c: '',
    hr: '',
    bp_sys: '',
    bp_dia: '',
    spo2: '',
    rr: '',
    chief_complaint: '',
    onset_duration: '',
    associated_symptoms: '',
    past_history: '',
    family_history: '',
    allergies: '',
    lifestyle: '',
    doctor_question: '',
  });
  const [newMed, setNewMed] = useState({ drug_name: '', active_ingredients: '', dose: '', frequency: '', duration: '', indication: '' });

  // Stage 2: Imaging Upload + Split Compare States
  const [imagingFile, setImagingFile] = useState<File | null>(null);
  const [bodySite, setBodySite] = useState('');
  const [viewType, setViewType] = useState('PA');
  const [narration, setNarration] = useState('');
  const [sliderPositions, setSliderPositions] = useState<Record<string, number>>({});
  const [selectedXaiLayers, setSelectedXaiLayers] = useState<Record<string, string>>({});

  // Stage 3: Multi-file Documents & Notes States
  const [pendingDocFiles, setPendingDocFiles] = useState<File[]>([]);
  const [docNarration, setDocNarration] = useState('');
  const [typedText, setTypedText] = useState('');

  // Running Model / Live SSE States
  const [runningModel, setRunningModel] = useState<string | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisStage, setAnalysisStage] = useState('');
  const [analysisProgress, setAnalysisProgress] = useState(0);
  const [queuePos, setQueuePos] = useState(0);

  // Stage 5: Doctor Review & LLM Suggestion Regeneration States
  const [doctorSuggestions, setDoctorSuggestions] = useState('');
  const [suggestionFocus, setSuggestionFocus] = useState<'all' | 'diagnosis' | 'pharmacotherapy' | 'imaging' | 'summary'>('all');

  // Stage 7: Doctor Decision & Editable Multi-Page PDF States
  const [aiStatus, setAiStatus] = useState<'ACCEPTED' | 'MODIFIED' | 'REJECTED'>('ACCEPTED');
  const [aiStatusReason] = useState('');

  const [editAssessment, setEditAssessment] = useState('');
  const [editPlan, setEditPlan] = useState('');
  const [editDetailedAnalysis, setEditDetailedAnalysis] = useState('');
  const [editQuickSummary, setEditQuickSummary] = useState('');
  const [editTriage, setEditTriage] = useState('ROUTINE');
  const [editFollowUpDate, setEditFollowUpDate] = useState('');

  const syncedCaseRef = useRef<string | null>(null);
  const lastSyncedAnalysisAtRef = useRef<string | null>(null);

  const goToStage = (stage: PipelineStageId) => {
    setActiveStage(stage);
    setSearchParams({ stage });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const { data: caseData } = useQuery({
    queryKey: ['case-workspace', id],
    queryFn: () => apiClient<any>(`/api/doctor/cases/${id}`),
    refetchInterval: isAnalyzing ? 5000 : false,
  });

  // Sync Stage 1 intake form & Stage 6 decision fields when case loads or analysis completes
  useEffect(() => {
    if (!caseData) return;
    const caseKey = String(caseData.id);
    if (syncedCaseRef.current !== caseKey) {
      const p = caseData.patient || {};
      const v = caseData.vitals || {};
      const h = caseData.clinical_history || {};
      setIntakeForm({
        age: p.age != null ? String(p.age) : '',
        sex: p.sex || 'Male',
        blood_group: p.blood_group || '',
        height_cm: p.height_cm != null ? String(p.height_cm) : '',
        weight_kg: p.weight_kg != null ? String(p.weight_kg) : '',
        phone: p.phone || '',
        temp_c: v.temp_c != null ? String(v.temp_c) : '',
        hr: v.hr != null ? String(v.hr) : '',
        bp_sys: v.bp_sys != null ? String(v.bp_sys) : '',
        bp_dia: v.bp_dia != null ? String(v.bp_dia) : '',
        spo2: v.spo2 != null ? String(v.spo2) : '',
        rr: v.rr != null ? String(v.rr) : '',
        chief_complaint: h.chief_complaint || '',
        onset_duration: h.onset_duration || '',
        associated_symptoms: h.associated_symptoms || '',
        past_history: h.past_history || '',
        family_history: h.family_history || '',
        allergies: h.allergies || '',
        lifestyle: h.lifestyle || '',
        doctor_question: h.doctor_question || '',
      });
      setAiStatus(caseData.decision?.ai_recommendation_status || 'ACCEPTED');
      setEditAssessment(caseData.decision?.final_assessment || 'Multimodal diagnostic evaluation completed.');
      setEditPlan(caseData.decision?.management_plan || 'Proceed with safety-checked pharmacotherapy and follow-up.');
      setEditTriage(caseData.triage_level || 'ROUTINE');
      setEditFollowUpDate(caseData.decision?.follow_up_date || '');

      // Auto-select modality if case already has an upload
      const firstUploadMod = caseData.uploads?.[0]?.modality;
      if (firstUploadMod && ['XRAY', 'MRI', 'SKIN'].includes(firstUploadMod)) {
        setSelectedModality(firstUploadMod);
      }
      syncedCaseRef.current = caseKey;
    }

    const completedStamp = caseData.analysis?.completed_at || caseData.analysis?.status || null;
    if (caseData.analysis && lastSyncedAnalysisAtRef.current !== completedStamp) {
      const cleanNarrative = caseData.structured_dossier?.clean_narrative || caseData.analysis.detailed_analysis;
      if (cleanNarrative) {
        setEditDetailedAnalysis(cleanNarrative);
      }
      if (caseData.analysis.quick_summary) {
        setEditQuickSummary(caseData.analysis.quick_summary);
      }
      lastSyncedAnalysisAtRef.current = completedStamp;
    }
  }, [caseData]);

  // Stage 1 Mutations: Update Intake & Add/Remove Meds
  const updateIntakeMutation = useMutation({
    mutationFn: () => {
      const toNum = (s: string) => (s.trim() === '' ? undefined : Number(s));
      const toInt = (s: string) => (s.trim() === '' ? undefined : Math.round(Number(s)));
      return apiClient<any>(`/api/doctor/cases/${id}`, {
        method: 'PUT',
        body: JSON.stringify({
          age: toInt(intakeForm.age),
          sex: intakeForm.sex,
          blood_group: intakeForm.blood_group || undefined,
          height_cm: toNum(intakeForm.height_cm),
          weight_kg: toNum(intakeForm.weight_kg),
          phone: intakeForm.phone || undefined,
          temp_c: toNum(intakeForm.temp_c),
          hr: toNum(intakeForm.hr),
          bp_sys: toInt(intakeForm.bp_sys),
          bp_dia: toInt(intakeForm.bp_dia),
          spo2: toNum(intakeForm.spo2),
          rr: toNum(intakeForm.rr),
          chief_complaint: intakeForm.chief_complaint,
          onset_duration: intakeForm.onset_duration,
          associated_symptoms: intakeForm.associated_symptoms,
          past_history: intakeForm.past_history,
          family_history: intakeForm.family_history,
          allergies: intakeForm.allergies,
          lifestyle: intakeForm.lifestyle,
          doctor_question: intakeForm.doctor_question,
        }),
      });
    },
    onSuccess: () => {
      toast.success('Patient details & bedside vitals updated');
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
    onError: (err: any) => toast.error(err.message || 'Failed to update patient details'),
  });

  const addMedicineMutation = useMutation({
    mutationFn: (medPayload: any) =>
      apiClient(`/api/doctor/cases/${id}/medicines`, {
        method: 'POST',
        body: JSON.stringify(medPayload),
      }),
    onSuccess: () => {
      toast.success('Medication added to patient chart');
      setNewMed({ drug_name: '', active_ingredients: '', dose: '', frequency: '', duration: '', indication: '' });
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
    onError: (err: any) => toast.error(err.message || 'Failed to add medication'),
  });

  const deleteMedicineMutation = useMutation({
    mutationFn: (medId: number) =>
      apiClient(`/api/doctor/cases/${id}/medicines/${medId}`, { method: 'DELETE' }),
    onSuccess: () => {
      toast.success('Medication removed');
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
  });

  const adoptRxMutation = useMutation({
    mutationFn: (rxRows: any[]) =>
      apiClient<any>(`/api/doctor/cases/${id}/medicines/bulk`, {
        method: 'POST',
        body: JSON.stringify({ medicines: rxRows, replace_existing: false }),
      }),
    onSuccess: (data: any) => {
      toast.success(`Adopted ${data.added_count} AI-recommended medication(s) to patient chart`);
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
    onError: (err: any) => toast.error(err.message || 'Failed to adopt prescription'),
  });

  // Stage 2 Mutations: Upload Imaging + Run Single/All Models
  const uploadImagingMutation = useMutation({
    mutationFn: (modality: string) => {
      if (!imagingFile) throw new Error('No image file selected');
      const formData = new FormData();
      formData.append('file', imagingFile);
      formData.append('modality', modality);
      if (modality === 'SKIN') formData.append('body_site', bodySite);
      if (modality === 'XRAY') formData.append('view', viewType);
      formData.append('doctor_narration', narration);
      return apiClient(`/api/doctor/cases/${id}/upload-imaging`, {
        method: 'POST',
        body: formData,
      });
    },
    onSuccess: () => {
      toast.success(`${selectedModality} scan uploaded — ready to run CNN + Multi-Scale XAI`);
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
      setImagingFile(null);
      setNarration('');
    },
    onError: (err: any) => toast.error(err.message || 'Imaging upload failed'),
  });

  const runModelMutation = useMutation({
    mutationFn: (modality: string) => {
      setRunningModel(modality);
      return apiClient<any>(`/api/doctor/cases/${id}/run-model/${modality}`, { method: 'POST' });
    },
    onSuccess: (data: any, modality: string) => {
      setRunningModel(null);
      toast.success(data.message || `${modality} inference completed`);
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
    onError: (err: any) => {
      setRunningModel(null);
      toast.error(err.message || 'Model execution failed');
    },
  });

  const runAllUploadedModels = async () => {
    const uploadedMods = Array.from(new Set(uploads.map((u: any) => String(u.modality).toUpperCase())));
    if (uploadedMods.length === 0) {
      toast.error('Upload at least one X-Ray, MRI, or Skin scan first.');
      return;
    }
    for (const mod of uploadedMods) {
      setRunningModel(mod);
      try {
        const res = await apiClient<any>(`/api/doctor/cases/${id}/run-model/${mod}`, { method: 'POST' });
        toast.success(res.message || `${mod} completed`);
      } catch (err: any) {
        toast.error(`${mod} failed: ${err.message || 'Unknown error'}`);
      }
    }
    setRunningModel(null);
    queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
  };

  // Stage 3 Mutations: Batch Multi-File Document Upload + Typed Text
  const uploadDocsBatchMutation = useMutation({
    mutationFn: (filesToUpload: File[]) => {
      const formData = new FormData();
      filesToUpload.forEach((f) => formData.append('files', f));
      formData.append('doc_kind', 'report');
      if (docNarration.trim()) formData.append('doctor_narration', docNarration.trim());
      return apiClient<any>(`/api/doctor/cases/${id}/upload-documents-batch`, {
        method: 'POST',
        body: formData,
      });
    },
    onSuccess: (data: any) => {
      toast.success(`Processed ${data.files_processed} file(s) & extracted ${data.total_labs_extracted} lab biomarkers`);
      setPendingDocFiles([]);
      setDocNarration('');
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
    onError: (err: any) => toast.error(err.message || 'Batch document OCR failed'),
  });

  const addTypedDocMutation = useMutation({
    mutationFn: () =>
      apiClient(`/api/doctor/cases/${id}/typed-document`, {
        method: 'POST',
        body: JSON.stringify({ text: typedText, doc_kind: 'report' }),
      }),
    onSuccess: () => {
      toast.success('Clinical note processed & lab values extracted');
      setTypedText('');
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
    onError: (err: any) => toast.error(err.message || 'Processing failed'),
  });

  // Stage 4: Full MedGemma LLM Multimodal Synthesis & Prescription SSE Pipeline
  const startEventSource = () => {
    const es = new EventSource(`/api/doctor/cases/${id}/analysis-stream`);
    es.addEventListener('stage', (e: any) => {
      try {
        const payload = JSON.parse(e.data);
        setAnalysisStage(payload.label || payload.stage);
        setAnalysisProgress(payload.progress || 50);
      } catch {}
    });
    es.addEventListener('queue_update', (e: any) => {
      try {
        const payload = JSON.parse(e.data);
        setQueuePos(payload.queue_position);
      } catch {}
    });
    es.addEventListener('complete', () => {
      setIsAnalyzing(false);
      setRunningModel(null);
      es.close();
      toast.success('MedGemma synthesis, quick-read & safety-checked Rx ready!');
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    });
    es.addEventListener('error', () => {
      setIsAnalyzing(false);
      setRunningModel(null);
      es.close();
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    });
  };

  const runLLMMutation = useMutation({
    mutationFn: () => {
      setRunningModel('LLM');
      return apiClient<any>(`/api/doctor/cases/${id}/run-analysis`, { method: 'POST' });
    },
    onSuccess: (data: any) => {
      toast.info(data.message || 'MedGemma LLM analysis & prescription engine queued');
      setIsAnalyzing(true);
      setQueuePos(data.queue_position);
      startEventSource();
    },
    onError: (err: any) => {
      setRunningModel(null);
      toast.error(err.message || 'Could not queue MedGemma LLM synthesis');
    },
  });

  // Stage 5: Doctor Review — Accept AI Output or Regenerate with Clinical Suggestions
  const regenerateLlmMutation = useMutation({
    mutationFn: (opts: { decision_mode: 'accept' | 'revise'; doctor_suggestions?: string; focus_area?: string }) =>
      apiClient<any>(`/api/doctor/cases/${id}/regenerate-llm`, {
        method: 'POST',
        body: JSON.stringify(opts),
      }),
    onSuccess: (data: any) => {
      const cleanNar = data.structured_dossier?.clean_narrative || data.detailed_analysis;
      if (cleanNar) setEditDetailedAnalysis(cleanNar);
      if (data.quick_summary) setEditQuickSummary(data.quick_summary);
      if (data.decision_mode === 'accept') {
        setAiStatus('ACCEPTED');
        toast.success('Approved AI clinical output — proceeding to 2-Page Executive Summary');
        queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
        goToStage('summary');
      } else {
        setAiStatus('MODIFIED');
        toast.success(
          data.used_live_llm
            ? `Regenerated clinical dossier via MedGemma (Revision #${data.revision_count})`
            : `Applied physician suggestions to clinical dossier (Revision #${data.revision_count})`
        );
        queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
      }
    },
    onError: (err: any) => toast.error(err.message || 'Could not update AI synthesis'),
  });

  // Stage 6: Lock Decision & Compile >= 5-Page PDF
  const decisionMutation = useMutation({
    mutationFn: () =>
      apiClient(`/api/doctor/cases/${id}/decision`, {
        method: 'POST',
        body: JSON.stringify({
          final_assessment: editAssessment,
          management_plan: editPlan,
          follow_up_date: editFollowUpDate,
          ai_recommendation_status: aiStatus,
          ai_status_reason: aiStatusReason,
          sign_off: true,
        }),
      }),
    onSuccess: () => {
      toast.success('Clinical decision signed off & locked');
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
    },
    onError: (err: any) => toast.error(err.message || 'Sign-off failed'),
  });

  const generatePdfMutation = useMutation({
    mutationFn: () =>
      apiClient<{ pdf_url: string; filename: string; version: number }>(`/api/doctor/cases/${id}/generate-pdf`, {
        method: 'POST',
        body: JSON.stringify({
          final_assessment: editAssessment,
          management_plan: editPlan,
          detailed_analysis: editDetailedAnalysis,
          quick_summary: editQuickSummary,
          triage_level: editTriage,
          follow_up_date: editFollowUpDate,
        }),
      }),
    onSuccess: (data) => {
      toast.success(`Certified clinical dossier compiled (v${data.version})`);
      queryClient.invalidateQueries({ queryKey: ['case-workspace', id] });
      window.open(data.pdf_url, '_blank');
    },
    onError: (err: any) => toast.error(err.message || 'Report generation failed'),
  });

  // Derived workspace entities
  const patient = caseData?.patient || {};
  const vitals = caseData?.vitals || {};
  const uploads = caseData?.uploads || [];
  const documents = caseData?.documents || [];
  const medicines = caseData?.medicines || [];
  const analysis = caseData?.analysis;
  const decision = caseData?.decision;
  const reports = caseData?.reports || [];
  const clinicalIntel = caseData?.clinical_intelligence || analysis?.results?.clinical_intelligence || null;
  const structuredDossier = caseData?.structured_dossier || analysis?.results?.structured_dossier || null;
  const news2 = clinicalIntel?.news2 || {};
  const calculators = clinicalIntel?.calculators || {};

  const currentModalityUploads = uploads.filter((u: any) => u.modality === selectedModality);
  const getModalityResult = (modKey: string) => {
    const runs = analysis?.results?.runs || [];
    return runs.find((r: any) => r.key === modKey.toUpperCase()) || null;
  };
  const selectedModResult = getModalityResult(selectedModality);

  const stageDone: Record<PipelineStageId, boolean> = {
    intake: Boolean(patient.name),
    imaging: (analysis?.results?.runs?.length || 0) > 0,
    documents: documents.length > 0,
    llm_synthesis: analysis?.status === 'COMPLETED',
    llm_review: Boolean(analysis?.doctor_llm_review?.status),
    summary: analysis?.status === 'COMPLETED',
    report: reports.length > 0 || Boolean(decision?.is_signed_off),
  };

  return (
    <DoctorLayout
      title={`Clinical Workspace: ${patient.name || 'Loading...'}`}
      subtitle={`MRN: ${patient.patient_code || '-'} • Case: ${caseData?.case_code || '-'}`}
      isLoading={isAnalyzing || runningModel !== null}
      actions={
        <div className="flex items-center gap-2">
          {reports.length > 0 && (
            <Button variant="outline" size="sm" onClick={() => goToStage('report')}>
              <Download className="w-3.5 h-3.5 mr-1" />
              PDF Report (v{reports.length})
            </Button>
          )}
          <Button
            variant="premium"
            size="sm"
            onClick={() => {
              goToStage('llm_synthesis');
              runLLMMutation.mutate();
            }}
            isLoading={runLLMMutation.isPending || isAnalyzing}
          >
            <Sparkles className="w-3.5 h-3.5 mr-1.5" />
            Run MedGemma AI + Rx
          </Button>
        </div>
      }
    >
      {/* Screen Freeze Overlay During GPU Inference / MedGemma */}
      {(runningModel !== null || isAnalyzing) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-graphite/55 backdrop-blur-md p-4">
          <div className="relative flex flex-col items-center justify-center p-10 rounded-[28px] bg-porcelain/95 border border-white/70 shadow-[0_32px_80px_-14px_rgba(200,16,46,0.4)] space-y-4 max-w-sm text-center">
            <ClinicalLogo size="xl" mode="loop" showText={false} />
            {isAnalyzing && (
              <div className="w-full space-y-1.5">
                <p className="text-xs font-bold text-graphite">{analysisStage || 'Executing Multimodal Pipeline...'}</p>
                <div className="h-1.5 w-full bg-snow rounded-full overflow-hidden border border-hairline">
                  <div className="h-full bg-cardinal transition-all duration-300" style={{ width: `${analysisProgress}%` }} />
                </div>
                {queuePos > 0 && <p className="text-[10px] text-graphite-muted">Queue position #{queuePos}</p>}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Patient Telemetry Summary Bar */}
      <div className="glass-panel rounded-[16px] p-4 sm:p-5 mb-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-full bg-cardinal/10 border border-cardinal/20 text-cardinal flex items-center justify-center font-bold text-sm">
            {patient.name ? patient.name[0] : 'P'}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-bold text-sm text-graphite">{patient.name || 'Patient'}</span>
              <StatusChip status={caseData?.triage_level || 'ROUTINE'} size="sm" />
              {clinicalIntel?.clinical_grade && (
                <span
                  className="px-2.5 py-0.5 rounded-full text-[10px] font-black text-white shadow-subtle"
                  style={{ backgroundColor: clinicalIntel.clinical_grade.color_hex || '#15803D' }}
                >
                  GRADE {clinicalIntel.clinical_grade.grade} • {clinicalIntel.clinical_grade.label}
                </span>
              )}
              {news2.parameters_evaluated > 0 && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-900 text-white">
                  NEWS2: {news2.score} ({news2.risk_level})
                </span>
              )}
            </div>
            <div className="text-xs text-graphite-muted flex flex-wrap items-center gap-2">
              <span>{patient.age ? `${patient.age} yrs` : '-'}</span>
              <span>•</span>
              <span className="capitalize">{patient.sex || '-'}</span>
              <span>•</span>
              <span>Blood: {patient.blood_group || '-'}</span>
              {calculators.bmi && (
                <>
                  <span>•</span>
                  <span>BMI: {calculators.bmi}</span>
                </>
              )}
            </div>
          </div>
        </div>

        {/* Fixed Bedside Vitals Readout */}
        <div className="flex flex-wrap items-center gap-4 text-xs border-l border-hairline pl-4">
          <div>
            <span className="text-[10px] text-graphite-muted uppercase block">HR</span>
            <span className="font-bold text-graphite tabular-nums">{vitals.hr != null ? `${vitals.hr} bpm` : '-'}</span>
          </div>
          <div>
            <span className="text-[10px] text-graphite-muted uppercase block">BP</span>
            <span className="font-bold text-graphite tabular-nums">
              {vitals.bp_sys != null ? `${vitals.bp_sys}/${vitals.bp_dia ?? 80}` : '-'}
            </span>
          </div>
          <div>
            <span className="text-[10px] text-graphite-muted uppercase block">SpO2</span>
            <span className="font-bold text-graphite tabular-nums">{vitals.spo2 != null ? `${vitals.spo2}%` : '-'}</span>
          </div>
          <div>
            <span className="text-[10px] text-graphite-muted uppercase block">Temp</span>
            <span className="font-bold text-graphite tabular-nums">{vitals.temp_c != null ? `${vitals.temp_c} °C` : '-'}</span>
          </div>
          <div>
            <span className="text-[10px] text-graphite-muted uppercase block">Shock Idx</span>
            <span className="font-bold text-graphite tabular-nums">{calculators.shock_index ?? '-'}</span>
          </div>
        </div>
      </div>

      {/* UNBROKEN 7-STAGE LINEAR CLINICAL PIPELINE BAR */}
      <div className="glass-panel rounded-[16px] p-3 mb-6 overflow-x-auto">
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 min-w-[780px]">
          {PIPELINE_STAGES.map((st) => {
            const isCurrent = activeStage === st.id;
            const isDone = stageDone[st.id];
            return (
              <button
                key={st.id}
                type="button"
                onClick={() => goToStage(st.id)}
                className={`relative text-left p-2.5 flex items-start gap-2 rounded-[10px] transition-all ${
                  isCurrent
                    ? 'text-white'
                    : isDone
                    ? 'pill-btn border-emerald-200/90 hover:border-emerald-400'
                    : 'pill-btn'
                }`}
              >
                {isCurrent && (
                  <motion.span
                    layoutId="workspace-stage-pill"
                    transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                    className="absolute inset-0 rounded-[10px] pill-btn-active"
                  />
                )}
                <span
                  className={`relative z-10 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-bold mt-0.5 ${
                    isCurrent
                      ? 'bg-white text-cardinal shadow-sm'
                      : isDone
                      ? 'bg-emerald-600 text-white'
                      : 'bg-porcelain border border-hairline text-graphite-muted'
                  }`}
                >
                  {isDone && !isCurrent ? '✓' : st.num}
                </span>
                <div className="relative z-10 min-w-0">
                  <span className={`block text-[11px] font-bold truncate ${isCurrent ? 'text-white' : 'text-graphite'}`}>
                    {st.title}
                  </span>
                  <span className={`block text-[10px] truncate ${isCurrent ? 'text-rose-100' : 'text-graphite-muted'}`}>
                    {st.subtitle}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* ===================================================================== */}
      {/* STAGE 1: PATIENT DETAILS, VITALS, ALLERGIES & BASELINE MEDICATIONS    */}
      {/* ===================================================================== */}
      {activeStage === 'intake' && (
        <div className="space-y-6">
          <div className="glass-panel rounded-[16px] p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-hairline">
              <div>
                <h3 className="text-base font-bold text-graphite flex items-center gap-2">
                  <User className="w-4 h-4 text-cardinal" />
                  <span>Step 1: Patient Profile, Vitals, Allergies & History</span>
                </h3>
                <p className="text-xs text-graphite-muted">
                  Review or update baseline biometrics, bedside vitals (NEWS2 + Shock Index), allergies, and home medications before imaging.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => updateIntakeMutation.mutate()}
                  isLoading={updateIntakeMutation.isPending}
                >
                  Save Changes
                </Button>
                <Button
                  variant="premium"
                  size="sm"
                  onClick={async () => {
                    await updateIntakeMutation.mutateAsync();
                    goToStage('imaging');
                  }}
                  isLoading={updateIntakeMutation.isPending}
                >
                  Save & Continue to Imaging
                  <ChevronRight className="w-4 h-4 ml-1" />
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-xs">
              <Input label="Age (yrs)" type="number" value={intakeForm.age} onChange={(e) => setIntakeForm({ ...intakeForm, age: e.target.value })} />
              <div>
                <label className="text-xs font-medium text-graphite mb-1.5 block">Sex</label>
                <select
                  value={intakeForm.sex}
                  onChange={(e) => setIntakeForm({ ...intakeForm, sex: e.target.value })}
                  className="w-full px-3 py-2 text-sm bg-porcelain text-graphite rounded-[6px] border border-hairline"
                >
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                  <option value="Other">Other</option>
                </select>
              </div>
              <Input label="Blood Group" value={intakeForm.blood_group} onChange={(e) => setIntakeForm({ ...intakeForm, blood_group: e.target.value })} />
              <Input label="Height (cm)" type="number" value={intakeForm.height_cm} onChange={(e) => setIntakeForm({ ...intakeForm, height_cm: e.target.value })} />
              <Input label="Weight (kg)" type="number" value={intakeForm.weight_kg} onChange={(e) => setIntakeForm({ ...intakeForm, weight_kg: e.target.value })} />
              <Input label="Phone" value={intakeForm.phone} onChange={(e) => setIntakeForm({ ...intakeForm, phone: e.target.value })} />
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-xs pt-2 border-t border-hairline">
              <Input label="Temp (°C)" type="number" step="0.1" value={intakeForm.temp_c} onChange={(e) => setIntakeForm({ ...intakeForm, temp_c: e.target.value })} />
              <Input label="Heart Rate (bpm)" type="number" value={intakeForm.hr} onChange={(e) => setIntakeForm({ ...intakeForm, hr: e.target.value })} />
              <Input label="Systolic BP" type="number" value={intakeForm.bp_sys} onChange={(e) => setIntakeForm({ ...intakeForm, bp_sys: e.target.value })} />
              <Input label="Diastolic BP" type="number" value={intakeForm.bp_dia} onChange={(e) => setIntakeForm({ ...intakeForm, bp_dia: e.target.value })} />
              <Input label="SpO2 (%)" type="number" value={intakeForm.spo2} onChange={(e) => setIntakeForm({ ...intakeForm, spo2: e.target.value })} />
              <Input label="Resp. Rate (/min)" type="number" value={intakeForm.rr} onChange={(e) => setIntakeForm({ ...intakeForm, rr: e.target.value })} />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-hairline">
              <Input label="Chief Complaint" value={intakeForm.chief_complaint} onChange={(e) => setIntakeForm({ ...intakeForm, chief_complaint: e.target.value })} />
              <Input label="Onset & Duration" value={intakeForm.onset_duration} onChange={(e) => setIntakeForm({ ...intakeForm, onset_duration: e.target.value })} />
              <Input label="Associated Symptoms" value={intakeForm.associated_symptoms} onChange={(e) => setIntakeForm({ ...intakeForm, associated_symptoms: e.target.value })} />
              <Input label="Known Allergies" value={intakeForm.allergies} onChange={(e) => setIntakeForm({ ...intakeForm, allergies: e.target.value })} />
              <Input label="Past Medical / Surgical History" value={intakeForm.past_history} onChange={(e) => setIntakeForm({ ...intakeForm, past_history: e.target.value })} />
              <Input label="Doctor's Specific Clinical Question" value={intakeForm.doctor_question} onChange={(e) => setIntakeForm({ ...intakeForm, doctor_question: e.target.value })} />
            </div>

            {/* Baseline Home Medications Manager */}
            <div className="pt-3 border-t border-hairline space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-graphite flex items-center gap-1.5">
                <Pill className="w-3.5 h-3.5 text-cardinal" />
                <span>Active Medications ({medicines.length})</span>
              </h4>
              {medicines.length > 0 && (
                <div className="divide-y divide-hairline border border-hairline rounded-[8px] bg-snow text-xs">
                  {medicines.map((m: any) => (
                    <div key={m.id} className="px-3 py-2 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-bold text-graphite">{m.drug_name}</span>{' '}
                        <span className="text-graphite-muted">
                          {m.dose} {m.frequency} {m.duration} {m.indication ? `• ${m.indication}` : ''}
                        </span>
                        {m.active_ingredients && (
                          <span className="block text-[10px] font-semibold text-emerald-800">
                            Active Ingredients: {m.active_ingredients}{m.drug_class ? ` (${m.drug_class})` : ''}
                          </span>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => deleteMedicineMutation.mutate(m.id)}
                        className="text-graphite-muted hover:text-cardinal p-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <div className="grid grid-cols-2 sm:grid-cols-7 gap-2 text-xs">
                <input
                  placeholder="Drug / Brand name"
                  value={newMed.drug_name}
                  onChange={(e) => setNewMed({ ...newMed, drug_name: e.target.value })}
                  className="px-2.5 py-1.5 bg-snow border border-hairline rounded col-span-2"
                />
                <input
                  placeholder="Active ingredients (auto if blank)"
                  value={newMed.active_ingredients}
                  onChange={(e) => setNewMed({ ...newMed, active_ingredients: e.target.value })}
                  className="px-2.5 py-1.5 bg-snow border border-hairline rounded col-span-2"
                />
                <input
                  placeholder="Dose"
                  value={newMed.dose}
                  onChange={(e) => setNewMed({ ...newMed, dose: e.target.value })}
                  className="px-2.5 py-1.5 bg-snow border border-hairline rounded"
                />
                <input
                  placeholder="Frequency"
                  value={newMed.frequency}
                  onChange={(e) => setNewMed({ ...newMed, frequency: e.target.value })}
                  className="px-2.5 py-1.5 bg-snow border border-hairline rounded"
                />
                <div className="flex gap-1.5">
                  <input
                    placeholder="Indication"
                    value={newMed.indication}
                    onChange={(e) => setNewMed({ ...newMed, indication: e.target.value })}
                    className="px-2.5 py-1.5 bg-snow border border-hairline rounded w-full min-w-0"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => newMed.drug_name.trim() && addMedicineMutation.mutate(newMed)}
                    disabled={!newMed.drug_name.trim()}
                  >
                    <Plus className="w-3.5 h-3.5" />
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* STAGE 2: DIAGNOSTIC IMAGING (X-RAY, MRI, SKIN) + SPLIT COMPARE + MINI  */}
      {/* ===================================================================== */}
      {activeStage === 'imaging' && (
        <div className="space-y-6">
          <div className="glass-panel rounded-[16px] p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-hairline">
              <div>
                <h3 className="text-base font-bold text-graphite">
                  Step 2: Diagnostic Imaging Models & Interactive Split Compare
                </h3>
                <p className="text-xs text-graphite-muted mt-0.5">
                  Upload Chest X-Ray, Brain MRI, or Skin Dermoscopy scans and inspect Grad-CAM++, LayerCAM & HiResCAM overlays with mini clinical descriptions.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {uploads.length > 0 && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={runAllUploadedModels}
                    isLoading={runningModel !== null}
                  >
                    <Play className="w-3.5 h-3.5 mr-1.5" />
                    Run All Uploaded Scans ({Array.from(new Set(uploads.map((u: any) => u.modality))).length})
                  </Button>
                )}
                <Button
                  variant="premium"
                  size="md"
                  onClick={() => runModelMutation.mutate(selectedModality)}
                  isLoading={runningModel === selectedModality}
                  disabled={currentModalityUploads.length === 0}
                >
                  <Play className="w-3.5 h-3.5 mr-1.5 fill-current" />
                  Run {selectedModality} Model
                </Button>
              </div>
            </div>

            {/* Modality Selector Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {[
                { key: 'XRAY' as const, name: 'Chest X-Ray (CheXpert)', desc: '14 thoracic pathologies • DenseNet-121 + XAI' },
                { key: 'MRI' as const, name: 'Brain MRI (BraTS)', desc: '3D volumetric tumor • 3D ResNet-18 + Triplanar XAI' },
                { key: 'SKIN' as const, name: 'Skin Lesion (HAM10000)', desc: '7 pigmented lesions • EfficientNet-B3 + Contours' },
              ].map((m) => {
                const count = uploads.filter((u: any) => u.modality === m.key).length;
                const done = Boolean(getModalityResult(m.key));
                const active = selectedModality === m.key;
                return (
                  <button
                    key={m.key}
                    type="button"
                    onClick={() => {
                      setSelectedModality(m.key);
                      setImagingFile(null);
                    }}
                    className={`p-3.5 text-left transition-all ${
                      active ? 'pill-btn-active' : 'card-3d rounded-[10px]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={`text-xs font-bold ${active ? 'text-white' : 'text-graphite'}`}>{m.name}</span>
                      {done ? (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px] font-bold">✓ Analyzed</span>
                      ) : count > 0 ? (
                        <span className="px-1.5 py-0.5 rounded bg-sky-100 text-sky-800 text-[10px] font-bold">{count} Ready</span>
                      ) : null}
                    </div>
                    <p className={`text-[11px] mt-0.5 ${active ? 'text-rose-100' : 'text-graphite-muted'}`}>{m.desc}</p>
                  </button>
                );
              })}
            </div>

            {/* Upload Dropzone for Active Modality */}
            <div className="p-4 border-2 border-dashed border-hairline rounded-[8px] bg-snow/50 text-center hover:border-cardinal transition-colors">
              <input
                type="file"
                onChange={(e) => {
                  if (e.target.files && e.target.files[0]) setImagingFile(e.target.files[0]);
                }}
                className="hidden"
                id="stage-imaging-upload"
                accept={selectedModality === 'MRI' ? '.npz,.nii,.nii.gz' : '.png,.jpg,.jpeg,.bmp,.tif,.tiff'}
              />
              <label htmlFor="stage-imaging-upload" className="cursor-pointer block">
                <UploadCloud className="w-6 h-6 text-cardinal mx-auto mb-1" />
                <span className="text-xs font-semibold text-graphite block">
                  {imagingFile ? imagingFile.name : `Click to attach ${selectedModality} scan`}
                </span>
                <span className="text-[11px] text-graphite-muted">
                  {selectedModality === 'MRI' ? 'Supports .npz BraTS volumes' : 'Supports high-res PNG, JPG, TIF dermoscopy / radiography'}
                </span>
              </label>
            </div>

            {imagingFile && (
              <div className="p-4 bg-snow rounded-[8px] border border-hairline space-y-3 text-xs">
                {selectedModality === 'SKIN' && (
                  <Input label="Anatomical body site" placeholder="e.g. Left upper arm, posterior calf" value={bodySite} onChange={(e) => setBodySite(e.target.value)} />
                )}
                {selectedModality === 'XRAY' && (
                  <div>
                    <label className="text-xs font-medium text-graphite mb-1 block">Projection view</label>
                    <select value={viewType} onChange={(e) => setViewType(e.target.value)} className="w-full px-2.5 py-1.5 bg-porcelain rounded border border-hairline text-xs">
                      <option value="PA">Posteroanterior (PA)</option>
                      <option value="AP">Anteroposterior (AP)</option>
                      <option value="Lateral">Lateral</option>
                    </select>
                  </div>
                )}
                <Input label="Clinical objective / notes" placeholder="e.g. Evaluate consolidation or asymmetric border" value={narration} onChange={(e) => setNarration(e.target.value)} />
                <Button variant="primary" size="sm" onClick={() => uploadImagingMutation.mutate(selectedModality)} isLoading={uploadImagingMutation.isPending}>
                  Upload {selectedModality} Scan
                </Button>
              </div>
            )}
          </div>

          {/* Interactive Doctor Split Compare + Separate Grad-CAMs + Mini Verdict */}
          <SplitCompareWorkbench
            modKey={selectedModality}
            modResult={selectedModResult}
            sliderPos={sliderPositions[`${selectedModality}_slider`] ?? 55}
            onSliderChange={(val) => setSliderPositions((prev) => ({ ...prev, [`${selectedModality}_slider`]: val }))}
            activeLayerId={selectedXaiLayers[`${selectedModality}_slider`] || 'gradcam_pp'}
            onLayerChange={(layerId) => setSelectedXaiLayers((prev) => ({ ...prev, [`${selectedModality}_slider`]: layerId }))}
            hasUploads={currentModalityUploads.length > 0}
          />

          {/* Step Navigation Footer */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button variant="outline" size="md" onClick={() => goToStage('intake')}>
              <ChevronLeft className="w-4 h-4 mr-1" />
              Back: Patient Details
            </Button>
            <Button variant="premium" size="md" onClick={() => goToStage('documents')}>
              Continue to PDF, Photos & Multiple Labs (Step 3)
              <ChevronRight className="w-4 h-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* STAGE 3: MULTI-FILE PDF / PHOTO / DOCUMENT UPLOAD + OCR + LABS        */}
      {/* ===================================================================== */}
      {activeStage === 'documents' && (
        <div className="space-y-6">
          <div className="glass-panel rounded-[16px] p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-hairline">
              <div>
                <h3 className="text-base font-bold text-graphite">
                  Step 3: Multi-File Document Upload (PDFs, Lab Photos, Prescriptions)
                </h3>
                <p className="text-xs text-graphite-muted mt-0.5">
                  Upload multiple PDFs, photos, DOCX, or CSV lab sheets at once with CV-deskew OCR, entity extraction, and 35+ biomarker range checks.
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={() => runModelMutation.mutate('TEXT')} isLoading={runningModel === 'TEXT'}>
                <Play className="w-3.5 h-3.5 mr-1.5" />
                Refresh Lab Audit
              </Button>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Multi-File Dropzone */}
              <div className="lg:col-span-7 space-y-3">
                <div className="p-5 border-2 border-dashed border-hairline rounded-[10px] bg-snow/60 text-center hover:border-cardinal transition-colors">
                  <input
                    type="file"
                    multiple
                    onChange={(e) => {
                      if (e.target.files && e.target.files.length > 0) {
                        const chosen = Array.from(e.target.files);
                        setPendingDocFiles((prev) => [...prev, ...chosen]);
                      }
                    }}
                    className="hidden"
                    id="multi-doc-upload"
                    accept=".pdf,.png,.jpg,.jpeg,.bmp,.tif,.tiff,.docx,.txt,.csv"
                  />
                  <label htmlFor="multi-doc-upload" className="cursor-pointer block">
                    <UploadCloud className="w-7 h-7 text-cardinal mx-auto mb-1.5" />
                    <span className="text-xs font-bold text-graphite block">
                      Select Multiple PDFs, Photos, or Clinical Reports
                    </span>
                    <span className="text-[11px] text-graphite-muted">
                      Hold Ctrl/Shift to select multiple files • Supports PDF, PNG, JPG, TIF, DOCX, CSV, TXT
                    </span>
                  </label>
                </div>

                {pendingDocFiles.length > 0 && (
                  <div className="p-4 bg-snow rounded-[10px] border border-hairline space-y-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-graphite">Queued Files ({pendingDocFiles.length})</span>
                      <button type="button" onClick={() => setPendingDocFiles([])} className="text-[11px] text-cardinal hover:underline">
                        Clear all
                      </button>
                    </div>
                    <div className="space-y-1.5 max-h-40 overflow-y-auto">
                      {pendingDocFiles.map((f, idx) => (
                        <div key={`${f.name}-${idx}`} className="flex items-center justify-between px-2.5 py-1.5 bg-porcelain rounded border border-hairline">
                          <span className="truncate font-medium text-graphite">{f.name} ({(f.size / 1024).toFixed(1)} KB)</span>
                          <button
                            type="button"
                            onClick={() => setPendingDocFiles((prev) => prev.filter((_, i) => i !== idx))}
                            className="text-graphite-muted hover:text-cardinal ml-2"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                    <Input
                      label="Optional batch narration"
                      placeholder="e.g. Outside lab panel + discharge summary photos"
                      value={docNarration}
                      onChange={(e) => setDocNarration(e.target.value)}
                    />
                    <Button
                      variant="premium"
                      size="sm"
                      onClick={() => uploadDocsBatchMutation.mutate(pendingDocFiles)}
                      isLoading={uploadDocsBatchMutation.isPending}
                    >
                      <UploadCloud className="w-3.5 h-3.5 mr-1.5" />
                      Upload & OCR Process {pendingDocFiles.length} File(s)
                    </Button>
                  </div>
                )}
              </div>

              {/* Paste Typed Clinical Notes */}
              <div className="lg:col-span-5 space-y-2.5 bg-snow/60 border border-hairline rounded-[10px] p-4">
                <span className="text-xs font-bold text-graphite block">Or Paste Clinical / Lab Text Directly</span>
                <textarea
                  placeholder="Paste lab values, outside consult note, or discharge text here..."
                  value={typedText}
                  onChange={(e) => setTypedText(e.target.value)}
                  className="w-full h-32 p-2.5 text-xs bg-porcelain text-graphite rounded-[6px] border border-hairline focus:border-cardinal"
                />
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => addTypedDocMutation.mutate()}
                  disabled={!typedText.trim()}
                  isLoading={addTypedDocMutation.isPending}
                >
                  Extract Labs & Entities from Note
                </Button>
              </div>
            </div>
          </div>

          {/* Processed Documents with OCR Telemetry, Clinical Entities & Labs */}
          {documents.map((d: any) => (
            <div key={d.id} className="bg-porcelain border border-hairline rounded-[12px] p-5 shadow-panel space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-hairline">
                <div>
                  <span className="font-bold text-sm text-graphite block">{d.filename}</span>
                  <span className="text-[11px] text-graphite-muted">
                    Method: {d.extraction_method} • Extracted Labs: {d.labs?.length || 0}
                  </span>
                </div>
                {d.ocr_telemetry && (
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        ['HIGH_FIDELITY', 'EXCELLENT', 'DIGITAL_PDF'].includes(d.ocr_telemetry.quality_grade)
                          ? 'bg-emerald-100 text-emerald-800'
                          : ['MODERATE', 'GOOD'].includes(d.ocr_telemetry.quality_grade)
                          ? 'bg-sky-100 text-sky-800'
                          : 'bg-amber-100 text-amber-800'
                      }`}
                    >
                      OCR: {d.ocr_telemetry.quality_grade || 'VERIFIED'}
                      {d.ocr_telemetry.mean_confidence != null
                        ? ` (${(Number(d.ocr_telemetry.mean_confidence) <= 1 ? Number(d.ocr_telemetry.mean_confidence) * 100 : Number(d.ocr_telemetry.mean_confidence)).toFixed(1)}%)`
                        : ''}
                    </span>
                    {d.ocr_telemetry.preprocessing_steps?.slice(0, 3).map((step: string, sIdx: number) => (
                      <span key={sIdx} className="px-2 py-0.5 rounded bg-parchment border border-hairline text-[10px] text-graphite-muted">
                        {step}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {d.entities &&
                (d.entities.medications?.length > 0 ||
                  d.entities.allergies?.length > 0 ||
                  d.entities.vitals_mentions?.length > 0 ||
                  d.entities.impressions?.length > 0) && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 bg-parchment/50 border border-hairline rounded-[9px] p-3 text-xs">
                    {d.entities.medications?.length > 0 && (
                      <div>
                        <span className="text-[10px] font-bold uppercase text-graphite-muted block">Detected Medications</span>
                        <span className="text-graphite">{d.entities.medications.join(', ')}</span>
                      </div>
                    )}
                    {d.entities.allergies?.length > 0 && (
                      <div>
                        <span className="text-[10px] font-bold uppercase text-red-700 block">Detected Allergies</span>
                        <span className="text-red-800 font-semibold">{d.entities.allergies.join(', ')}</span>
                      </div>
                    )}
                    {d.entities.vitals_mentions?.length > 0 && (
                      <div>
                        <span className="text-[10px] font-bold uppercase text-graphite-muted block">Document Vitals</span>
                        <span className="text-graphite">{d.entities.vitals_mentions.join(' • ')}</span>
                      </div>
                    )}
                    {d.entities.impressions?.length > 0 && (
                      <div>
                        <span className="text-[10px] font-bold uppercase text-graphite-muted block">Clinical Impressions</span>
                        <span className="text-graphite">{d.entities.impressions.join(' | ')}</span>
                      </div>
                    )}
                  </div>
                )}

              {d.ocr_telemetry?.low_confidence_lines?.length > 0 && (
                <div className="rounded-[8px] bg-amber-50 border border-amber-200 px-3 py-2 text-[11px] text-amber-900">
                  <span className="font-bold">OCR Verification Suggested ({d.ocr_telemetry.low_confidence_lines.length} line(s)): </span>
                  {d.ocr_telemetry.low_confidence_lines.slice(0, 2).map((item: any, idx: number) => (
                    <span key={idx} className="mr-2">
                      "{item.line}" ({(Number(item.confidence) <= 1 ? Number(item.confidence) * 100 : Number(item.confidence)).toFixed(0)}%)
                    </span>
                  ))}
                </div>
              )}

              {d.labs?.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-snow text-graphite-muted text-[10px] uppercase">
                      <tr>
                        <th className="px-3 py-2">Test Name</th>
                        <th className="px-3 py-2">Value</th>
                        <th className="px-3 py-2">Reference</th>
                        <th className="px-3 py-2">Flag</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-hairline">
                      {d.labs.map((l: any, i: number) => (
                        <tr key={i} className="hover:bg-snow/60">
                          <td className="px-3 py-2 font-medium text-graphite">{l.name}</td>
                          <td className="px-3 py-2 tabular-nums">{l.value} {l.unit}</td>
                          <td className="px-3 py-2 text-graphite-muted">{l.ref_range || '-'}</td>
                          <td className="px-3 py-2">
                            {l.is_critical ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blush text-cardinal">CRITICAL {l.flag}</span>
                            ) : l.flag ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-50 text-amber-700">{l.flag === 'H' ? 'HIGH' : 'LOW'}</span>
                            ) : (
                              <span className="text-graphite-subtle text-[11px]">Normal</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ))}

          {/* Step Navigation Footer */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button variant="outline" size="md" onClick={() => goToStage('imaging')}>
              <ChevronLeft className="w-4 h-4 mr-1" />
              Back: Imaging & Split Compare
            </Button>
            <Button
              variant="premium"
              size="md"
              onClick={async () => {
                try {
                  await runModelMutation.mutateAsync('TEXT');
                } catch {}
                goToStage('llm_synthesis');
              }}
            >
              Proceed to MedGemma AI Synthesis & Prescription (Step 4)
              <ChevronRight className="w-4 h-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* STAGE 4: MEDGEMMA LLM SYNTHESIS & AI PRESCRIPTION ENGINE              */}
      {/* ===================================================================== */}
      {activeStage === 'llm_synthesis' && (
        <div className="space-y-6">
          {/* Porcelain-White 3D Clinical Intelligence Telemetry Cockpit */}
          {clinicalIntel && (
            <Spatial3DCard
              maxTilt={3}
              accentColor="cardinal"
              innerClassName="!rounded-[20px] p-5 sm:p-6 space-y-4 !bg-gradient-to-br !from-white !via-[#FFFFFF] !to-[#FFF7F8]"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline pb-3">
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex h-2.5 w-2.5 rounded-full bg-[#1F7A5C] shadow-[0_0_8px_rgba(31,122,92,0.45)] animate-pulse" />
                  <h3 className="text-sm font-bold tracking-wide uppercase text-graphite">
                    Step 4: MedGemma LLM Multimodal Synthesis &amp; Pharmacotherapy Engine
                  </h3>
                </div>
                <Button
                  variant="premium"
                  size="md"
                  onClick={() => runLLMMutation.mutate()}
                  isLoading={runLLMMutation.isPending || isAnalyzing}
                >
                  <Sparkles className="w-4 h-4 mr-1.5" />
                  {analysis?.status === 'COMPLETED' ? 'Re-Run MedGemma Synthesis & Rx' : 'Run MedGemma Analysis & Rx Engine'}
                </Button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-4 gap-3.5">
                <div className="card-3d rounded-[12px] p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-graphite-muted">NEWS2 Score</span>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blush text-cardinal border border-cardinal/20">
                      {news2.risk_level || 'LOW'}
                    </span>
                  </div>
                  <div className="text-2xl font-bold text-graphite">{news2.score ?? 0}</div>
                  <p className="text-[11px] text-graphite-muted">{news2.clinical_response || 'Vitals monitored'}</p>
                </div>

                <div className="card-3d rounded-[12px] p-3.5 space-y-1">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-graphite-muted block">Physiological Indices</span>
                  <div className="text-xs text-graphite space-y-0.5">
                    <div>MAP: <b>{calculators.map_mmhg ? `${calculators.map_mmhg} mmHg` : 'N/A'}</b></div>
                    <div>Shock Index: <b>{calculators.shock_index ?? 'N/A'}</b> ({calculators.shock_status || '-'})</div>
                    <div>BMI / BSA: <b>{calculators.bmi ?? '-'}</b> / {calculators.bsa_m2 ?? '-'} m²</div>
                  </div>
                </div>

                <div className="card-3d rounded-[12px] p-3.5 space-y-1">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-graphite-muted block">XAI &amp; OCR Telemetry</span>
                  <div className="text-xs text-graphite space-y-0.5">
                    <div>Uncertainty: <b>{clinicalIntel.xai_reliability?.worst_uncertainty_tier || 'PENDING'}</b></div>
                    <div>CAM IoU: <b>{clinicalIntel.xai_reliability?.mean_cam_agreement != null ? `${(clinicalIntel.xai_reliability.mean_cam_agreement * 100).toFixed(1)}%` : 'N/A'}</b></div>
                    <div>OCR Grade: <b>{clinicalIntel.ocr_fidelity?.quality_grade || 'NONE'}</b></div>
                  </div>
                </div>

                <div className="card-3d rounded-[12px] p-3.5 space-y-1">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-graphite-muted block">Safety Guardrails</span>
                  <div className={`text-2xl font-bold ${(clinicalIntel.drug_safety_alerts?.length || 0) > 0 ? 'text-cardinal' : 'text-[#15803D]'}`}>
                    {clinicalIntel.drug_safety_alerts?.length || 0}
                  </div>
                  <p className="text-[11px] text-graphite-muted">
                    {(clinicalIntel.drug_safety_alerts?.length || 0) > 0
                      ? 'Active allergy/renal/electrolyte flags'
                      : 'All documented meds safety-cleared'}
                  </p>
                </div>
              </div>

              {clinicalIntel.drug_safety_alerts?.length > 0 && (
                <div className="space-y-2 pt-1">
                  {clinicalIntel.drug_safety_alerts.map((al: any, idx: number) => (
                    <div
                      key={idx}
                      className={`rounded-[10px] px-3.5 py-2.5 border text-xs font-medium ${
                        al.severity === 'CRITICAL'
                          ? 'bg-blush border-cardinal/35 text-cardinal'
                          : 'bg-amber-50 border-amber-200 text-amber-900'
                      }`}
                    >
                      <b>[{al.severity}] {al.category} ({al.drug}):</b> {al.message}
                    </div>
                  ))}
                </div>
              )}
            </Spatial3DCard>
          )}

          {/* LLM Output & Safety-Audited AI Prescriptions Panel */}
          {analysis?.error_message && (
            <div className="p-4 rounded-[10px] bg-amber-50 border border-amber-300 text-xs text-amber-900">
              <b>MedGemma Notice:</b> {analysis.error_message}. Deterministic grounded dossier, XAI attribution, NEWS2 scoring, and lab synthesis remain active.
            </div>
          )}

          {structuredDossier && (
            <ClinicalDossierView
              dossier={structuredDossier}
              triageLevel={caseData?.triage_level || 'ROUTINE'}
              clinicalIntel={clinicalIntel}
              doctorName={caseData?.doctor?.full_name}
              doctorReg={caseData?.doctor?.reg_number}
              branding={caseData?.branding}
              onAdoptPrescriptions={(rows) => adoptRxMutation.mutate(rows)}
              isAdoptingRx={adoptRxMutation.isPending}
              showQuickReadMode="full_only"
            />
          )}

          {/* Step Navigation Footer */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button variant="outline" size="md" onClick={() => goToStage('documents')}>
              <ChevronLeft className="w-4 h-4 mr-1" />
              Back: Documents & Labs
            </Button>
            <Button variant="premium" size="md" onClick={() => goToStage('llm_review')}>
              Review AI Output &amp; Suggest Refinements (Step 5)
              <ChevronRight className="w-4 h-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* STAGE 5: DOCTOR-IN-THE-LOOP AI OUTPUT REVIEW & SUGGESTION REGENERATION */}
      {/* ===================================================================== */}
      {activeStage === 'llm_review' && (
        <div className="space-y-6">
          <div className="glass-panel rounded-[16px] p-6 space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-4 pb-4 border-b border-hairline">
              <div>
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <span className="px-2.5 py-0.5 rounded-full bg-cardinal text-white text-[10px] font-bold uppercase tracking-wider">
                    Step 5 • Doctor AI Review Gate
                  </span>
                  {analysis?.doctor_llm_review?.status && (
                    <span className="px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold uppercase">
                      {analysis.doctor_llm_review.status === 'accepted_as_generated'
                        ? '✓ Approved As Generated'
                        : `✓ Regenerated (Rev #${analysis.doctor_llm_review.revision_count || 1})`}
                    </span>
                  )}
                </div>
                <h3 className="text-base font-bold text-graphite flex items-center gap-2">
                  <MessageSquarePlus className="w-5 h-5 text-cardinal" />
                  <span>Inspect MedGemma Synthesis: Go with AI or Suggest Changes &amp; Regenerate</span>
                </h3>
                <p className="text-xs text-graphite-muted mt-0.5">
                  Review the generated consultation draft below. Either approve the AI output directly or enter diagnostic/prescription directives to regenerate the dossier and PDF summary.
                </p>
              </div>

              <Button
                type="button"
                variant="premium"
                size="md"
                onClick={() => regenerateLlmMutation.mutate({ decision_mode: 'accept' })}
                isLoading={regenerateLlmMutation.isPending}
              >
                <ThumbsUp className="w-4 h-4 mr-1.5" />
                Go with AI Output → Step 6
              </Button>
            </div>

            {/* Suggestion Studio */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <div className="lg:col-span-7 space-y-3">
                <div>
                  <label className="text-xs font-bold text-graphite block mb-1.5">
                    Target Section Focus for AI Regeneration
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { id: 'all', label: 'Entire Consultation & Rx' },
                      { id: 'diagnosis', label: 'Diagnosis & Differential' },
                      { id: 'pharmacotherapy', label: 'Medicines & Active Ingredients' },
                      { id: 'imaging', label: 'Imaging & XAI Emphasis' },
                      { id: 'summary', label: '2-Page Quick Summary' },
                    ].map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setSuggestionFocus(opt.id as any)}
                        className={`px-3 py-1.5 text-[11px] transition-all ${
                          suggestionFocus === opt.id ? 'pill-btn-active' : 'pill-btn'
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="text-xs font-bold text-graphite block mb-1.5">
                    Doctor&apos;s Requested Changes / Clinical Directives
                  </label>
                  <textarea
                    rows={4}
                    placeholder="Example: Emphasize borderline renal function (eGFR 28), replace Penicillin-class suggestion with Azithromycin 500mg daily, clarify bilateral chest X-ray XAI region, and highlight red-flag return symptoms in the 2-page summary..."
                    value={doctorSuggestions}
                    onChange={(e) => setDoctorSuggestions(e.target.value)}
                    className="w-full p-3 text-xs bg-white text-graphite rounded-[10px] border border-hairline focus:border-cardinal focus:outline-none shadow-subtle"
                  />
                  <div className="flex flex-wrap gap-1.5 mt-2">
                    {[
                      'Prioritize renal-safe antibiotics and state active salt ingredients.',
                      'Make 2-page quick summary warmer and clearer for patient counseling.',
                      'Expand differential diagnosis ranking with confirmatory imaging next steps.',
                    ].map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        onClick={() =>
                          setDoctorSuggestions((prev) => (prev.trim() ? `${prev.trim()} ${preset}` : preset))
                        }
                        className="text-[10px] px-2.5 py-1 rounded-full bg-snow border border-hairline text-graphite-muted hover:text-cardinal hover:border-cardinal/40 transition-colors"
                      >
                        + {preset}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <Button
                    type="button"
                    variant="primary"
                    size="md"
                    disabled={!doctorSuggestions.trim()}
                    isLoading={regenerateLlmMutation.isPending}
                    onClick={() =>
                      regenerateLlmMutation.mutate({
                        decision_mode: 'revise',
                        doctor_suggestions: doctorSuggestions,
                        focus_area: suggestionFocus,
                      })
                    }
                  >
                    <RefreshCw className="w-4 h-4 mr-1.5" />
                    Regenerate AI Output per Suggestion
                  </Button>
                </div>
              </div>

              {/* Revision Audit History */}
              <div className="lg:col-span-5 rounded-[12px] bg-snow border border-hairline p-4 space-y-3">
                <span className="text-[11px] font-bold uppercase tracking-wider text-graphite block">
                  AI Review &amp; Regeneration Audit Trail ({analysis?.llm_revision_history?.length || 0})
                </span>
                {analysis?.llm_revision_history?.length > 0 ? (
                  <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                    {analysis.llm_revision_history.map((rev: any, idx: number) => (
                      <div key={idx} className="p-2.5 rounded-[8px] bg-white border border-hairline text-[11px] space-y-1">
                        <div className="flex items-center justify-between font-bold text-graphite">
                          <span>Revision #{rev.revision} ({rev.focus_area})</span>
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700">
                            {rev.used_live_llm ? 'Live MedGemma' : 'Grounded Directive'}
                          </span>
                        </div>
                        <p className="text-graphite-muted leading-snug">{rev.suggestions}</p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-graphite-muted leading-relaxed">
                    No doctor revision prompts submitted yet. Choose <b>Go with AI Output</b> above to proceed immediately, or enter suggestions to regenerate a revised clinical draft.
                  </p>
                )}
              </div>
            </div>
          </div>

          {structuredDossier && (
            <ClinicalDossierView
              dossier={structuredDossier}
              triageLevel={caseData?.triage_level || 'ROUTINE'}
              clinicalIntel={clinicalIntel}
              doctorName={caseData?.doctor?.full_name}
              doctorReg={caseData?.doctor?.reg_number}
              branding={caseData?.branding}
              onAdoptPrescriptions={(rows) => adoptRxMutation.mutate(rows)}
              isAdoptingRx={adoptRxMutation.isPending}
              showQuickReadMode="both"
            />
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button variant="outline" size="md" onClick={() => goToStage('llm_synthesis')}>
              <ChevronLeft className="w-4 h-4 mr-1" />
              Back: Step 4 MedGemma AI
            </Button>
            <Button variant="premium" size="md" onClick={() => goToStage('summary')}>
              Open 2-Page Executive Brief &amp; Summary (Step 6)
              <ChevronRight className="w-4 h-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* STAGE 6: EXECUTIVE CLINICAL BRIEF & WELL-STRUCTURED MEDICAL SUMMARY   */}
      {/* ===================================================================== */}
      {activeStage === 'summary' && (
        <div className="space-y-6">
          {structuredDossier ? (
            <ClinicalDossierView
              dossier={structuredDossier}
              triageLevel={caseData?.triage_level || 'ROUTINE'}
              clinicalIntel={clinicalIntel}
              doctorName={caseData?.doctor?.full_name}
              doctorReg={caseData?.doctor?.reg_number}
              branding={caseData?.branding}
              onAdoptPrescriptions={(rows) => adoptRxMutation.mutate(rows)}
              isAdoptingRx={adoptRxMutation.isPending}
              showQuickReadMode="both"
            />
          ) : (
            <div className="glass-panel rounded-[12px] p-8 text-center text-xs text-graphite-muted">
              <Activity className="w-8 h-8 mx-auto mb-2 text-cardinal opacity-80" />
              <p className="font-semibold text-graphite">Clinical Summary Ready to Synthesize</p>
              <Button variant="premium" size="sm" className="mt-3" onClick={() => goToStage('llm_synthesis')}>
                Go to Step 4 to Run MedGemma Synthesis
              </Button>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button variant="outline" size="md" onClick={() => goToStage('llm_review')}>
              <ChevronLeft className="w-4 h-4 mr-1" />
              Back: AI Review &amp; Refine
            </Button>
            <Button variant="premium" size="md" onClick={() => goToStage('report')}>
              Proceed to Physician Sign-Off &amp; Clinical Report (Step 7)
              <ChevronRight className="w-4 h-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {/* ===================================================================== */}
      {/* STAGE 7: SIGN-OFF & CERTIFIED CLINICAL DOSSIER PDF EXPORT             */}
      {/* ===================================================================== */}
      {activeStage === 'report' && (
        <div className="space-y-6">
          <div className="glass-panel rounded-[16px] p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-hairline">
              <div>
                <h3 className="text-base font-bold text-graphite flex items-center gap-2">
                  <FileCheck className="w-5 h-5 text-cardinal" />
                  <span>Step 7: Attending Sign-Off &amp; Certified Clinical Dossier Export</span>
                </h3>
                <p className="text-xs text-graphite-muted mt-0.5">
                  Compiles Executive Brief, Clinical History &amp; OCR Provenance, Diagnostic Imaging XAI Plates, Laboratory Audit &amp; Pharmacotherapy Sign-Off.
                </p>
              </div>
              <Button variant="premium" size="md" onClick={() => generatePdfMutation.mutate()} isLoading={generatePdfMutation.isPending}>
                <Download className="w-4 h-4 mr-1.5" />
                Compile &amp; Export Clinical Dossier
              </Button>
            </div>

            {reports.length > 0 && (
              <div className="p-3 bg-snow rounded-[8px] border border-hairline text-xs flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FileText className="w-4 h-4 text-cardinal" />
                  <span className="font-semibold text-graphite">Compiled PDF Reports ({reports.length} version(s))</span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {reports.map((rep: any) => (
                    <a
                      key={rep.id}
                      href={`/api/doctor/cases/${id}/pdf?version=${rep.version}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="pill-btn px-3 py-1.5 text-[11px] flex items-center gap-1.5"
                    >
                      <Download className="w-3 h-3" />
                      <span>Download v{rep.version}</span>
                    </a>
                  ))}
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left: Sign-Off + Editable Report Overrides */}
              <div className="lg:col-span-7 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-graphite uppercase tracking-wider flex items-center gap-1.5">
                    <Edit3 className="w-3.5 h-3.5 text-cardinal" />
                    <span>Physician Decision &amp; Report Overrides</span>
                  </h4>
                </div>

                <div>
                  <label className="text-xs font-semibold text-graphite mb-1.5 block">AI Recommendation Action</label>
                  <div className="inline-flex gap-1.5 p-1 bg-snow border border-hairline rounded-[11px]">
                    {(['ACCEPTED', 'MODIFIED', 'REJECTED'] as const).map((st) => {
                      const active = aiStatus === st;
                      return (
                        <button
                          key={st}
                          type="button"
                          onClick={() => setAiStatus(st)}
                          className={`relative px-3.5 py-1.5 rounded-[8px] text-xs font-semibold transition-colors ${
                            active ? 'text-white' : 'text-graphite-muted hover:text-graphite'
                          }`}
                        >
                          {active && (
                            <motion.span
                              layoutId="report-ai-action-pill"
                              transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                              className="absolute inset-0 rounded-[8px] pill-btn-active"
                            />
                          )}
                          <span className="relative z-10">{st}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs font-medium text-graphite mb-1 block">Triage Level</label>
                    <select
                      value={editTriage}
                      onChange={(e) => setEditTriage(e.target.value)}
                      className="w-full px-3 py-1.5 bg-snow rounded-[6px] border border-hairline text-xs font-semibold text-graphite"
                    >
                      <option value="ROUTINE">ROUTINE</option>
                      <option value="PRIORITY">PRIORITY</option>
                      <option value="URGENT">URGENT</option>
                    </select>
                  </div>
                  <Input
                    label="Scheduled Follow-up Date"
                    type="date"
                    value={editFollowUpDate}
                    onChange={(e) => setEditFollowUpDate(e.target.value)}
                  />
                </div>

                <div>
                  <label className="text-xs font-medium text-graphite mb-1 block">Final Clinical Assessment</label>
                  <textarea
                    rows={3}
                    className="w-full p-2.5 text-xs bg-porcelain text-graphite rounded-[6px] border border-hairline focus:border-cardinal"
                    value={editAssessment}
                    onChange={(e) => setEditAssessment(e.target.value)}
                  />
                </div>

                <div>
                  <label className="text-xs font-medium text-graphite mb-1 block">Management & Pharmacotherapy Plan</label>
                  <textarea
                    rows={3}
                    className="w-full p-2.5 text-xs bg-porcelain text-graphite rounded-[6px] border border-hairline focus:border-cardinal"
                    value={editPlan}
                    onChange={(e) => setEditPlan(e.target.value)}
                  />
                </div>

                <div>
                  <label className="text-xs font-medium text-graphite mb-1 block">Executive Quick-Read Bullets (Editable)</label>
                  <textarea
                    rows={4}
                    className="w-full p-2.5 text-xs bg-porcelain text-graphite rounded-[6px] border border-hairline focus:border-cardinal font-sans"
                    value={editQuickSummary}
                    onChange={(e) => setEditQuickSummary(e.target.value)}
                  />
                </div>

                <div>
                  <label className="text-xs font-medium text-graphite mb-1 block">Detailed Multimodal Narrative</label>
                  <textarea
                    rows={5}
                    className="w-full p-2.5 text-xs bg-porcelain text-graphite rounded-[6px] border border-hairline focus:border-cardinal font-sans"
                    value={editDetailedAnalysis}
                    onChange={(e) => setEditDetailedAnalysis(e.target.value)}
                  />
                </div>

                <div className="flex flex-wrap gap-2.5 pt-2">
                  <Button
                    variant="outline"
                    size="md"
                    onClick={() => decisionMutation.mutate()}
                    isLoading={decisionMutation.isPending}
                    disabled={!editAssessment.trim() || !editPlan.trim()}
                  >
                    <Shield className="w-4 h-4 mr-1.5" />
                    Sign Off &amp; Lock Case
                  </Button>
                  <Button
                    variant="premium"
                    size="md"
                    onClick={() => generatePdfMutation.mutate()}
                    isLoading={generatePdfMutation.isPending}
                  >
                    <Printer className="w-4 h-4 mr-1.5" />
                    Generate Certified Clinical Dossier
                  </Button>
                </div>
              </div>

              {/* Right: Clinical Architecture & Active Prescription Preview */}
              <div className="lg:col-span-5 card-3d rounded-[12px] p-5 space-y-4">
                <div className="flex items-center justify-between pb-2 border-b border-hairline">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-graphite-muted">
                    Clinical Dossier Architecture
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-cardinal text-white shadow-subtle">
                    Certified Standard
                  </span>
                </div>

                <ul className="space-y-2 text-xs text-graphite">
                  {[
                    ['Quick Summary (Pages 1–2)', 'Doctor Consultation Impression, Grade A–F, Active-Ingredient Rx & Red-Flag Care Plan'],
                    ['Detailed Chapter I (Page 3)', 'Complete Anamnesis, Medication Active Ingredients, Clinical Telemetry & Report Points'],
                    ['Detailed Chapter II (Page 4)', 'Multimodal Imaging Diagnostics, Multi-Scale XAI Gallery & Calibrated Probabilities'],
                    ['Detailed Chapter III (Page 5)', 'Quantitative Laboratory Audit, Attending Physician Synthesis & Differential Matrix'],
                    ['Detailed Chapter IV (Page 6+)', 'Full Rx + Active Ingredients Schedule, Safety Cross-Check & MD Sign-Off Seal'],
                  ].map(([pg, desc]) => (
                    <li key={pg} className="p-2.5 bg-white/95 rounded-[8px] border border-hairline shadow-subtle">
                      <span className="font-bold text-cardinal">{pg}:</span> <span>{desc}</span>
                    </li>
                  ))}
                </ul>

                <div className="p-3 bg-white/95 rounded-[8px] border border-hairline text-xs space-y-1">
                  <span className="text-[10px] font-bold uppercase text-graphite-muted block">
                    Adopted Case Medications ({medicines.length})
                  </span>
                  {medicines.length > 0 ? (
                    <ul className="space-y-1 text-[11px]">
                      {medicines.map((m: any) => (
                        <li key={m.id}>
                          <b>{m.drug_name}</b> {m.dose} ({m.frequency})
                          {m.active_ingredients && (
                            <span className="block text-[10px] text-emerald-800 font-semibold">
                              Ingredients: {m.active_ingredients}
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[11px] text-graphite-muted">Adopt AI Rx in Step 4/5 or add medicines in Step 1.</p>
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button variant="outline" size="md" onClick={() => goToStage('summary')}>
              <ChevronLeft className="w-4 h-4 mr-1" />
              Back: Executive Brief &amp; Summary
            </Button>
          </div>
        </div>
      )}
    </DoctorLayout>
  );
};
