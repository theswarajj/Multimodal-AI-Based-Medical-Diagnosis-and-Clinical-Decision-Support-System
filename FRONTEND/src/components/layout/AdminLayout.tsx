import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { useAuth } from '../../context/AuthContext';
import { apiClient } from '../../api/client';
import { Button } from '../ui/Button';
import { ClinicalLogo } from '../ui/ClinicalLogo';
import { Ambient3DCanvas } from '../ui/Ambient3DCanvas';
import { CommandPalette } from '../ui/CommandPalette';
import { Spatial3DCard } from '../ui/LuxuryPrimitives';
import {
  LayoutDashboard,
  UserCheck,
  Users,
  Eye,
  ScrollText,
  ShieldCheck,
  Send,
  Sparkles,
  Building2,
  LogOut,
  Command,
} from 'lucide-react';

interface AdminLayoutProps {
  children: React.ReactNode;
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}

const NAV_ITEMS = [
  { path: '/admin/overview', label: 'Overview', icon: LayoutDashboard, preload: () => void import('../../pages/admin/AdminOverview') },
  { path: '/admin/applications', label: 'Applications', icon: UserCheck, preload: () => void import('../../pages/admin/AdminApplications') },
  { path: '/admin/doctors', label: 'Doctors', icon: Users, preload: () => void import('../../pages/admin/AdminDoctors') },
  { path: '/admin/patients', label: 'Patient oversight', icon: Eye, preload: () => void import('../../pages/admin/AdminPatientsOversight') },
  { path: '/admin/llm-test', label: 'Test LLM', icon: Sparkles, badge: 'AI', preload: () => void import('../../pages/admin/AdminLLMTest') },
  { path: '/admin/hospital-settings', label: 'Hospital & Report', icon: Building2, badge: 'Brand', preload: () => void import('../../pages/admin/HospitalSettings') },
  { path: '/admin/activity', label: 'Activity monitor', icon: ScrollText, preload: () => void import('../../pages/admin/AdminActivityMonitor') },
  { path: '/admin/security', label: 'Security center', icon: ShieldCheck, preload: () => void import('../../pages/admin/AdminSecurityCenter') },
  { path: '/admin/messaging', label: 'Messaging', icon: Send, preload: () => void import('../../pages/admin/AdminMessaging') },
];

export const AdminLayout: React.FC<AdminLayoutProps> = ({
  children,
  title,
  subtitle,
  actions,
}) => {
  const location = useLocation();
  const navigate = useNavigate();
  const { logout } = useAuth();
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
    navigate('/admin/login');
  };

  return (
    <div className="min-h-screen clinical-aurora-bg relative flex flex-col selection:bg-blush selection:text-cardinal overflow-x-hidden">
      <Ambient3DCanvas variant="admin" />
      <CommandPalette role="admin" isOpen={cmdOpen} onClose={() => setCmdOpen(false)} />

      {/* Top Frosted Glass Navbar */}
      <header className="bg-porcelain/90 backdrop-blur-md border-b border-hairline/90 sticky top-0 z-30 shadow-[0_4px_20px_-6px_rgba(15,23,42,0.06)]">
        <div className="px-5 sm:px-6 py-2.5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link to="/admin/overview" className="flex items-center gap-2 group">
              <ClinicalLogo
                size="sm"
                showText
                subtitle={branding?.hospital_name || 'Security & Governance'}
              />
              <span className="text-[10px] font-bold bg-porcelain text-graphite px-2 py-0.5 rounded-full border border-hairline uppercase tracking-wider ml-1 shadow-subtle">
                Admin
              </span>
            </Link>
          </div>

          <div className="flex items-center gap-3 sm:gap-4">
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="pill-btn hidden sm:inline-flex items-center gap-2 px-3 py-1.5 text-xs"
              title="Open Admin Command Palette (Ctrl+K)"
            >
              <Command className="w-3.5 h-3.5 text-cardinal" />
              <span>Quick Jump</span>
              <span className="kbd-chip">Ctrl K</span>
            </button>

            <div className="hidden sm:flex items-center gap-2.5 pl-1">
              <div className="relative w-8 h-8 rounded-full bg-gradient-to-br from-[#25272D] to-[#0F172A] text-white font-bold text-[11px] flex items-center justify-center shadow-subtle shrink-0">
                CA
                <span className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-[#1F7A5C] border-2 border-porcelain" />
              </div>
              <div className="text-left leading-tight">
                <div className="text-xs font-bold text-graphite">Clinical Administrator</div>
                <div className="text-[11px] text-[#1F7A5C] font-semibold flex items-center gap-1">
                  <ShieldCheck className="w-3 h-3" />
                  <span>Local Session Active</span>
                </div>
              </div>
            </div>
            <Button variant="outline" size="sm" onClick={handleLogout} className="text-xs">
              <LogOut className="w-3.5 h-3.5 mr-1.5" />
              Sign out
            </Button>
          </div>
        </div>
      </header>

      {/* Main Body with Sidebar */}
      <div className="relative z-10 flex-1 flex">
        {/* Frosted Left Nav Rail */}
        <aside className="w-60 bg-porcelain/85 backdrop-blur-md border-r border-hairline/85 flex flex-col justify-between p-4 shrink-0 hidden md:flex">
          <nav className="space-y-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname.startsWith(item.path);

              return (
                <Link
                  key={item.path}
                  to={item.path}
                  onMouseEnter={item.preload}
                  className={`group relative flex items-center justify-between gap-2.5 px-3 py-2.5 text-xs transition-all duration-200 rounded-[10px] ${
                    isActive
                      ? 'text-white font-bold'
                      : 'text-graphite-muted hover:text-graphite hover:bg-white/90 hover:translate-x-0.5 font-medium'
                  }`}
                >
                  {isActive && (
                    <motion.span
                      layoutId="admin-nav-active-pill"
                      transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                      className="absolute inset-0 rounded-[10px] pill-btn-active"
                    />
                  )}
                  <span className="relative z-10 flex items-center gap-2.5">
                    <Icon className="w-4 h-4 shrink-0 transition-transform duration-200 group-hover:scale-110" />
                    <span>{item.label}</span>
                  </span>
                  {'badge' in item && item.badge && (
                    <span
                      className={`relative z-10 text-[9px] font-bold px-1.5 py-0.5 rounded-full border ${
                        isActive
                          ? 'bg-white/20 text-white border-white/30'
                          : 'bg-blush/70 text-cardinal border-cardinal/25'
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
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
              <span>Privacy Guarantee</span>
            </div>
            All patient data and model inference stay strictly on premise. External cloud routing is disabled.
          </Spatial3DCard>
        </aside>

        {/* Content Area */}
        <main className="flex-1 p-5 sm:p-6 md:p-8 max-w-7xl w-full mx-auto">
          {/* Compact Mobile Nav Strip */}
          <nav className="flex md:hidden items-center gap-2 overflow-x-auto pb-3 mb-4 border-b border-hairline">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname.startsWith(item.path);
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
            {/* Header Block */}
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
