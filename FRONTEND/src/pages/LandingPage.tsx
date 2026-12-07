import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  Brain,
  CheckCircle2,
  ClipboardCheck,
  FileSearch,
  FileText,
  Lock,
  MessageSquarePlus,
  Microscope,
  Pill,
  ShieldCheck,
  Sparkles,
  Stethoscope,
} from 'lucide-react';
import { ClinicalLogo } from '../components/ui/ClinicalLogo';
import { Ambient3DCanvas } from '../components/ui/Ambient3DCanvas';
import { PulseLine } from '../components/ui/PulseLine';
import { Button } from '../components/ui/Button';
import { Spatial3DCard } from '../components/ui/LuxuryPrimitives';
import { useAuth } from '../context/AuthContext';
import { apiClient } from '../api/client';

const CAPABILITIES = [
  {
    icon: Stethoscope,
    badge: 'DenseNet-121 • CheXpert',
    title: 'Thoracic Radiography + XAI',
    desc: 'Multi-label screening across 14 chest pathologies with per-finding Grad-CAM++, HiResCAM, LayerCAM, and interactive split comparisons.',
  },
  {
    icon: Brain,
    badge: '3D ResNet-18 • BraTS 2021',
    title: 'Volumetric Brain MRI Analysis',
    desc: '4-channel MRI volumetric inference with Axial, Coronal & Sagittal tri-planar saliency heatmaps and epistemic TTA uncertainty bounds.',
  },
  {
    icon: Microscope,
    badge: 'EfficientNet-B3 • HAM10000',
    title: 'Dermoscopy Lesion Triage',
    desc: '7-class dermatological lesion grading with anatomical bounding contours, entropy stability tiers, and split-view inspection.',
  },
  {
    icon: FileSearch,
    badge: 'CV-OCR + 35+ Biomarkers',
    title: 'Multi-File Lab & Report Parser',
    desc: 'Ingests PDFs, photographed lab slips, and DOCX notes with adaptive deskew/CLAHE OCR, range flags, and source report provenance.',
  },
  {
    icon: Pill,
    badge: 'INN Salts & Allergy Guardrail',
    title: 'Active-Ingredient Pharmacotherapy',
    desc: 'Resolves generic active ingredients and salt forms, cross-checking allergies, renal eGFR, potassium, LFTs, HR, and systolic BP.',
  },
  {
    icon: MessageSquarePlus,
    badge: 'Human-in-the-Loop Refinement',
    title: 'Doctor AI Review & Regenerate',
    desc: 'Clinicians review MedGemma consultation drafts, accept directly or submit targeted suggestions to regenerate updated clinical plans.',
  },
];

const PIPELINE_STEPS = [
  { num: '01', title: 'Patient Intake & Vitals', detail: 'Bedside vitals, NEWS2, BMI/MAP/Shock Index & documented allergies.' },
  { num: '02', title: 'Diagnostic Scans & Split View', detail: 'X-Ray, Brain MRI & Skin lesion scans with decoupled Original vs. Grad-CAM.' },
  { num: '03', title: 'Multi-File OCR & Labs', detail: 'Batch upload PDF/photo reports with source-level clinical entity tracing.' },
  { num: '04', title: 'MedGemma Consultation & Rx', detail: 'Attending-voice 7-section narrative, differential matrix & safety-checked Rx.' },
  { num: '05', title: 'Doctor Review & Refine', detail: 'Approve AI synthesis directly or issue change directives to regenerate.' },
  { num: '06', title: '2-Page Executive Brief', detail: 'Highlighted takeaways, scan verdicts, active drug ingredients & red flags.' },
  { num: '07', title: 'Certified Multi-Page PDF', detail: 'Hospital letterhead, QR seal, Grade A–F scale, watermark & MD sign-off.' },
];

const GRADE_SCALE = [
  { grade: 'A', label: 'Normal Priority', color: '#15803D', bg: '#ECFDF5' },
  { grade: 'B', label: 'Low Concern', color: '#0D9488', bg: '#F0FDFA' },
  { grade: 'C', label: 'Moderate', color: '#CA8A04', bg: '#FEFCE8' },
  { grade: 'D', label: 'Elevated', color: '#EA580C', bg: '#FFF7ED' },
  { grade: 'E', label: 'Urgent', color: '#DC2626', bg: '#FEF2F2' },
  { grade: 'F', label: 'Severe / Critical', color: '#881337', bg: '#FFE4E6' },
];

export const LandingPage: React.FC = () => {
  const { user } = useAuth();
  const [activePipelineIdx, setActivePipelineIdx] = useState<number>(4);

  const { data: branding } = useQuery({
    queryKey: ['public-branding'],
    queryFn: () => apiClient<any>('/api/branding'),
    retry: 0,
    staleTime: 60000,
  });

  const swName = branding?.software_name || 'ClinicalLens';
  const swTagline =
    branding?.software_tagline || 'Local Privacy-First Multimodal Clinical Decision-Support & XAI Engine';
  const hospitalName = branding?.hospital_name || 'ClinicalLens Multi-Specialty Medical Center';

  const portalPath = user?.role === 'admin' ? '/admin/overview' : '/doctor/dashboard';
  const portalLabel = user
    ? `Open ${user.role === 'admin' ? 'Admin' : 'Doctor'} Workspace`
    : 'Doctor Portal Sign In';

  return (
    <div className="min-h-screen clinical-aurora-bg relative flex flex-col overflow-x-hidden">
      <Ambient3DCanvas variant="clinical" />

      {/* Top Glass Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-hairline/80 bg-white/80 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 py-3 flex flex-wrap items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-2.5 group">
            <ClinicalLogo size="sm" mode="idle" showText={true} showStethoscope={true} subtitle={swTagline} />
          </Link>

          <nav className="hidden md:flex items-center gap-6 text-xs font-semibold text-graphite-muted">
            <a href="#capabilities" className="hover:text-cardinal transition-colors">
              Capabilities
            </a>
            <a href="#workflow" className="hover:text-cardinal transition-colors">
              7-Stage Pipeline
            </a>
            <a href="#governance" className="hover:text-cardinal transition-colors">
              Clinical Safety &amp; Grading
            </a>
            <Link to="/application-status" className="hover:text-cardinal transition-colors">
              Application Status
            </Link>
          </nav>

          <div className="flex items-center gap-2.5">
            <Link to="/admin/login">
              <Button variant="outline" size="sm">
                <Lock className="w-3.5 h-3.5 mr-1.5 text-cardinal" />
                Admin Console
              </Button>
            </Link>
            <Link to={user ? portalPath : '/login'}>
              <Button variant="premium" size="sm">
                <span>{portalLabel}</span>
                <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="relative z-10 flex-1">
        {/* Hero Section */}
        <section className="max-w-7xl mx-auto px-5 sm:px-8 pt-10 pb-14 lg:pt-16 lg:pb-20">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.55 }}
              className="lg:col-span-7 space-y-6"
            >
              <div className="inline-flex flex-wrap items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/95 border border-cardinal/20 shadow-subtle text-[11px] font-semibold text-graphite">
                <span className="w-2 h-2 rounded-full bg-[#1F7A5C] animate-pulse" />
                <span>100% On-Premise Architecture</span>
                <span className="text-hairline">•</span>
                <span className="text-cardinal">{hospitalName}</span>
              </div>

              <div className="space-y-3">
                <h1 className="text-3xl sm:text-5xl font-heading font-bold text-graphite tracking-tight leading-[1.08]">
                  Precision Multimodal AI,{' '}
                  <span className="bg-gradient-to-r from-[#9F0821] via-[#C8102E] to-[#E11D48] bg-clip-text text-transparent">
                    Built for Attending Physicians.
                  </span>
                </h1>
                <div className="max-w-xs">
                  <PulseLine />
                </div>
                <p className="text-sm sm:text-base text-graphite-muted leading-relaxed max-w-[64ch]">
                  {swName} fuses Chest X-Ray, volumetric Brain MRI, Dermoscopy, CV-OCR lab telemetry, and local{' '}
                  <strong className="text-graphite">MedGemma</strong> synthesis with{' '}
                  <strong className="text-graphite">Doctor-in-the-Loop Regeneration</strong>, generic{' '}
                  <strong className="text-graphite">Active-Ingredient Safety Audits</strong>, and certified{' '}
                  <strong className="text-graphite">2-Page Quick Summary + 6+ Page Dossier PDFs</strong>.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link to={user ? portalPath : '/login'}>
                  <Button variant="premium" size="lg">
                    <Stethoscope className="w-4 h-4 mr-2" />
                    <span>{user ? portalLabel : 'Doctor Sign In'}</span>
                    <ArrowRight className="w-4 h-4 ml-2" />
                  </Button>
                </Link>
                <Link to="/register">
                  <Button variant="outline" size="lg">
                    Apply as Physician
                  </Button>
                </Link>
                <Link to="/admin/login">
                  <Button variant="ghost" size="lg">
                    <ShieldCheck className="w-4 h-4 mr-1.5 text-cardinal" />
                    Administrator Sign In
                  </Button>
                </Link>
              </div>

              {/* Hero Verification Chips */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-3">
                {[
                  { title: 'Zero Cloud PHI', sub: 'All weights & DB local', Icon: ShieldCheck },
                  { title: 'Multi-Scale XAI', sub: 'Grad-CAM++ / LayerCAM', Icon: Activity },
                  { title: 'Doctor Review Step', sub: 'Suggest & Regenerate AI', Icon: MessageSquarePlus },
                  { title: 'Certified PDF', sub: '2p Quick + 6p+ Dossier', Icon: FileText },
                ].map(({ title, sub, Icon }, idx) => (
                  <motion.div
                    key={title}
                    initial={{ opacity: 0, y: 14, rotateX: 8 }}
                    animate={{ opacity: 1, y: 0, rotateX: 0 }}
                    transition={{ delay: 0.12 + idx * 0.06, duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
                  >
                    <Spatial3DCard maxTilt={7} innerClassName="!rounded-[14px] p-3">
                      <div className="flex items-center gap-1.5 mb-1">
                        <span className="w-5 h-5 rounded-[6px] bg-blush border border-red-200/70 text-cardinal flex items-center justify-center shrink-0">
                          <Icon className="w-3 h-3" />
                        </span>
                        <span className="text-xs font-bold text-graphite truncate">{title}</span>
                      </div>
                      <span className="block text-[10px] text-graphite-muted leading-tight">{sub}</span>
                    </Spatial3DCard>
                  </motion.div>
                ))}
              </div>
            </motion.div>

            {/* Right Interactive 3D Heart + Stethoscope Showcase Medallion (Porcelain-White 3D Card) */}
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              transition={{ duration: 0.65, delay: 0.1 }}
              className="lg:col-span-5"
            >
              <Spatial3DCard
                maxTilt={5.5}
                ambientFloat={true}
                accentColor="cardinal"
                innerClassName="!rounded-[26px] p-7 sm:p-8 !bg-gradient-to-br !from-white !via-[#FFFFFF] !to-[#FFF7F8]"
              >
                <div className="relative flex flex-col justify-between h-full">
                  <div className="flex items-center justify-between text-[11px] text-graphite-muted border-b border-hairline/80 pb-3">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-graphite">
                      <span className="w-5 h-5 rounded-full bg-blush border border-red-200/80 flex items-center justify-center">
                        <Activity className="w-3 h-3 text-cardinal" />
                      </span>
                      Interactive 3D Cardiac &amp; Auscultation Core
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[#15803D] text-[10px] font-bold shadow-subtle">
                      LIVE WEBGL PBR
                    </span>
                  </div>

                  <div className="py-6 flex flex-col items-center justify-center">
                    <div
                      className="relative flex items-center justify-center p-5 rounded-full bg-gradient-to-b from-white via-[#FFFDFE] to-[#FFF3F5] border border-red-100/90 shadow-[inset_0_2px_10px_rgba(255,255,255,1),0_20px_44px_-14px_rgba(200,16,46,0.18),0_4px_12px_rgba(15,23,42,0.05)]"
                      style={{ transform: 'translateZ(26px)' }}
                    >
                      {/* Animated concentric crystalline halos */}
                      <motion.div
                        aria-hidden="true"
                        animate={{ rotate: 360 }}
                        transition={{ duration: 28, repeat: Infinity, ease: 'linear' }}
                        className="pointer-events-none absolute -inset-3 rounded-full border border-dashed border-cardinal/20"
                      />
                      <motion.div
                        aria-hidden="true"
                        animate={{ rotate: -360 }}
                        transition={{ duration: 38, repeat: Infinity, ease: 'linear' }}
                        className="pointer-events-none absolute -inset-6 rounded-full border border-slate-300/45"
                      />
                      <ClinicalLogo size="hero" mode="loop" showText={false} showStethoscope={true} />
                    </div>
                    <p className="text-[11px] text-graphite-muted mt-5 text-center max-w-[36ch] leading-relaxed">
                      Move cursor over the porcelain medallion to inspect the sculpted ruby myocardium &amp; auscultating surgical-steel 3D stethoscope.
                    </p>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 pt-3 border-t border-hairline/80 text-[11px]">
                    <div className="rounded-[12px] bg-white/95 border border-hairline p-2.5 shadow-[0_8px_18px_-8px_rgba(15,23,42,0.07)] transition-transform duration-200 hover:-translate-y-0.5">
                      <span className="text-graphite-muted block text-[10px]">Pharmacotherapy Engine</span>
                      <span className="font-bold text-[#15803D]">INN Active Ingredients ✓</span>
                    </div>
                    <div className="rounded-[12px] bg-white/95 border border-hairline p-2.5 shadow-[0_8px_18px_-8px_rgba(15,23,42,0.07)] transition-transform duration-200 hover:-translate-y-0.5">
                      <span className="text-graphite-muted block text-[10px]">Clinical Safety Audit</span>
                      <span className="font-bold text-[#B45309]">NEWS2 + Allergy/eGFR</span>
                    </div>
                  </div>
                </div>
              </Spatial3DCard>
            </motion.div>
          </div>
        </section>

        {/* Diagnostic Capabilities Section */}
        <section id="capabilities" className="max-w-7xl mx-auto px-5 sm:px-8 py-12">
          <div className="flex flex-wrap items-end justify-between gap-4 mb-7">
            <div>
              <span className="text-[11px] font-bold uppercase tracking-wider text-cardinal block">
                Multimodal Intelligence Suite
              </span>
              <h2 className="text-2xl sm:text-3xl font-heading font-bold text-graphite mt-1">
                Every Modality, Explainable &amp; Clinician-Controlled
              </h2>
            </div>
            <span className="text-xs text-graphite-muted">
              Hover cards for spatial elevation • Zero external API transmission
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {CAPABILITIES.map((cap, idx) => {
              const Icon = cap.icon;
              return (
                <motion.div
                  key={cap.title}
                  initial={{ opacity: 0, y: 18, rotateX: 6 }}
                  whileInView={{ opacity: 1, y: 0, rotateX: 0 }}
                  viewport={{ once: true, margin: '-40px' }}
                  transition={{ delay: idx * 0.05, duration: 0.48, ease: [0.16, 1, 0.3, 1] }}
                >
                  <Spatial3DCard maxTilt={6} innerClassName="!rounded-[16px] p-5 space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <div className="w-10 h-10 rounded-[11px] bg-blush border border-cardinal/20 flex items-center justify-center text-cardinal shadow-[0_6px_14px_-6px_rgba(200,16,46,0.25)]">
                        <Icon className="w-5 h-5" />
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full bg-snow border border-hairline text-[10px] font-semibold text-graphite-muted">
                        {cap.badge}
                      </span>
                    </div>
                    <h3 className="text-base font-bold font-heading text-graphite">{cap.title}</h3>
                    <p className="text-xs text-graphite-muted leading-relaxed">{cap.desc}</p>
                  </Spatial3DCard>
                </motion.div>
              );
            })}
          </div>
        </section>

        {/* Unbroken 7-Stage Pipeline Section */}
        <section id="workflow" className="max-w-7xl mx-auto px-5 sm:px-8 py-12">
          <div className="bg-white/95 backdrop-blur-xl border border-white ring-1 ring-slate-200/80 shadow-[0_24px_56px_-18px_rgba(15,23,42,0.08)] rounded-[22px] p-6 sm:p-8 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-hairline">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-cardinal block">
                  Linear Physician Workflow
                </span>
                <h2 className="text-2xl font-heading font-bold text-graphite mt-1">
                  7 Unbroken Clinical Stages — Including AI Review &amp; Regeneration
                </h2>
              </div>
              <Link to="/login">
                <Button variant="premium" size="sm">
                  <Sparkles className="w-3.5 h-3.5 mr-1.5" />
                  Launch Clinical Workspace
                </Button>
              </Link>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {PIPELINE_STEPS.map((st, idx) => {
                const isSelected = activePipelineIdx === idx;
                return (
                  <Spatial3DCard
                    key={st.num}
                    maxTilt={6}
                    onMouseEnter={() => setActivePipelineIdx(idx)}
                    innerClassName={`!rounded-[15px] ${
                      isSelected
                        ? '!bg-gradient-to-br !from-[#FFF5F6] !via-white !to-white !ring-cardinal/40'
                        : '!bg-white'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setActivePipelineIdx(idx)}
                      className="relative w-full h-full text-left p-4 rounded-[15px] focus:outline-none focus-visible:ring-2 focus-visible:ring-cardinal/50"
                    >
                      {isSelected && (
                        <motion.span
                          layoutId="landing-stage-active-bar"
                          transition={{ type: 'spring', stiffness: 400, damping: 32 }}
                          className="absolute top-0 inset-x-4 h-[2.5px] rounded-b-full bg-cardinal"
                        />
                      )}
                      <div className="flex items-center justify-between mb-2">
                        <span
                          className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border transition-colors ${
                            isSelected || st.num === '05'
                              ? 'bg-cardinal text-white border-cardinal'
                              : 'bg-snow text-graphite border-hairline'
                          }`}
                        >
                          Stage {st.num}
                        </span>
                        {st.num === '05' && (
                          <span className="text-[10px] font-bold text-cardinal uppercase">Interactive Loop</span>
                        )}
                      </div>
                      <h3 className="text-xs font-bold text-graphite">{st.title}</h3>
                      <p className="text-[11px] text-graphite-muted mt-1 leading-relaxed">{st.detail}</p>
                    </button>
                  </Spatial3DCard>
                );
              })}
            </div>
          </div>
        </section>

        {/* Clinical Grading & Governance Strip */}
        <section id="governance" className="max-w-7xl mx-auto px-5 sm:px-8 py-12">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '-40px' }}
              transition={{ duration: 0.48 }}
              className="lg:col-span-7"
            >
              <Spatial3DCard maxTilt={4} innerClassName="!rounded-[20px] p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-[11px] font-bold uppercase tracking-wider text-cardinal block">
                      Color-Coded Acuity Spectrum
                    </span>
                    <h3 className="text-lg font-heading font-bold text-graphite mt-0.5">
                      A–F Clinical Priority Scale Across Dashboard &amp; PDF
                    </h3>
                  </div>
                  <div className="w-9 h-9 rounded-[10px] bg-blush border border-red-200/70 flex items-center justify-center">
                    <FileText className="w-4 h-4 text-cardinal" />
                  </div>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-6 gap-2.5">
                  {GRADE_SCALE.map((g) => (
                    <div
                      key={g.grade}
                      className="rounded-[10px] p-2.5 text-center border transition-all duration-200 hover:-translate-y-1 hover:shadow-md"
                      style={{ backgroundColor: g.bg, borderColor: g.color, color: g.color }}
                    >
                      <span className="block text-sm font-black">GRADE {g.grade}</span>
                      <span className="block text-[9.5px] font-semibold mt-0.5">{g.label}</span>
                    </div>
                  ))}
                </div>
                <p className="text-xs text-graphite-muted leading-relaxed">
                  Every PDF opens with a <strong className="text-graphite">2-Page Executive Quick Summary</strong> (doctor
                  consultation note, graded risk banner, scan verdicts, active ingredient Rx, and red-flag precautions),
                  followed by Pages 3+ of full specialist imaging, labs, differentials, and certified MD sign-off.
                </p>
              </Spatial3DCard>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 16 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '-40px' }}
              transition={{ duration: 0.48, delay: 0.08 }}
              className="lg:col-span-5"
            >
              <Spatial3DCard
                maxTilt={5}
                ambientFloat={true}
                accentColor="teal"
                innerClassName="!rounded-[20px] p-6 space-y-4"
              >
                <div className="flex items-center justify-between gap-2 pb-2 border-b border-hairline/80">
                  <div className="inline-flex items-center gap-2 text-[#15803D] text-xs font-bold uppercase tracking-wider">
                    <span className="w-7 h-7 rounded-[8px] bg-emerald-50 border border-emerald-200 flex items-center justify-center">
                      <ClipboardCheck className="w-4 h-4 text-[#15803D]" />
                    </span>
                    <span>Institutional Verification &amp; Audit</span>
                  </div>
                  <span className="px-2 py-0.5 rounded-full bg-blush border border-red-200/70 text-[10px] font-bold text-cardinal">
                    SHA-256 SEALED
                  </span>
                </div>
                <ul className="space-y-2.5 text-xs text-graphite-muted">
                  <li className="flex items-start gap-2.5">
                    <CheckCircle2 className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />
                    <span>Tamper-evident <strong className="text-graphite">SHA-256 hash-chained audit logs</strong> for logins, AI edits, and report exports.</span>
                  </li>
                  <li className="flex items-start gap-2.5">
                    <CheckCircle2 className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />
                    <span>Admin portal controls custom hospital letterhead, emblem, tagline, and PDF watermark opacity.</span>
                  </li>
                  <li className="flex items-start gap-2.5">
                    <CheckCircle2 className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />
                    <span>Deterministic NEWS2 + drug-allergy/eGFR cross-checks override unsafe AI drug proposals.</span>
                  </li>
                </ul>
                <div className="pt-2 flex flex-wrap gap-2.5">
                  <Link to="/login">
                    <Button variant="premium" size="sm">
                      Doctor Sign In
                    </Button>
                  </Link>
                  <Link to="/admin/login">
                    <Button variant="outline" size="sm">
                      Admin Sign In
                    </Button>
                  </Link>
                </div>
              </Spatial3DCard>
            </motion.div>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-hairline bg-white/75 backdrop-blur-sm py-5 px-5 sm:px-8">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3 text-xs text-graphite-muted">
          <span>
            <strong className="text-graphite">{swName}</strong> • {hospitalName} • 100% On-Premise Clinical Decision-Support
          </span>
          <div className="flex flex-wrap items-center gap-4 font-medium">
            <Link to="/login" className="hover:text-cardinal">
              Doctor Portal
            </Link>
            <Link to="/admin/login" className="hover:text-cardinal">
              Admin Portal
            </Link>
            <Link to="/register" className="hover:text-cardinal">
              Doctor Registration
            </Link>
            <Link to="/application-status" className="hover:text-cardinal">
              Application Status
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
};
