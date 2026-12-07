import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Building2, CheckCircle2, Image as ImageIcon, RotateCcw, Save, ShieldCheck, Sliders, Sparkles, UploadCloud } from 'lucide-react';
import { AdminLayout } from '../../components/layout/AdminLayout';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { LuxurySkeletonGrid, Spatial3DCard } from '../../components/ui/LuxuryPrimitives';
import { apiClient } from '../../api/client';

export const HospitalSettings: React.FC = () => {
  const queryClient = useQueryClient();

  const { data: settings, isLoading } = useQuery({
    queryKey: ['admin-hospital-settings'],
    queryFn: () => apiClient<any>('/api/admin/hospital-settings'),
  });

  const [form, setForm] = useState({
    hospital_name: 'ClinicalLens Multi-Specialty Medical Center',
    hospital_address: '100 Clinical Innovation Way, Health District',
    hospital_phone: '+1 (800) 555-0199',
    hospital_email: 'clinical-board@clinicallens.local',
    hospital_website: 'https://clinicallens.local',
    accreditation_id: 'NABH / ISO-13485 CERTIFIED UNIT',
    department_name: 'Department of Multimodal Diagnostics & Precision Medicine',
    software_name: 'ClinicalLens AI',
    software_tagline: 'Local Privacy-First Multimodal Clinical Decision-Support & XAI Engine',
    watermark_text: 'ClinicalLens AI • Confidential Medical Record',
    watermark_opacity: 0.06,
    watermark_enabled: true,
    verified_by_name: 'Chief Medical Quality & Diagnostics Board',
    verified_by_title: 'Automated XAI-UQ & Clinical Safety Audit Authority',
  });

  useEffect(() => {
    if (settings) {
      setForm({
        hospital_name: settings.hospital_name || '',
        hospital_address: settings.hospital_address || '',
        hospital_phone: settings.hospital_phone || '',
        hospital_email: settings.hospital_email || '',
        hospital_website: settings.hospital_website || '',
        accreditation_id: settings.accreditation_id || '',
        department_name: settings.department_name || '',
        software_name: settings.software_name || 'ClinicalLens AI',
        software_tagline: settings.software_tagline || '',
        watermark_text: settings.watermark_text || '',
        watermark_opacity: Number(settings.watermark_opacity ?? 0.06),
        watermark_enabled: Boolean(settings.watermark_enabled ?? true),
        verified_by_name: settings.verified_by_name || '',
        verified_by_title: settings.verified_by_title || '',
      });
    }
  }, [settings]);

  const saveMutation = useMutation({
    mutationFn: () =>
      apiClient<any>('/api/admin/hospital-settings', {
        method: 'PUT',
        body: JSON.stringify(form),
      }),
    onSuccess: () => {
      toast.success('Hospital letterhead, software brand & PDF watermark saved');
      queryClient.invalidateQueries({ queryKey: ['admin-hospital-settings'] });
    },
    onError: (err: any) => toast.error(err.message || 'Failed to save settings'),
  });

  const uploadLogoMutation = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      return apiClient<any>('/api/admin/hospital-settings/logo', {
        method: 'POST',
        body: fd,
      });
    },
    onSuccess: () => {
      toast.success('Hospital emblem / logo updated for all PDF reports');
      queryClient.invalidateQueries({ queryKey: ['admin-hospital-settings'] });
    },
    onError: (err: any) => toast.error(err.message || 'Logo upload failed'),
  });

  const resetLogoMutation = useMutation({
    mutationFn: () =>
      apiClient<any>('/api/admin/hospital-settings/logo', { method: 'DELETE' }),
    onSuccess: () => {
      toast.success('Restored default ClinicalLens ruby-heart emblem');
      queryClient.invalidateQueries({ queryKey: ['admin-hospital-settings'] });
    },
    onError: (err: any) => toast.error(err.message || 'Reset failed'),
  });

  const opacityPct = Math.round(form.watermark_opacity * 100);

  return (
    <AdminLayout
      title="Hospital Branding, Software Identity & PDF Watermark"
      subtitle="Configure the institutional letterhead, software name & tagline, verification authority, and adjustable full-page watermark embedded across every clinical report."
      actions={
        <Button variant="premium" size="md" onClick={() => saveMutation.mutate()} isLoading={saveMutation.isPending}>
          <Save className="w-4 h-4 mr-1.5" />
          Save Branding & Watermark
        </Button>
      }
    >
      {isLoading ? (
        <LuxurySkeletonGrid count={3} columns="grid-cols-1 lg:grid-cols-2" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Form Columns */}
          <div className="lg:col-span-7 space-y-6">
            {/* Hospital / Institution Identity */}
            <div className="glass-panel rounded-[16px] p-6 space-y-4">
              <div className="flex items-center gap-2 pb-3 border-b border-hairline">
                <Building2 className="w-4 h-4 text-cardinal" />
                <h2 className="text-sm font-bold text-graphite">Hospital & Facility Letterhead</h2>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Hospital / Clinic Name"
                  value={form.hospital_name}
                  onChange={(e) => setForm({ ...form, hospital_name: e.target.value })}
                  placeholder="e.g. Apollo Precision Diagnostics"
                />
                <Input
                  label="Department / Wing"
                  value={form.department_name}
                  onChange={(e) => setForm({ ...form, department_name: e.target.value })}
                />
                <Input
                  label="Accreditation / License ID"
                  value={form.accreditation_id}
                  onChange={(e) => setForm({ ...form, accreditation_id: e.target.value })}
                  placeholder="e.g. NABH / JCI / ISO-13485"
                />
                <Input
                  label="Phone Number"
                  value={form.hospital_phone}
                  onChange={(e) => setForm({ ...form, hospital_phone: e.target.value })}
                />
                <Input
                  label="Official Email"
                  value={form.hospital_email}
                  onChange={(e) => setForm({ ...form, hospital_email: e.target.value })}
                />
                <Input
                  label="Website"
                  value={form.hospital_website}
                  onChange={(e) => setForm({ ...form, hospital_website: e.target.value })}
                />
              </div>

              <Input
                label="Full Institutional Address"
                value={form.hospital_address}
                onChange={(e) => setForm({ ...form, hospital_address: e.target.value })}
              />
            </div>

            {/* Software Brand & Verification Authority */}
            <div className="glass-panel rounded-[16px] p-6 space-y-4">
              <div className="flex items-center gap-2 pb-3 border-b border-hairline">
                <Sparkles className="w-4 h-4 text-cardinal" />
                <h2 className="text-sm font-bold text-graphite">Software Identity & Verification Authority</h2>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Software Name"
                  value={form.software_name}
                  onChange={(e) => setForm({ ...form, software_name: e.target.value })}
                />
                <Input
                  label="Software Tagline"
                  value={form.software_tagline}
                  onChange={(e) => setForm({ ...form, software_tagline: e.target.value })}
                />
                <Input
                  label="Verified By Authority / Board"
                  value={form.verified_by_name}
                  onChange={(e) => setForm({ ...form, verified_by_name: e.target.value })}
                />
                <Input
                  label="Verification Seal Subtitle"
                  value={form.verified_by_title}
                  onChange={(e) => setForm({ ...form, verified_by_title: e.target.value })}
                />
              </div>
            </div>

            {/* Logo Upload & Full-Page Watermark Controls */}
            <div className="glass-panel rounded-[16px] p-6 space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-hairline">
                <div className="flex items-center gap-2">
                  <Sliders className="w-4 h-4 text-cardinal" />
                  <h2 className="text-sm font-bold text-graphite">Logo & Full-Page PDF Watermark</h2>
                </div>
                <label className="flex items-center gap-2 text-xs font-semibold text-graphite cursor-pointer">
                  <input
                    type="checkbox"
                    checked={form.watermark_enabled}
                    onChange={(e) => setForm({ ...form, watermark_enabled: e.target.checked })}
                    className="rounded accent-cardinal"
                  />
                  <span>Enable Watermark</span>
                </label>
              </div>

              {/* Logo Upload Row */}
              <div className="flex flex-wrap items-center gap-4 p-4 rounded-[10px] bg-snow border border-hairline">
                <div className="w-16 h-16 rounded-[10px] bg-white border border-hairline flex items-center justify-center overflow-hidden p-1.5 shrink-0">
                  {settings?.logo_url ? (
                    <img src={settings.logo_url} alt="Hospital Emblem" className="w-full h-full object-contain" />
                  ) : (
                    <ImageIcon className="w-6 h-6 text-graphite-muted" />
                  )}
                </div>
                <div className="flex-1 min-w-[200px] space-y-2">
                  <span className="text-xs font-bold text-graphite block">
                    {settings?.has_custom_logo ? 'Custom Institutional Logo Active' : 'Default ClinicalLens Heart Emblem Active'}
                  </span>
                  <div className="flex flex-wrap gap-2">
                    <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[6px] bg-cardinal text-white text-xs font-semibold cursor-pointer hover:opacity-90">
                      <UploadCloud className="w-3.5 h-3.5" />
                      <span>Upload Logo PNG/JPG</span>
                      <input
                        type="file"
                        accept=".png,.jpg,.jpeg,.webp"
                        className="hidden"
                        onChange={(e) => {
                          if (e.target.files?.[0]) uploadLogoMutation.mutate(e.target.files[0]);
                        }}
                      />
                    </label>
                    {settings?.has_custom_logo && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => resetLogoMutation.mutate()}
                        isLoading={resetLogoMutation.isPending}
                      >
                        <RotateCcw className="w-3.5 h-3.5 mr-1" />
                        Reset Emblem
                      </Button>
                    )}
                  </div>
                </div>
              </div>

              <Input
                label="Watermark Diagonal Text"
                value={form.watermark_text}
                onChange={(e) => setForm({ ...form, watermark_text: e.target.value })}
                placeholder="e.g. ClinicalLens AI • Hospital Name"
              />

              {/* Opacity Slider */}
              <div className="space-y-2 pt-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-graphite">Watermark Opacity (Default Low Subtlety)</span>
                  <span className="px-2 py-0.5 rounded bg-blush text-cardinal font-mono font-bold">{opacityPct}%</span>
                </div>
                <input
                  type="range"
                  min={2}
                  max={35}
                  step={1}
                  value={opacityPct}
                  onChange={(e) => setForm({ ...form, watermark_opacity: Number(e.target.value) / 100 })}
                  className="w-full accent-cardinal cursor-pointer"
                />
                <div className="flex flex-wrap justify-between gap-2 text-[10px] text-graphite-muted">
                  <span>2% (Ultra Faint)</span>
                  <div className="flex gap-1.5">
                    {[
                      { label: '4% Faint', val: 0.04 },
                      { label: '6% Default', val: 0.06 },
                      { label: '12% Visible', val: 0.12 },
                      { label: '22% Bold', val: 0.22 },
                    ].map((preset) => (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() => setForm({ ...form, watermark_opacity: preset.val })}
                        className={`px-2.5 py-1 text-[10px] ${
                          Math.abs(form.watermark_opacity - preset.val) < 0.015
                            ? 'pill-btn-active'
                            : 'pill-btn'
                        }`}
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>
                  <span>35% (Max)</span>
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Live Report & Watermark Sheet Preview (Porcelain 3D Tilt) */}
          <div className="lg:col-span-5 sticky top-20">
            <Spatial3DCard maxTilt={4} innerClassName="!rounded-[18px] p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-graphite">
                  Live PDF Page &amp; Watermark Preview
                </span>
                <span className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                  <ShieldCheck className="w-3 h-3" />
                  Synced Live
                </span>
              </div>

              {/* Letterhead + Full-Page Diagonal Watermark Simulation */}
              <div className="relative bg-white border border-slate-300/90 rounded-[10px] shadow-[0_24px_48px_-14px_rgba(15,23,42,0.22)] aspect-[8.5/11] p-5 overflow-hidden flex flex-col justify-between transition-transform duration-300 hover:-translate-y-0.5">
                {/* Full-Page Centered Logo + Diagonal Watermark */}
                {form.watermark_enabled && (
                  <div
                    className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none select-none overflow-hidden"
                    style={{ opacity: form.watermark_opacity }}
                  >
                    <div className="-rotate-[32deg] flex flex-col items-center justify-center text-center gap-2">
                      {settings?.logo_url && (
                        <img src={settings.logo_url} alt="Watermark emblem" className="w-40 h-40 object-contain" />
                      )}
                      <span className="text-2xl font-black tracking-widest uppercase text-slate-900">
                        {form.software_name || 'ClinicalLens AI'}
                      </span>
                      <span className="text-sm font-bold tracking-wide uppercase text-cardinal">
                        {form.hospital_name}
                      </span>
                      <span className="text-[11px] font-semibold tracking-wider text-slate-700">
                        {form.watermark_text}
                      </span>
                    </div>
                  </div>
                )}

                {/* Top Hospital Header Simulation */}
                <div className="relative z-10 space-y-3">
                  <div className="flex items-start justify-between gap-2 pb-2.5 border-b-2 border-cardinal">
                    <div className="flex items-center gap-2.5">
                      {settings?.logo_url && (
                        <img src={settings.logo_url} alt="Header Logo" className="w-9 h-9 object-contain shrink-0" />
                      )}
                      <div>
                        <p className="text-xs font-black text-slate-900 leading-tight">
                          {form.hospital_name || 'Hospital Name'}
                        </p>
                        <p className="text-[9px] text-slate-600">{form.department_name}</p>
                        <p className="text-[8px] text-slate-500">
                          {form.hospital_address} • {form.hospital_phone}
                        </p>
                      </div>
                    </div>
                    <div className="text-right shrink-0">
                      <span className="inline-block px-1.5 py-0.5 rounded bg-blush text-cardinal border border-cardinal/25 text-[8px] font-bold">
                        {form.software_name}
                      </span>
                      <p className="text-[7px] text-slate-500 mt-0.5 max-w-[120px] truncate">{form.software_tagline}</p>
                      <p className="text-[7px] font-bold text-emerald-700 mt-0.5">{form.accreditation_id}</p>
                    </div>
                  </div>

                  {/* A-F Grade Strip Preview */}
                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-[8px] font-bold text-slate-600 uppercase">
                      <span>Clinical Acuity Grade Scale</span>
                      <span className="text-emerald-700">VERIFIED ✓</span>
                    </div>
                    <div className="grid grid-cols-6 gap-1 text-center text-[9px] font-black text-white">
                      {[
                        ['A', '#15803D'],
                        ['B', '#0D9488'],
                        ['C', '#CA8A04'],
                        ['D', '#EA580C'],
                        ['E', '#DC2626'],
                        ['F', '#881337'],
                      ].map(([g, col]) => (
                        <div key={g} className="py-1 rounded" style={{ backgroundColor: col }}>
                          {g}
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="p-2 rounded bg-rose-50/80 border border-rose-200 text-[9px] text-slate-700 space-y-1">
                    <p className="font-bold text-cardinal">DEDICATED PAGE 1 • EXECUTIVE QUICK-READ</p>
                    <p>• Attending MD: Dr. Name • Safety & Allergy Audit Verified</p>
                    <p>• Traceable Points Highlighted Per Uploaded Report</p>
                  </div>
                </div>

                {/* Bottom Footer Preview */}
                <div className="relative z-10 pt-2 border-t border-slate-200 flex items-center justify-between text-[8px] text-slate-500">
                  <span className="flex items-center gap-1 font-semibold text-emerald-700">
                    <CheckCircle2 className="w-3 h-3" />
                    Verified By: {form.verified_by_name}
                  </span>
                  <span>Page 1 of 6</span>
                </div>
              </div>
            </Spatial3DCard>
          </div>
        </div>
      )}
    </AdminLayout>
  );
};
