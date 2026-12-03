import React from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '../../context/AuthContext';
import { Button } from '../ui/Button';
import { ClinicalLogo } from '../ui/ClinicalLogo';
import { Ambient3DCanvas } from '../ui/Ambient3DCanvas';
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
} from 'lucide-react';

interface AdminLayoutProps {
  children: React.ReactNode;
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}

const NAV_ITEMS = [
  { path: '/admin/overview', label: 'Overview', icon: LayoutDashboard },
  { path: '/admin/applications', label: 'Applications', icon: UserCheck },
  { path: '/admin/doctors', label: 'Doctors', icon: Users },
  { path: '/admin/patients', label: 'Patient oversight', icon: Eye },
  { path: '/admin/llm-test', label: 'Test LLM', icon: Sparkles, badge: 'AI' },
  { path: '/admin/hospital-settings', label: 'Hospital & Report', icon: Building2, badge: 'Brand' },
  { path: '/admin/activity', label: 'Activity monitor', icon: ScrollText },
  { path: '/admin/security', label: 'Security center', icon: ShieldCheck },
  { path: '/admin/messaging', label: 'Messaging', icon: Send },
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

  const handleLogout = async () => {
    await logout();
    navigate('/admin/login');
  };

  return (
    <div className="min-h-screen clinical-aurora-bg relative flex flex-col selection:bg-blush selection:text-cardinal overflow-x-hidden">
      <Ambient3DCanvas variant="admin" />

      {/* Top Glass Navbar */}
      <header className="bg-porcelain/95 backdrop-blur-sm border-b border-hairline/90 sticky top-0 z-30 shadow-[0_2px_12px_-4px_rgba(15,23,42,0.06)]">
        <div className="px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link to="/admin/overview" className="flex items-center gap-2 group">
              <ClinicalLogo size="sm" showText subtitle="Security & Audit" />
              <span className="text-[10px] font-bold bg-porcelain text-graphite px-2 py-0.5 rounded-full border border-hairline uppercase tracking-wider ml-1 shadow-subtle">
                Admin
              </span>
            </Link>
          </div>

          <div className="flex items-center gap-4">
            <div className="text-right hidden sm:block">
              <div className="text-xs font-bold text-graphite">Clinical Administrator</div>
              <div className="text-[11px] text-[#1F7A5C] font-semibold flex items-center gap-1 justify-end">
                <ShieldCheck className="w-3 h-3" />
                <span>Local Session Active</span>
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
        {/* Glass Left Nav Rail */}
        <aside className="w-60 bg-porcelain/94 border-r border-hairline/85 flex flex-col justify-between p-4 shrink-0 hidden md:flex">
          <nav className="space-y-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname.startsWith(item.path);

              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`flex items-center justify-between gap-2.5 px-3 py-2 text-xs transition-all duration-200 ${
                    isActive
                      ? 'pill-btn-active shadow-md'
                      : 'text-graphite-muted hover:text-graphite hover:bg-white/90 hover:shadow-subtle rounded-[9px] font-medium'
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="w-4 h-4 shrink-0" />
                    <span>{item.label}</span>
                  </span>
                  {'badge' in item && item.badge && (
                    <span
                      className={`text-[9px] font-bold px-1.5 py-0.5 rounded-full border ${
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

          <div className="card-3d p-3 rounded-[10px] text-[11px] text-graphite-muted leading-relaxed">
            <span className="font-bold text-graphite block mb-1">Privacy Guarantee</span>
            All data and model inference stay entirely within this machine. External cloud routing is disabled.
          </div>
        </aside>

        {/* Content Area */}
        <main className="flex-1 p-6 md:p-8 max-w-7xl w-full mx-auto">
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
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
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
              {actions && <div className="flex items-center gap-2.5">{actions}</div>}
            </div>

            {children}
          </motion.div>
        </main>
      </div>
    </div>
  );
};
