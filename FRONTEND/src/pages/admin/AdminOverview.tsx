import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { AdminLayout } from '../../components/layout/AdminLayout';
import { Button } from '../../components/ui/Button';
import {
  BentoStatCard,
  LuxurySkeletonGrid,
  Spatial3DCard,
  SpotlightCard,
  TelemetryRing,
} from '../../components/ui/LuxuryPrimitives';
import { apiClient } from '../../api/client';
import {
  Users,
  UserCheck,
  Activity,
  AlertTriangle,
  HardDrive,
  Cpu,
  ShieldCheck,
  FileSpreadsheet,
  Clock,
  Sparkles,
  ArrowRight,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from 'recharts';

export const AdminOverview: React.FC = () => {
  const { data, isLoading } = useQuery({
    queryKey: ['admin-overview'],
    queryFn: () => apiClient<any>('/api/admin/overview'),
    refetchInterval: 20000,
  });

  const counts = data?.counts || {};
  const health = data?.system_health || {};
  const charts = data?.charts || {};

  const MODALITY_COLORS = ['#25272D', '#1F7A5C', '#C8102E'];
  const diskTotal = Number(health.disk_total_gb || 0);
  const diskFree = Number(health.disk_free_gb || 0);
  const diskFreePct = diskTotal > 0 ? Math.round((diskFree / diskTotal) * 100) : 100;
  const casesSeries: any[] = charts.cases_per_day || [];
  const modalitySeries: any[] = charts.modality_breakdown || [];
  const peakDayCount = casesSeries.reduce((mx, d) => Math.max(mx, Number(d?.cases || 0)), 0);
  const totalModalityScans = modalitySeries.reduce((acc, m) => acc + Number(m?.value || 0), 0);

  return (
    <AdminLayout
      title="System Overview"
      subtitle="Operational monitoring, pending doctor credentialing, and system health status."
      actions={
        <Link to="/admin/llm-test">
          <Button variant="premium" size="sm">
            <Sparkles className="w-3.5 h-3.5 mr-1.5" />
            Test LLM Engine
          </Button>
        </Link>
      }
    >
      {/* Bento KPI Cards */}
      {isLoading ? (
        <div className="mb-6">
          <LuxurySkeletonGrid count={6} columns="grid-cols-2 md:grid-cols-3 lg:grid-cols-6" />
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3.5 mb-6">
          <BentoStatCard
            index={0}
            label="Pending Review"
            value={counts.pending_applications ?? 0}
            icon={UserCheck}
            tone="blue"
          />
          <BentoStatCard
            index={1}
            label="Active Doctors"
            value={counts.active_doctors ?? 0}
            icon={Users}
            tone="teal"
          />
          <BentoStatCard
            index={2}
            label="Total Patients"
            value={counts.total_patients ?? 0}
            icon={FileSpreadsheet}
            tone="slate"
          />
          <BentoStatCard
            index={3}
            label="Analyses Today"
            value={counts.analyses_today ?? 0}
            icon={Activity}
            tone="slate"
          />
          <BentoStatCard
            index={4}
            label="Urgent Cases"
            value={counts.urgent_cases ?? 0}
            icon={AlertTriangle}
            tone="cardinal"
          />
          <BentoStatCard
            index={5}
            label="Security Events"
            value={counts.recent_security_events ?? 0}
            icon={ShieldCheck}
            tone="amber"
          />
        </div>
      )}

      {/* System Health Status Panel */}
      <SpotlightCard className="p-5 sm:p-6 mb-6">
        <h3 className="text-sm font-bold font-heading text-graphite mb-4 flex items-center gap-2">
          <Cpu className="w-4 h-4 text-cardinal" />
          <span>Local Hardware &amp; Model Service Health</span>
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-xs">
          <Spatial3DCard maxTilt={7} accentColor="teal" innerClassName="!rounded-[14px] p-4">
            <span className="text-graphite-muted block mb-1.5 font-medium">MedGemma LLM Service</span>
            <div className="flex items-center gap-2">
              <span className="relative flex h-2.5 w-2.5">
                {health.ollama_running && (
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#1F7A5C] opacity-55" />
                )}
                <span
                  className={`relative inline-flex w-2.5 h-2.5 rounded-full ${
                    health.ollama_running ? 'bg-[#1F7A5C]' : 'bg-amber-500'
                  }`}
                />
              </span>
              <span className="font-bold text-graphite">
                {health.ollama_status || 'Checking...'}
              </span>
            </div>
            <span className="text-[11px] text-graphite-muted mt-1 block font-mono">
              Model: {health.ollama_model || 'medgemma-text'}
            </span>
            <Link
              to="/admin/llm-test"
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-cardinal hover:underline mt-2"
            >
              <span>Open LLM Test Lab</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          </Spatial3DCard>

          <Spatial3DCard maxTilt={7} accentColor="slate" innerClassName="!rounded-[14px] p-4">
            <span className="text-graphite-muted block mb-1.5 font-medium">GPU Compute &amp; VRAM</span>
            <span className="font-bold text-graphite block truncate">
              {health.gpu_status || 'Ready'}
            </span>
            <span className="text-[11px] text-[#1F7A5C] mt-1.5 block font-semibold">
              Single-worker queue protection active
            </span>
          </Spatial3DCard>

          <Spatial3DCard maxTilt={7} accentColor="cardinal" innerClassName="!rounded-[14px] p-4">
            <span className="text-graphite-muted block mb-1.5 font-medium">Queue Backlog</span>
            <div className="flex items-center gap-2">
              <Clock className="w-3.5 h-3.5 text-cardinal" />
              <span className="font-bold text-graphite tabular-nums">
                {health.analysis_queue_length || 0} jobs waiting
              </span>
            </div>
            <span className="text-[11px] text-graphite-muted mt-1.5 block">
              FIFO serial execution mode
            </span>
          </Spatial3DCard>

          <Spatial3DCard maxTilt={7} accentColor="teal" innerClassName="!rounded-[14px] p-4 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <span className="text-graphite-muted block mb-1.5 font-medium">Local Storage Free</span>
              <div className="flex items-center gap-1.5">
                <HardDrive className="w-3.5 h-3.5 text-graphite shrink-0" />
                <span className="font-bold text-graphite tabular-nums truncate">
                  {diskFree} GB / {diskTotal} GB
                </span>
              </div>
              <span className="text-[11px] text-graphite-muted mt-1.5 block">
                Zero cloud transmission
              </span>
            </div>
            <TelemetryRing
              percent={diskFreePct}
              size={44}
              strokeWidth={4.5}
              color="#1F7A5C"
              label={`${diskFreePct}%`}
            />
          </Spatial3DCard>
        </div>
      </SpotlightCard>

      {/* Charts: Cases per day and Modality Breakdown */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.16, duration: 0.36 }}
        className="grid grid-cols-1 lg:grid-cols-3 gap-6"
      >
        <div className="lg:col-span-2 glass-panel rounded-[16px] p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-bold font-heading text-graphite">Cases Processed (7 Days)</h3>
              <span className="text-xs text-graphite-muted">Daily diagnostic throughput</span>
            </div>
            <span className="px-2.5 py-1 rounded-full bg-blush text-cardinal text-[11px] font-bold border border-red-200/70 tabular-nums">
              Peak: {peakDayCount} / day
            </span>
          </div>
          <div className="w-full" style={{ height: 248 }}>
            <ResponsiveContainer width="100%" height={248}>
              <BarChart data={casesSeries}>
                <defs>
                  <linearGradient id="adminBarGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#C8102E" />
                    <stop offset="100%" stopColor="#25272D" />
                  </linearGradient>
                </defs>
                <XAxis dataKey="day" stroke="#8C9199" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis stroke="#8C9199" fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    border: '1px solid #E6E6E9',
                    borderRadius: '10px',
                    fontSize: '12px',
                    boxShadow: '0 10px 25px -8px rgba(15,23,42,0.16)',
                  }}
                />
                <Bar
                  dataKey="cases"
                  fill="url(#adminBarGradient)"
                  radius={[6, 6, 0, 0]}
                  barSize={32}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-panel rounded-[16px] p-5 flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div>
              <h3 className="text-sm font-bold font-heading text-graphite">Modality Distribution</h3>
              <p className="text-xs text-graphite-muted mt-0.5">Volume by imaging neural net</p>
            </div>
            <span className="px-2.5 py-1 rounded-full bg-snow text-graphite text-[11px] font-bold border border-hairline tabular-nums">
              {totalModalityScans} scans
            </span>
          </div>
          <div className="w-full flex items-center justify-center" style={{ height: 184 }}>
            <ResponsiveContainer width="100%" height={184}>
              <PieChart>
                <Pie
                  data={modalitySeries}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={44}
                  outerRadius={68}
                  paddingAngle={4}
                  isAnimationActive={false}
                >
                  {modalitySeries.map((_: any, index: number) => (
                    <Cell key={`cell-${index}`} fill={MODALITY_COLORS[index % MODALITY_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#FFFFFF',
                    border: '1px solid #E6E6E9',
                    borderRadius: '10px',
                    fontSize: '11px',
                    boxShadow: '0 10px 25px -8px rgba(15,23,42,0.16)',
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-2 mt-2 text-xs">
            {modalitySeries.map((item: any, idx: number) => {
              const pct = totalModalityScans > 0 ? Math.round((Number(item.value || 0) / totalModalityScans) * 100) : 0;
              return (
                <div key={idx} className="flex items-center justify-between text-graphite">
                  <div className="flex items-center gap-2">
                    <span
                      className="w-2.5 h-2.5 rounded-full"
                      style={{ backgroundColor: MODALITY_COLORS[idx % MODALITY_COLORS.length] }}
                    />
                    <span className="font-medium">{item.name}</span>
                  </div>
                  <div className="flex items-center gap-2 tabular-nums">
                    <span className="text-[11px] text-graphite-muted">{pct}%</span>
                    <span className="font-bold">{item.value}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </motion.div>
    </AdminLayout>
  );
};
