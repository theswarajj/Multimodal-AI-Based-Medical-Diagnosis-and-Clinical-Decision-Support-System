import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import { PulseLine } from '../ui/PulseLine';
import { ClinicalLogo } from '../ui/ClinicalLogo';
import { Ambient3DCanvas } from '../ui/Ambient3DCanvas';
import { ArrowLeft, ShieldCheck } from 'lucide-react';

interface AuthLayoutProps {
  children: React.ReactNode;
  title: string;
  subtitle: string;
  isAdmin?: boolean;
}

export const AuthLayout: React.FC<AuthLayoutProps> = ({
  children,
  title,
  subtitle,
  isAdmin = false,
}) => {
  const location = useLocation();

  return (
    <div className="min-h-screen clinical-aurora-bg relative flex flex-col justify-between selection:bg-blush selection:text-cardinal overflow-x-hidden">
      <Ambient3DCanvas variant="auth" />

      {/* Top translucent luxury header */}
      <header className="relative z-10 w-full border-b border-hairline/90 bg-porcelain/90 backdrop-blur-md px-6 py-3.5 flex items-center justify-between shadow-[0_4px_20px_-6px_rgba(15,23,42,0.05)]">
        <div className="flex items-center gap-3">
          <Link to="/" className="flex items-center gap-2 group">
            <ClinicalLogo
              size="sm"
              showText
              subtitle={isAdmin ? 'Security Administration' : 'Multimodal Decision Support'}
            />
            {isAdmin && (
              <span className="text-[10px] font-semibold bg-porcelain/90 text-graphite-muted px-2 py-0.5 rounded-full border border-hairline uppercase tracking-wider ml-1 shadow-subtle">
                Admin
              </span>
            )}
          </Link>
        </div>

        <div className="flex items-center gap-3 text-xs text-graphite-muted">
          <Link
            to="/"
            className="pill-btn px-3 py-1.5 text-xs hidden md:inline-flex items-center gap-1.5"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Platform Overview</span>
          </Link>
          <span className="inline-flex items-center gap-1.5 text-[#1F7A5C] bg-emerald-50/90 backdrop-blur-sm px-2.5 py-1 rounded-full border border-emerald-200/70 font-semibold shadow-subtle">
            <ShieldCheck className="w-3.5 h-3.5" />
            100% Local Processing &amp; Storage
          </span>
        </div>
      </header>

      {/* Main 3D frosted card area with orchestrated entrance */}
      <main className="relative z-10 flex-1 flex flex-col items-center justify-center p-4 sm:p-6 md:p-8">
        <div className="w-full max-w-md">
          <PulseLine mode="initial-draw" className="mb-4" />

          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 12, scale: 0.99 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
            className="glass-panel rounded-[18px] p-6 sm:p-8 relative"
          >
            <div className="mb-6">
              <h1 className="text-xl sm:text-2xl font-bold font-heading text-graphite tracking-tight">
                {title}
              </h1>
              <p className="text-xs sm:text-sm text-graphite-muted mt-1.5 max-w-[70ch] leading-relaxed">
                {subtitle}
              </p>
            </div>

            {children}
          </motion.div>

          {/* Footer Portal Switch */}
          <div className="mt-6 text-center text-xs text-graphite-muted flex items-center justify-center gap-3">
            {isAdmin ? (
              <Link
                to="/login"
                className="pill-btn px-3.5 py-1.5 text-xs inline-flex items-center gap-1"
              >
                Switch to Doctor portal
              </Link>
            ) : (
              <div className="flex flex-wrap items-center justify-center gap-2.5">
                <Link
                  to="/admin/login"
                  className="pill-btn px-3 py-1.5 text-xs"
                >
                  Administrator portal
                </Link>
                <Link
                  to="/application-status"
                  className="pill-btn px-3 py-1.5 text-xs"
                >
                  Check application status
                </Link>
              </div>
            )}
          </div>
        </div>
      </main>

      {/* Subtle glass footer */}
      <footer className="relative z-10 w-full py-4 px-6 border-t border-hairline/70 bg-porcelain/65 backdrop-blur-sm text-center text-xs text-graphite-subtle">
        <p>
          ClinicalLens Multimodal Diagnostic System • Confidential Clinical Decision-Support • No external cloud dependencies
        </p>
      </footer>
    </div>
  );
};
