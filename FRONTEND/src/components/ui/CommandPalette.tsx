import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  Building2,
  Eye,
  Inbox,
  LayoutDashboard,
  Search,
  ScrollText,
  Send,
  ShieldCheck,
  Sparkles,
  UserCheck,
  UserPlus,
  Users,
  X,
} from 'lucide-react';

export interface CommandItem {
  id: string;
  label: string;
  subtitle: string;
  path: string;
  group: 'Navigation' | 'Quick Action';
  icon: React.ComponentType<{ className?: string }>;
  keywords?: string;
}

const DOCTOR_COMMANDS: CommandItem[] = [
  {
    id: 'doc-dash',
    label: 'Physician Dashboard',
    subtitle: 'Clinical overview, review queue & triage alerts',
    path: '/doctor/dashboard',
    group: 'Navigation',
    icon: LayoutDashboard,
    keywords: 'home overview metrics',
  },
  {
    id: 'doc-patients',
    label: 'Patients Registry',
    subtitle: 'Search all patient profiles and diagnostic dossiers',
    path: '/doctor/patients',
    group: 'Navigation',
    icon: Users,
    keywords: 'list cases mrn',
  },
  {
    id: 'doc-new',
    label: 'Register New Patient',
    subtitle: 'Start 7-stage multimodal intake, scans, OCR & MedGemma synthesis',
    path: '/doctor/new-patient',
    group: 'Quick Action',
    icon: UserPlus,
    keywords: 'create intake add',
  },
  {
    id: 'doc-urgent',
    label: 'Urgent Triage Cases',
    subtitle: 'Filter patients flagged URGENT by clinical safety engine',
    path: '/doctor/patients?triage=URGENT',
    group: 'Quick Action',
    icon: Activity,
    keywords: 'critical alert priority',
  },
  {
    id: 'doc-msgs',
    label: 'Messages & Directives',
    subtitle: 'Admin notices, replies & institutional inquiries',
    path: '/doctor/messages',
    group: 'Navigation',
    icon: Inbox,
    keywords: 'inbox notifications',
  },
];

const ADMIN_COMMANDS: CommandItem[] = [
  {
    id: 'adm-overview',
    label: 'System Overview',
    subtitle: 'Hardware telemetry, Ollama LLM health & volume analytics',
    path: '/admin/overview',
    group: 'Navigation',
    icon: LayoutDashboard,
    keywords: 'dashboard metrics cpu gpu',
  },
  {
    id: 'adm-apps',
    label: 'Doctor Applications Queue',
    subtitle: 'Inspect medical licenses, review & approve practitioners',
    path: '/admin/applications',
    group: 'Navigation',
    icon: UserCheck,
    keywords: 'pending approval credentials',
  },
  {
    id: 'adm-docs',
    label: 'Doctors Directory & Quotas',
    subtitle: 'Manage model scopes, daily case limits & credentials',
    path: '/admin/doctors',
    group: 'Navigation',
    icon: Users,
    keywords: 'practitioners permissions suspend',
  },
  {
    id: 'adm-patients',
    label: 'Patient Oversight',
    subtitle: 'Institution-wide anonymized clinical triage ledger',
    path: '/admin/patients',
    group: 'Navigation',
    icon: Eye,
    keywords: 'oversight records audit',
  },
  {
    id: 'adm-llm',
    label: 'MedGemma LLM Test Lab',
    subtitle: 'Stream benchmark prompts, probes & guardrail verification',
    path: '/admin/llm-test',
    group: 'Quick Action',
    icon: Sparkles,
    keywords: 'ollama test medgemma inference',
  },
  {
    id: 'adm-brand',
    label: 'Hospital & Report Branding',
    subtitle: 'Configure hospital letterhead, software tagline & PDF watermark',
    path: '/admin/hospital-settings',
    group: 'Quick Action',
    icon: Building2,
    keywords: 'logo pdf watermark settings',
  },
  {
    id: 'adm-activity',
    label: 'Activity Monitor',
    subtitle: 'Inspect chronological clinical & model execution traces',
    path: '/admin/activity',
    group: 'Navigation',
    icon: ScrollText,
    keywords: 'logs events history',
  },
  {
    id: 'adm-sec',
    label: 'Security Center',
    subtitle: 'Cryptographic hash chain integrity & auth event monitoring',
    path: '/admin/security',
    group: 'Navigation',
    icon: ShieldCheck,
    keywords: 'audit integrity tamper',
  },
  {
    id: 'adm-msg',
    label: 'Admin Messaging',
    subtitle: 'Broadcast directives and respond to physician inquiries',
    path: '/admin/messaging',
    group: 'Navigation',
    icon: Send,
    keywords: 'broadcast doctors message',
  },
];

interface CommandPaletteProps {
  role: 'doctor' | 'admin';
  isOpen: boolean;
  onClose: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({ role, isOpen, onClose }) => {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);

  const items = role === 'admin' ? ADMIN_COMMANDS : DOCTOR_COMMANDS;

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (it) =>
        it.label.toLowerCase().includes(q) ||
        it.subtitle.toLowerCase().includes(q) ||
        (it.keywords && it.keywords.toLowerCase().includes(q))
    );
  }, [items, query]);

  const showDoctorSearchOption = role === 'doctor' && query.trim().length > 0;
  const totalCount = filtered.length + (showDoctorSearchOption ? 1 : 0);

  useEffect(() => {
    if (isOpen) {
      setQuery('');
      setSelectedIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [isOpen]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  const executeSelection = (idx: number) => {
    if (idx < filtered.length) {
      navigate(filtered[idx].path);
      onClose();
      return;
    }
    if (showDoctorSearchOption) {
      navigate(`/doctor/patients?search=${encodeURIComponent(query.trim())}`);
      onClose();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
      return;
    }
    if (e.key === 'ArrowDown' && totalCount > 0) {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % totalCount);
      return;
    }
    if (e.key === 'ArrowUp' && totalCount > 0) {
      e.preventDefault();
      setSelectedIndex((prev) => (prev - 1 + totalCount) % totalCount);
      return;
    }
    if (e.key === 'Enter' && totalCount > 0) {
      e.preventDefault();
      executeSelection(selectedIndex);
    }
  };

  const modal = (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.16 }}
          onClick={onClose}
          className="fixed inset-0 z-[9998] bg-slate-950/35 backdrop-blur-sm flex items-start justify-center pt-[12vh] px-4"
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: -12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, y: -8 }}
            transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-xl glass-panel rounded-[16px] overflow-hidden shadow-[0_28px_70px_-14px_rgba(15,23,42,0.34)]"
          >
            {/* Input Bar */}
            <div className="flex items-center gap-3 px-4 py-3.5 border-b border-hairline bg-white/95">
              <Search className="w-4 h-4 text-cardinal shrink-0" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={
                  role === 'doctor'
                    ? 'Jump to any workspace view, quick action, or search patient MRN...'
                    : 'Jump to any governance center, LLM lab, or hospital settings...'
                }
                className="flex-1 bg-transparent text-sm text-graphite placeholder:text-graphite-subtle focus:outline-none"
              />
              <button
                type="button"
                onClick={onClose}
                className="p-1 rounded-md text-graphite-muted hover:text-graphite hover:bg-snow transition-colors"
                aria-label="Close command palette"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Results List */}
            <div className="max-h-[54vh] overflow-y-auto p-2 space-y-1 bg-snow/60">
              {filtered.map((item, idx) => {
                const Icon = item.icon;
                const active = selectedIndex === idx;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onMouseEnter={() => setSelectedIndex(idx)}
                    onClick={() => executeSelection(idx)}
                    className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-[10px] text-left transition-all ${
                      active
                        ? 'bg-porcelain border border-cardinal/30 shadow-[0_4px_14px_-4px_rgba(200,16,46,0.16)]'
                        : 'border border-transparent hover:bg-white/75'
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div
                        className={`w-8 h-8 rounded-[8px] flex items-center justify-center shrink-0 border ${
                          active
                            ? 'bg-blush text-cardinal border-red-200'
                            : 'bg-white text-graphite-muted border-hairline'
                        }`}
                      >
                        <Icon className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-bold text-graphite truncate flex items-center gap-2">
                          <span>{item.label}</span>
                          <span className="text-[9px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded-full bg-snow border border-hairline text-graphite-muted">
                            {item.group}
                          </span>
                        </div>
                        <div className="text-[11px] text-graphite-muted truncate">{item.subtitle}</div>
                      </div>
                    </div>
                    <ArrowRight
                      className={`w-3.5 h-3.5 shrink-0 transition-transform ${
                        active ? 'text-cardinal translate-x-0.5' : 'text-graphite-subtle'
                      }`}
                    />
                  </button>
                );
              })}

              {showDoctorSearchOption && (
                <button
                  type="button"
                  onMouseEnter={() => setSelectedIndex(filtered.length)}
                  onClick={() => executeSelection(filtered.length)}
                  className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-[10px] text-left transition-all ${
                    selectedIndex === filtered.length
                      ? 'bg-blush/60 border border-cardinal/35'
                      : 'border border-transparent hover:bg-white/80'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-[8px] bg-cardinal text-white flex items-center justify-center">
                      <Search className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="text-xs font-bold text-graphite">
                        Search Patients Registry for &ldquo;{query.trim()}&rdquo;
                      </div>
                      <div className="text-[11px] text-graphite-muted">
                        Matches patient full name or MRN identifier
                      </div>
                    </div>
                  </div>
                  <ArrowRight className="w-3.5 h-3.5 text-cardinal" />
                </button>
              )}

              {totalCount === 0 && (
                <div className="py-8 text-center text-xs text-graphite-muted">
                  No matching commands or pages.
                </div>
              )}
            </div>

            {/* Footer Hints */}
            <div className="px-4 py-2 border-t border-hairline bg-porcelain/90 flex items-center justify-between text-[10px] text-graphite-muted">
              <div className="flex items-center gap-3">
                <span className="inline-flex items-center gap-1">
                  <span className="kbd-chip">↑↓</span> Navigate
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="kbd-chip">↵</span> Open
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="kbd-chip">Esc</span> Close
                </span>
              </div>
              <span className="font-medium text-graphite-subtle">ClinicalLens Quick Navigator</span>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );

  if (typeof document === 'undefined') return modal;
  return createPortal(modal, document.body);
};
