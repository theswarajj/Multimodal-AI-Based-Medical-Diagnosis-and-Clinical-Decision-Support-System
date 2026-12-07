import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { useAuth } from '../../context/AuthContext';
import { apiClient } from '../../api/client';
import { Button } from '../ui/Button';
import { PulseLine } from '../ui/PulseLine';
import { ClinicalLogo } from '../ui/ClinicalLogo';
import { Ambient3DCanvas } from '../ui/Ambient3DCanvas';
import { CommandPalette } from '../ui/CommandPalette';
import { Spatial3DCard } from '../ui/LuxuryPrimitives';
import {
  LayoutDashboard,
  Users,
  UserPlus,
  Inbox,
  LogOut,
  Bell,
  Search,
  Command,
} from 'lucide-react';

interface DoctorLayoutProps {
  children: React.ReactNode;
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  isLoading?: boolean;
}

const NAV_ITEMS = [
  { path: '/doctor/dashboard', label: 'Dashboard', icon: LayoutDashboard, preload: () => void import('../../pages/doctor/DoctorDashboard') },
  { path: '/doctor/patients', label: 'Patients', icon: Users, preload: () => void import('../../pages/doctor/PatientList') },
  { path: '/doctor/new-patient', label: 'New patient', icon: UserPlus, preload: () => void import('../../pages/doctor/PatientCreateStepper') },
  { path: '/doctor/messages', label: 'Messages', icon: Inbox, preload: () => void import('../../pages/doctor/DoctorMessages') },
];

export const DoctorLayout: React.FC<DoctorLayoutProps> = ({
  children,
  title,
  subtitle,
  actions,
  isLoading = false,
}) => {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const doc = user?.doctor;
  const [globalSearch, setGlobalSearch] = useState('');
  const [cmdOpen, setCmdOpen] = useState(false);

  const { data: branding } = useQuery({
    queryKey: ['public-branding'],
    queryFn: () => apiClient<any>('/api/branding'),
    staleTime: 60000,
    retry: 0,
  });

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (globalSearch.trim()) {
      navigate(`/doctor/patients?search=${encodeURIComponent(globalSearch.trim())}`);
    }
  };

  const facilitySubtitle = branding?.hospital_name || 'Physician Workspace';

  return (
    <div className="min-h-screen clinical-aurora-bg relative flex flex-col selection:bg-blush selection:text-cardinal overflow-x-hidden">
      <Ambient3DCanvas variant="clinical" />
      <CommandPalette role="doctor" isOpen={cmdOpen} onClose={() => setCmdOpen(false)} />

      {/* Top Frosted Glass Navbar */}
      <header className="bg-porcelain/90 backdrop-blur-md border-b border-hairline/90 sticky top-0 z-30 shadow-[0_4px_20px_-6px_rgba(15,23,42,0.06)]">
        <div className="px-5 sm:px-6 py-2.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-5">
            <Link to="/doctor/dashboard" className="flex items-center gap-2 group shrink-0">
              <ClinicalLogo size="sm" showText subtitle={facilitySubtitle} />
            </Link>

            <form onSubmit={handleSearchSubmit} className="hidden lg:flex items-center">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-graphite-muted absolute left-3 top-2.5" />
                <input
                  type="text"
                  placeholder="Search patient MRN or name..."
                  value={globalSearch}
                  onChange={(e) => setGlobalSearch(e.target.value)}
                  className="pl-8 pr-3 py-1.5 text-xs bg-white/90 text-graphite rounded-[9px] border border-hairline focus:outline-none focus:border-cardinal focus:ring-2 focus:ring-cardinal/15 transition-all w-60 shadow-[inset_0_1px_2px_rgba(15,23,42,0.03)]"
                />
              </div>
            </form>
          </div>

          <div className="flex items-center gap-2.5 sm:gap-3.5">
            {/* Linear-style Command Palette Trigger */}
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="pill-btn hidden sm:inline-flex items-center gap-2 px-3 py-1.5 text-xs"
              title="Open Quick Command Palette (Ctrl+K)"
            >
              <Command className="w-3.5 h-3.5 text-cardinal" />
              <span>Quick Jump</span>
              <span className="kbd-chip">Ctrl K</span>
            </button>

            <Link
              to="/doctor/messages"
              className="pill-btn p-2 text-graphite-muted hover:text-cardinal"
              title="Admin messages"
            >
              <Bell className="w-4 h-4" />
            </Link>

            <div className="hidden sm:flex items-center gap-2.5 pl-1">
              <div className="relative w-8 h-8 rounded-full bg-gradient-to-br from-[#C8102E] to-[#8F061D] text-white font-bold text-[11px] flex items-center justify-center shadow-[0_4px_10px_-2px_rgba(200,16,46,0.38)] shrink-0">
                {(doc?.full_name || 'Dr. Aris Thorne')
                  .replace(/^dr\.?\s*/i, '')
                  .trim()
                  .split(/\s+/)
                  .map((p: string) => p[0])
                  .join('')
                  .slice(0, 2)
                  .toUpperCase()}
                <span className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-[#1F7A5C] border-2 border-porcelain" />
              </div>
              <div className="text-left leading-tight">
                <div className="text-xs font-bold text-graphite">
                  {doc?.full_name || 'Dr. Aris Thorne'}
                </div>
                <div className="text-[11px] text-graphite-muted">
                  {doc?.specialty || 'Clinician'} • {doc?.reg_number || 'MC-2015-88412'}
                </div>
              </div>
            </div>

            <Button variant="outline" size="sm" onClick={handleLogout} className="text-xs">
              <LogOut className="w-3.5 h-3.5 mr-1" />
              Sign out
            </Button>
          </div>
        </div>

        <PulseLine mode={isLoading ? 'loading' : 'static'} />
      </header>

      {/* Main Body */}
      <div className="relative z-10 flex-1 flex">
        {/* Glass Left Rail */}
        <aside className="w-56 bg-porcelain/85 backdrop-blur-md border-r border-hairline/85 flex flex-col justify-between p-3.5 shrink-0 hidden md:flex">
          <nav className="space-y-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive =
                location.pathname === item.path || location.pathname.startsWith(item.path + '/');

              return (
                <Link
                  key={item.path}
                  to={item.path}
                  onMouseEnter={item.preload}
                  className={`group relative flex items-center gap-2.5 px-3 py-2.5 text-xs transition-all duration-200 rounded-[10px] ${
                    isActive
                      ? 'text-white font-bold'
                      : 'text-graphite-muted hover:text-graphite hover:bg-white/90 hover:translate-x-0.5 font-medium'
                  }`}
                >
                  {isActive && (
                    <motion.span
                      layoutId="doctor-nav-active-pill"
                      transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                      className="absolute inset-0 rounded-[10px] pill-btn-active"
                    />
                  )}
                  <Icon className="relative z-10 w-4 h-4 shrink-0 transition-transform duration-200 group-hover:scale-110" />
                  <span className="relative z-10">{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <Spatial3DCard maxTilt={6} accentColor="teal" className="!h-auto" innerClassName="!rounded-[14px] p-3.5 text-[11px] text-graphite-muted leading-relaxed">
            <div className="flex items-center gap-1.5 text-[#1F7A5C] font-bold mb-1">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#1F7A5C] opacity-60" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-[#1F7A5C]" />
              </span>
              <span>Offline Inference Active</span>
            </div>
            Local pipeline: CheXpert, BraTS 2021, HAM10000 &amp; MedGemma.
          </Spatial3DCard>
        </aside>

        {/* Workspace Content */}
        <main className="flex-1 p-5 sm:p-6 md:p-8 max-w-7xl w-full mx-auto">
          {/* Responsive Mobile Nav Ribbon */}
          <nav className="flex md:hidden items-center gap-2 overflow-x-auto pb-3 mb-4 border-b border-hairline">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive =
                location.pathname === item.path || location.pathname.startsWith(item.path + '/');
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs whitespace-nowrap transition-all ${
                    isActive ? 'pill-btn-active' : 'pill-btn'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.24, ease: [0.16, 1, 0.3, 1] }}
          >
            {/* Header */}
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6 pb-4 border-b border-hairline/90">
              <div>
                <h1 className="text-2xl font-bold font-heading text-graphite tracking-tight">
                  {title}
                </h1>
                {subtitle && (
                  <p className="text-xs sm:text-sm text-graphite-muted mt-1 max-w-[75ch] leading-relaxed">
                    {subtitle}
                  </p>
                )}
              </div>
              {actions && <div className="flex items-center gap-2.5 flex-wrap">{actions}</div>}
            </div>

            {children}
          </motion.div>
        </main>
      </div>
    </div>
  );
};
