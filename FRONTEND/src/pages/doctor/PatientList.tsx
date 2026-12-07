import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { DoctorLayout } from '../../components/layout/DoctorLayout';
import { StatusChip } from '../../components/ui/StatusChip';
import { Button } from '../../components/ui/Button';
import {
  LuxuryEmptyState,
  LuxurySkeletonGrid,
  Spatial3DCard,
} from '../../components/ui/LuxuryPrimitives';
import { apiClient } from '../../api/client';
import {
  Search,
  LayoutGrid,
  List as ListIcon,
  UserPlus,
  ArrowRight,
  Users,
} from 'lucide-react';

export const PatientList: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialSearch = searchParams.get('search') || '';
  const initialTriage = searchParams.get('triage') || 'ALL';

  const [searchTerm, setSearchTerm] = useState(initialSearch);
  const [triageFilter, setTriageFilter] = useState(initialTriage);
  const [viewMode, setViewMode] = useState<'table' | 'cards'>('table');

  const { data: patients = [], isLoading } = useQuery({
    queryKey: ['doctor-patients', searchTerm, triageFilter],
    queryFn: () =>
      apiClient<any[]>(
        `/api/doctor/patients?search=${encodeURIComponent(searchTerm)}&triage=${triageFilter}`
      ),
  });

  return (
    <DoctorLayout
      title="Patients Registry"
      subtitle="Search patient records, filter by triage flags, and access clinical diagnostic workspaces."
      isLoading={isLoading}
      actions={
        <Link to="/doctor/new-patient">
          <Button variant="premium" size="sm">
            <UserPlus className="w-3.5 h-3.5 mr-1.5" />
            New patient
          </Button>
        </Link>
      }
    >
      {/* Controls Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 mb-5 glass-panel rounded-[14px] p-2.5">
        <div className="flex flex-wrap items-center gap-3 w-full sm:w-auto">
          <div className="relative w-full sm:w-72">
            <Search className="w-4 h-4 text-graphite-muted absolute left-3 top-2" />
            <input
              type="text"
              placeholder="Search by patient name or MRN code..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-xs bg-white text-graphite rounded-[8px] border border-hairline focus:outline-none focus:border-cardinal focus:ring-2 focus:ring-cardinal/15 transition-all"
            />
          </div>

          <div className="flex items-center gap-1 text-xs bg-snow p-1 rounded-[10px] border border-hairline">
            {['ALL', 'URGENT', 'PRIORITY', 'ROUTINE'].map((lvl) => {
              const active = triageFilter === lvl;
              return (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setTriageFilter(lvl)}
                  className={`relative px-3 py-1.5 text-xs rounded-[8px] font-semibold transition-colors ${
                    active ? 'text-white' : 'text-graphite-muted hover:text-graphite'
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="registry-triage-pill"
                      transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                      className="absolute inset-0 rounded-[8px] pill-btn-active"
                    />
                  )}
                  <span className="relative z-10">{lvl}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* View Switcher */}
        <div className="flex items-center gap-1 bg-snow border border-hairline rounded-[10px] p-1">
          <button
            type="button"
            onClick={() => setViewMode('table')}
            className={`p-1.5 rounded-[7px] text-xs transition-all ${
              viewMode === 'table' ? 'pill-btn-active' : 'text-graphite-muted hover:text-graphite'
            }`}
            title="Table view"
          >
            <ListIcon className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setViewMode('cards')}
            className={`p-1.5 rounded-[7px] text-xs transition-all ${
              viewMode === 'cards' ? 'pill-btn-active' : 'text-graphite-muted hover:text-graphite'
            }`}
            title="Cards view"
          >
            <LayoutGrid className="w-4 h-4" />
          </button>
        </div>
      </div>

      {isLoading ? (
        <LuxurySkeletonGrid count={6} columns="grid-cols-1 sm:grid-cols-2 lg:grid-cols-3" />
      ) : patients.length === 0 ? (
        <LuxuryEmptyState
          icon={Users}
          title="No matching patient profiles"
          description="Try clearing the triage filter or register a new clinical case to run X-Ray, MRI, Dermoscopy, and MedGemma inference."
          action={
            <Link to="/doctor/new-patient">
              <Button variant="primary" size="sm">
                <UserPlus className="w-3.5 h-3.5 mr-1.5" />
                Create new patient profile
              </Button>
            </Link>
          }
        />
      ) : viewMode === 'table' ? (
        /* Table View */
        <div className="glass-panel rounded-[16px] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-snow text-graphite-muted uppercase text-[10px] tracking-wider border-b border-hairline">
                <tr>
                  <th className="px-4 py-3">Patient Code</th>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Age / Sex</th>
                  <th className="px-4 py-3">Blood Group</th>
                  <th className="px-4 py-3">Triage</th>
                  <th className="px-4 py-3">Modalities</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3 text-right">Workspace</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {patients.map((pat: any) => (
                  <tr key={pat.id} className="table-row-luxury">
                    <td className="px-4 py-3 font-mono font-bold text-graphite">
                      {pat.patient_code}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <span className="w-7 h-7 rounded-full bg-blush border border-red-200/70 text-cardinal font-bold text-[11px] flex items-center justify-center shrink-0">
                          {(pat.name || 'P')[0].toUpperCase()}
                        </span>
                        <span className="font-semibold text-graphite">{pat.name}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-graphite-muted tabular-nums">
                      {pat.age} yrs • {pat.sex}
                    </td>
                    <td className="px-4 py-3 font-medium text-graphite">
                      {pat.blood_group || '-'}
                    </td>
                    <td className="px-4 py-3">
                      <StatusChip status={pat.triage_level} size="sm" />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {pat.modalities?.map((m: string) => (
                          <span
                            key={m}
                            className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-snow border border-hairline text-graphite"
                          >
                            {m}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-graphite-muted">
                      {new Date(pat.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {pat.latest_case_id ? (
                        <Link to={`/doctor/cases/${pat.latest_case_id}`}>
                          <Button variant="outline" size="sm">
                            Open workspace
                            <ArrowRight className="w-3 h-3 ml-1" />
                          </Button>
                        </Link>
                      ) : (
                        <Link to={`/doctor/patients/${pat.id}`}>
                          <Button variant="outline" size="sm">
                            View details
                          </Button>
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        /* Porcelain 3D Bento Card Grid View */
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {patients.map((pat: any, idx: number) => (
            <motion.div
              key={pat.id}
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: Math.min(idx * 0.04, 0.25), duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
              className="h-full"
            >
              <Spatial3DCard maxTilt={6.5} innerClassName="!rounded-[16px] p-5 flex flex-col justify-between">
                <div>
                  <div className="flex items-start justify-between gap-2 mb-3">
                    <div className="flex items-center gap-2.5">
                      <div className="w-9 h-9 rounded-full bg-blush border border-red-200/70 text-cardinal font-bold text-xs flex items-center justify-center shrink-0">
                        {(pat.name || 'P')[0].toUpperCase()}
                      </div>
                      <div>
                        <span className="font-mono text-[11px] font-bold text-graphite-muted block">
                          {pat.patient_code}
                        </span>
                        <h3 className="text-sm font-bold font-heading text-graphite">
                          {pat.name}
                        </h3>
                      </div>
                    </div>
                    <StatusChip status={pat.triage_level} size="sm" />
                  </div>
                  <div className="text-xs text-graphite-muted space-y-1 mb-4 pl-1">
                    <div>Age / Sex: {pat.age} yrs • {pat.sex}</div>
                    <div>Blood Group: {pat.blood_group || 'N/A'}</div>
                  </div>
                </div>

                <div className="pt-3 border-t border-hairline flex items-center justify-between">
                  <span className="text-[11px] text-graphite-subtle font-mono">
                    {new Date(pat.created_at).toLocaleDateString()}
                  </span>
                  {pat.latest_case_id ? (
                    <Link to={`/doctor/cases/${pat.latest_case_id}`}>
                      <Button variant="premium" size="sm">
                        Open case
                        <ArrowRight className="w-3.5 h-3.5 ml-1" />
                      </Button>
                    </Link>
                  ) : (
                    <Link to={`/doctor/patients/${pat.id}`}>
                      <Button variant="outline" size="sm">
                        Details
                      </Button>
                    </Link>
                  )}
                </div>
              </Spatial3DCard>
            </motion.div>
          ))}
        </div>
      )}
    </DoctorLayout>
  );
};
