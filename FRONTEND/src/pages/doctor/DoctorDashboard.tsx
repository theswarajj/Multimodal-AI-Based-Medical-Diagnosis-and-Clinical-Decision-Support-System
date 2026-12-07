import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { DoctorLayout } from '../../components/layout/DoctorLayout';
import { StatusChip } from '../../components/ui/StatusChip';
import { Button } from '../../components/ui/Button';
import {
  BentoStatCard,
  LuxuryEmptyState,
  LuxurySkeletonGrid,
  Spatial3DCard,
} from '../../components/ui/LuxuryPrimitives';
import { apiClient } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import {
  AlertTriangle,
  Clock,
  Activity,
  Users,
  UserPlus,
  ArrowRight,
  Bell,
  Sparkles,
  Stethoscope,
} from 'lucide-react';

export const DoctorDashboard: React.FC = () => {
  const { user } = useAuth();
  const doc = user?.doctor;

  const { data: dashData, isLoading } = useQuery({
    queryKey: ['doctor-dashboard'],
    queryFn: () => apiClient<any>('/api/doctor/dashboard'),
    refetchInterval: 20000,
  });

  const recentPatients = dashData?.recent_patients || [];

  return (
    <DoctorLayout
      title={`Good day, ${doc?.full_name || 'Doctor'}`}
      subtitle={`${doc?.specialty || 'General Practice'} • ${doc?.hospital_clinic || 'Clinical Workspace'}`}
      isLoading={isLoading}
      actions={
        <Link to="/doctor/new-patient">
          <Button variant="premium" size="sm">
            <UserPlus className="w-3.5 h-3.5 mr-1.5" />
            Create patient profile
          </Button>
        </Link>
      }
    >
      {/* Urgent Cases Alert Banner (Highest Priority) */}
      {(dashData?.urgent_cases_count || 0) > 0 && (
        <motion.div
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-6 p-4 rounded-[14px] bg-gradient-to-r from-[#FCEBED] via-[#FFF4F6] to-white border border-cardinal/35 shadow-[0_10px_28px_-10px_rgba(200,16,46,0.22)] flex flex-wrap items-center justify-between gap-4"
        >
          <div className="flex items-center gap-3.5">
            <div className="relative w-10 h-10 rounded-full bg-cardinal text-porcelain flex items-center justify-center shrink-0 shadow-[0_6px_16px_-2px_rgba(200,16,46,0.45)]">
              <span className="animate-ping absolute inset-0 rounded-full bg-cardinal opacity-30" />
              <AlertTriangle className="relative w-5 h-5" />
            </div>
            <div>
              <h4 className="text-sm font-bold text-graphite">
                {dashData.urgent_cases_count} Urgent Case(s) Require Clinician Assessment
              </h4>
              <p className="text-xs text-graphite-muted mt-0.5">
                Rule-based safety triage triggered critical thresholds (hypoxaemia, critical labs, or high-risk imaging).
              </p>
            </div>
          </div>
          <Link to="/doctor/patients?triage=URGENT">
            <Button variant="danger" size="sm">
              Review urgent cases
              <ArrowRight className="w-3.5 h-3.5 ml-1" />
            </Button>
          </Link>
        </motion.div>
      )}

      {/* Bento KPI Cards */}
      {isLoading ? (
        <div className="mb-6">
          <LuxurySkeletonGrid count={4} />
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
          <BentoStatCard
            index={0}
            label="Awaiting Review"
            value={dashData?.cases_awaiting_review || 0}
            subtitle="Analyses ready for sign-off"
            icon={Clock}
            tone="amber"
            ringPercent={Math.min(100, ((dashData?.cases_awaiting_review || 0) * 100) / Math.max(recentPatients.length, 1))}
            ringLabel={`${dashData?.cases_awaiting_review || 0}`}
          />

          <BentoStatCard
            index={1}
            label="Queue Active"
            value={dashData?.analyses_in_progress || 0}
            subtitle="Local single-worker GPU queue"
            icon={Activity}
            tone="cardinal"
          />

          <BentoStatCard
            index={2}
            label="Patient Records"
            value={recentPatients.length}
            subtitle="Assigned to your registration"
            icon={Users}
            tone="teal"
            ringPercent={recentPatients.length > 0 ? 100 : 0}
            ringLabel={`${recentPatients.length}`}
          />

          <BentoStatCard
            index={3}
            label="Admin Notices"
            value={dashData?.unread_admin_messages || 0}
            subtitle="Directives & protocol alerts"
            icon={Bell}
            tone="slate"
            footerAction={
              <Link
                to="/doctor/messages"
                className="text-[11px] text-cardinal hover:underline font-semibold inline-flex items-center gap-0.5"
              >
                <span>Open inbox</span>
                <ArrowRight className="w-3 h-3" />
              </Link>
            }
          />
        </div>
      )}

      {/* Quick Action Command Strip (Porcelain 3D Bento Cards) */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5 mb-6">
        {[
          { to: '/doctor/new-patient', icon: UserPlus, title: 'New Clinical Intake', sub: 'Start 7-stage evaluation' },
          { to: '/doctor/patients', icon: Stethoscope, title: 'All Patient Cases', sub: 'Search & open dossiers' },
          { to: '/doctor/patients?triage=URGENT', icon: AlertTriangle, title: 'Urgent Queue', sub: 'Filter critical NEWS2' },
          { to: '/doctor/messages', icon: Sparkles, title: 'Admin Advisories', sub: 'Two-way clinical channel' },
        ].map((act, idx) => {
          const Icon = act.icon;
          return (
            <motion.div
              key={act.title}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.1 + idx * 0.05, duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            >
              <Link to={act.to} className="block h-full group">
                <Spatial3DCard maxTilt={7} innerClassName="!rounded-[14px] p-3.5 flex items-center gap-3">
                  <div className="w-9 h-9 rounded-[10px] bg-blush/90 border border-red-200/70 text-cardinal flex items-center justify-center shrink-0 group-hover:bg-cardinal group-hover:text-white group-hover:scale-105 transition-all duration-200 shadow-subtle">
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-graphite truncate">{act.title}</div>
                    <div className="text-[10.5px] text-graphite-muted truncate">{act.sub}</div>
                  </div>
                </Spatial3DCard>
              </Link>
            </motion.div>
          );
        })}
      </div>

      {/* Recent Patients Table */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.2, duration: 0.35 }}
        className="glass-panel rounded-[18px] p-5"
      >
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-bold font-heading text-graphite">Recent Patient Cases</h3>
            <p className="text-xs text-graphite-muted">Patients registered or updated under your care</p>
          </div>
          <Link to="/doctor/patients">
            <Button variant="outline" size="sm">
              <span>View all patients</span>
              <ArrowRight className="w-3.5 h-3.5 ml-1" />
            </Button>
          </Link>
        </div>

        {recentPatients.length === 0 ? (
          <LuxuryEmptyState
            icon={Users}
            title="No patient profiles registered yet"
            description="Launch your first multimodal diagnostic intake to run chest X-Ray, Brain MRI, Dermoscopy XAI, CV-OCR, and MedGemma synthesis."
            action={
              <Link to="/doctor/new-patient">
                <Button variant="primary" size="sm">
                  <UserPlus className="w-3.5 h-3.5 mr-1.5" />
                  Create first patient profile
                </Button>
              </Link>
            }
          />
        ) : (
          <div className="overflow-x-auto rounded-[12px] border border-hairline/80 bg-white/70">
            <table className="w-full text-left text-xs">
              <thead className="bg-snow/90 text-graphite-muted uppercase text-[10px] tracking-wider border-b border-hairline">
                <tr>
                  <th className="px-4 py-3">Patient Code</th>
                  <th className="px-4 py-3">Patient</th>
                  <th className="px-4 py-3">Age / Sex</th>
                  <th className="px-4 py-3">Triage State</th>
                  <th className="px-4 py-3">Latest Case</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline/80">
                {recentPatients.map((p: any) => (
                  <tr key={p.id} className="table-row-luxury">
                    <td className="px-4 py-3 font-mono font-bold text-graphite">{p.patient_code}</td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <span className="w-7 h-7 rounded-full bg-blush border border-red-200/70 text-cardinal font-bold text-[11px] flex items-center justify-center shrink-0">
                          {(p.name || 'P')[0].toUpperCase()}
                        </span>
                        <span className="font-semibold text-graphite">{p.name}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-graphite-muted tabular-nums">
                      {p.age} yrs • {p.sex}
                    </td>
                    <td className="px-4 py-3">
                      <StatusChip status={p.triage_level} size="sm" />
                    </td>
                    <td className="px-4 py-3 font-mono text-graphite text-[11px]">
                      {p.last_case_code || '-'}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {p.latest_case_id ? (
                        <Link to={`/doctor/cases/${p.latest_case_id}`}>
                          <Button variant="outline" size="sm">
                            Open workspace
                            <ArrowRight className="w-3 h-3 ml-1" />
                          </Button>
                        </Link>
                      ) : (
                        <Link to={`/doctor/patients/${p.id}`}>
                          <Button variant="outline" size="sm">
                            View profile
                          </Button>
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </motion.div>
    </DoctorLayout>
  );
};
