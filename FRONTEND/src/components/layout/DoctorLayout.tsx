import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '../../context/AuthContext';
import { Button } from '../ui/Button';
import { PulseLine } from '../ui/PulseLine';
import { ClinicalLogo } from '../ui/ClinicalLogo';
import { Ambient3DCanvas } from '../ui/Ambient3DCanvas';
import {
  LayoutDashboard,
  Users,
  UserPlus,
  Inbox,
  LogOut,
  Bell,
  Search,
} from 'lucide-react';

interface DoctorLayoutProps {
  children: React.ReactNode;
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  isLoading?: boolean;
}

const NAV_ITEMS = [
  { path: '/doctor/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { path: '/doctor/patients', label: 'Patients', icon: Users },
  { path: '/doctor/new-patient', label: 'New patient', icon: UserPlus },
  { path: '/doctor/messages', label: 'Messages', icon: Inbox },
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

  return (
    <div className="min-h-screen clinical-aurora-bg relative flex flex-col selection:bg-blush selection:text-cardinal overflow-x-hidden">
      <Ambient3DCanvas variant="clinical" />

      {/* Top Glass Navbar */}
      <header className="bg-porcelain/95 backdrop-blur-sm border-b border-hairline/90 sticky top-0 z-30 shadow-[0_2px_12px_-4px_rgba(15,23,42,0.06)]">
        <div className="px-6 py-2.5 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <Link to="/doctor/dashboard" className="flex items-center gap-2 group">
              <ClinicalLogo size="sm" showText subtitle="Physician Workspace" />
            </Link>

            <form onSubmit={handleSearchSubmit} className="hidden sm:flex items-center">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-graphite-muted absolute left-3 top-2.5" />
                <input
                  type="text"
                  placeholder="Search patient MRN or name..."
                  value={globalSearch}
                  onChange={(e) => setGlobalSearch(e.target.value)}
                  className="pl-8 pr-3 py-1.5 text-xs bg-white/90 text-graphite rounded-[8px] border border-hairline focus:outline-none focus:border-cardinal focus:ring-2 focus:ring-cardinal/15 transition-all w-64 shadow-[inset_0_1px_2px_rgba(15,23,42,0.03)]"
                />
              </div>
            </form>
          </div>

          <div className="flex items-center gap-3.5">
            <Link
              to="/doctor/messages"
              className="pill-btn p-2 text-graphite-muted hover:text-cardinal"
              title="Admin messages"
            >
              <Bell className="w-4 h-4" />
            </Link>

            <div className="text-right hidden sm:block">
              <div className="text-xs font-bold text-graphite">
                {doc?.full_name || 'Dr. Aris Thorne'}
              </div>
              <div className="text-[11px] text-graphite-muted">
                {doc?.specialty || 'Clinician'} • {doc?.reg_number || 'MC-2015-88412'}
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
        <aside className="w-56 bg-porcelain/94 border-r border-hairline/85 flex flex-col justify-between p-3.5 shrink-0 hidden md:flex">
          <nav className="space-y-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path || location.pathname.startsWith(item.path + '/');

              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`flex items-center gap-2.5 px-3 py-2 text-xs transition-all duration-200 ${
                    isActive
                      ? 'pill-btn-active shadow-md'
                      : 'text-graphite-muted hover:text-graphite hover:bg-white/90 hover:shadow-subtle rounded-[9px] font-medium'
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="card-3d p-3 rounded-[10px] text-[11px] text-graphite-muted leading-relaxed">
            <div className="flex items-center gap-1.5 text-[#1F7A5C] font-bold mb-1">
              <span className="w-2 h-2 rounded-full bg-[#1F7A5C] animate-pulse" />
              <span>Offline Inference</span>
            </div>
            Local model pipeline: HAM10000, CheXpert, BraTS 2021 &amp; MedGemma.
          </div>
        </aside>

        {/* Workspace Content */}
        <main className="flex-1 p-6 md:p-8 max-w-7xl w-full mx-auto">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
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
              {actions && <div className="flex items-center gap-2.5">{actions}</div>}
            </div>

            {children}
          </motion.div>
        </main>
      </div>
    </div>
  );
};
