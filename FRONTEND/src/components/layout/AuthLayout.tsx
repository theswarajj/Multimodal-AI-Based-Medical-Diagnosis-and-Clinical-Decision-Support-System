import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import { PulseLine } from '../ui/PulseLine';
import { ClinicalLogo } from '../ui/ClinicalLogo';
import { Ambient3DCanvas } from '../ui/Ambient3DCanvas';
import { Spatial3DCard } from '../ui/LuxuryPrimitives';
import { Button } from '../ui/Button';
import { ArrowLeft, ArrowRight, ShieldCheck, Activity } from 'lucide-react';

export interface AuthShowcaseTile {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  subtitle: string;
  accent?: 'cardinal' | 'teal' | 'amber' | 'slate';
}

export interface AuthShowcaseConfig {
  badge: string;
  statusLabel: string;
  headline: string;
  description: string;
  tiles: AuthShowcaseTile[];
}

interface AuthLayoutProps {
  children: React.ReactNode;
  title: string;
  subtitle: string;
  isAdmin?: boolean;
  showcase?: AuthShowcaseConfig;
}

export const AuthLayout: React.FC<AuthLayoutProps> = ({
  children,
  title,
  subtitle,
  isAdmin = false,
  showcase,
}) => {
  const location = useLocation();

  return (
    <div className="min-h-screen clinical-aurora-bg relative flex flex-col justify-between selection:bg-blush selection:text-cardinal overflow-x-hidden">
      <Ambient3DCanvas variant={isAdmin ? 'admin' : 'auth'} />

      {/* Top translucent porcelain luxury header */}
      <header className="relative z-10 w-full border-b border-hairline/90 bg-white/85 backdrop-blur-md px-5 sm:px-8 py-3 flex items-center justify-between shadow-[0_4px_20px_-6px_rgba(15,23,42,0.05)]">
        <div className="flex items-center gap-3">
          <Link to="/" className="flex items-center gap-2 group">
            <ClinicalLogo
              size="sm"
              showText
              subtitle={isAdmin ? 'Security Administration' : 'Multimodal Decision Support'}
            />
            {isAdmin && (
              <span className="text-[10px] font-bold bg-blush text-cardinal px-2.5 py-0.5 rounded-full border border-cardinal/20 uppercase tracking-wider ml-1 shadow-subtle">
                Admin
              </span>
            )}
          </Link>
        </div>

        <div className="flex items-center gap-2.5 text-xs text-graphite-muted">
          <Link to="/" className="hidden sm:inline-block">
            <Button variant="outline" size="sm">
              <ArrowLeft className="w-3.5 h-3.5 mr-1.5" />
              Platform Overview
            </Button>
          </Link>
          <span className="inline-flex items-center gap-1.5 text-[#1F7A5C] bg-emerald-50/95 backdrop-blur-sm px-3 py-1.5 rounded-full border border-emerald-200/80 font-semibold shadow-subtle">
            <ShieldCheck className="w-3.5 h-3.5" />
            100% Local Processing &amp; Storage
          </span>
        </div>
      </header>

      {/* Main 3D Porcelain Boxy Stage */}
      <main className="relative z-10 flex-1 flex flex-col items-center justify-center px-4 py-6 sm:px-6 lg:px-10">
        {showcase ? (
          <div className="w-full max-w-6xl grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 items-center">
            {/* Left Showcase Bento Boxes: Interactive 3D Medallion + 3 Feature 3D Boxes */}
            <motion.div
              key={`${location.pathname}-showcase`}
              initial={{ opacity: 0, x: -16 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
              className="lg:col-span-6 space-y-4 order-2 lg:order-1"
            >
              <Spatial3DCard
                maxTilt={5.5}
                ambientFloat={true}
                accentColor={isAdmin ? 'teal' : 'cardinal'}
                innerClassName="!rounded-[24px] p-6 sm:p-7 !bg-gradient-to-br !from-white !via-[#FFFFFF] !to-[#FFF7F8]"
              >
                <div className="flex items-center justify-between gap-2 pb-3 border-b border-hairline/80 text-[11px]">
                  <span className="inline-flex items-center gap-1.5 font-bold text-graphite">
                    <span className="w-5 h-5 rounded-full bg-blush border border-red-200/70 flex items-center justify-center">
                      <Activity className="w-3 h-3 text-cardinal" />
                    </span>
                    {showcase.badge}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200/90 text-[#15803D] text-[10px] font-bold">
                    {showcase.statusLabel}
                  </span>
                </div>

                <div className="py-5 flex flex-col sm:flex-row items-center gap-5 sm:gap-6">
                  <div
                    className="relative shrink-0 flex items-center justify-center p-4 rounded-full bg-gradient-to-b from-white via-[#FFFDFE] to-[#FFF2F4] border border-red-100 shadow-[inset_0_2px_8px_rgba(255,255,255,1),0_18px_40px_-14px_rgba(200,16,46,0.20)]"
                    style={{ transform: 'translateZ(26px)' }}
                  >
                    <motion.div
                      aria-hidden="true"
                      animate={{ rotate: 360 }}
                      transition={{ duration: 24, repeat: Infinity, ease: 'linear' }}
                      className="pointer-events-none absolute -inset-2.5 rounded-full border border-dashed border-cardinal/25"
                    />
                    <motion.div
                      aria-hidden="true"
                      animate={{ rotate: -360 }}
                      transition={{ duration: 34, repeat: Infinity, ease: 'linear' }}
                      className="pointer-events-none absolute -inset-5 rounded-full border border-slate-300/45"
                    />
                    <ClinicalLogo size="lg" mode="loop" showText={false} showStethoscope={true} />
                  </div>

                  <div className="space-y-2 text-center sm:text-left">
                    <h2 className="text-lg sm:text-xl font-heading font-bold text-graphite leading-snug">
                      {showcase.headline}
                    </h2>
                    <p className="text-xs text-graphite-muted leading-relaxed">
                      {showcase.description}
                    </p>
                  </div>
                </div>
              </Spatial3DCard>

              {/* Bottom 3 Porcelain-White 3D Bento Capability Boxes */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
                {showcase.tiles.map((tile, idx) => {
                  const Icon = tile.icon;
                  return (
                    <motion.div
                      key={tile.title}
                      initial={{ opacity: 0, y: 14, rotateX: 8 }}
                      animate={{ opacity: 1, y: 0, rotateX: 0 }}
                      transition={{ delay: 0.08 + idx * 0.06, duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
                    >
                      <Spatial3DCard
                        maxTilt={7.5}
                        accentColor={tile.accent || 'cardinal'}
                        innerClassName="!rounded-[16px] p-3.5"
                      >
                        <div className="flex items-center gap-2 mb-1.5">
                          <span className="w-7 h-7 rounded-[8px] bg-blush border border-red-200/70 text-cardinal flex items-center justify-center shrink-0 shadow-subtle">
                            <Icon className="w-3.5 h-3.5" />
                          </span>
                          <span className="text-xs font-bold text-graphite leading-tight">{tile.title}</span>
                        </div>
                        <p className="text-[11px] text-graphite-muted leading-snug">{tile.subtitle}</p>
                      </Spatial3DCard>
                    </motion.div>
                  );
                })}
              </div>
            </motion.div>

            {/* Right Column: Porcelain-White 3D Sign-In Box + Animated Quick Switcher Boxes */}
            <motion.div
              key={`${location.pathname}-form`}
              initial={{ opacity: 0, y: 14, scale: 0.985 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
              className="lg:col-span-6 space-y-4 order-1 lg:order-2"
            >
              <Spatial3DCard maxTilt={4} innerClassName="!rounded-[24px] p-6 sm:p-8">
                <PulseLine mode="initial-draw" className="mb-4" />
                <div className="mb-5 flex items-start justify-between gap-3">
                  <div>
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-blush border border-red-200/70 text-[10px] font-bold uppercase tracking-wider text-cardinal mb-2">
                      {isAdmin ? 'Administrator Console' : 'Attending Physician Portal'}
                    </span>
                    <h1 className="text-xl sm:text-2xl font-bold font-heading text-graphite tracking-tight">
                      {title}
                    </h1>
                    <p className="text-xs sm:text-sm text-graphite-muted mt-1 leading-relaxed">
                      {subtitle}
                    </p>
                  </div>
                </div>

                {children}
              </Spatial3DCard>

              {/* Bottom 3D Portal Navigation Boxes */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {isAdmin ? (
                  <>
                    <Link to="/login" className="block">
                      <Spatial3DCard maxTilt={7} innerClassName="!rounded-[14px] p-3.5 flex items-center justify-between gap-2">
                        <div>
                          <span className="text-[10px] uppercase tracking-wider font-semibold text-graphite-muted block">
                            Clinician Access
                          </span>
                          <span className="text-xs font-bold text-graphite">Switch to Doctor Portal</span>
                        </div>
                        <ArrowRight className="w-4 h-4 text-cardinal shrink-0" />
                      </Spatial3DCard>
                    </Link>
                    <Link to="/" className="block">
                      <Spatial3DCard maxTilt={7} innerClassName="!rounded-[14px] p-3.5 flex items-center justify-between gap-2">
                        <div>
                          <span className="text-[10px] uppercase tracking-wider font-semibold text-graphite-muted block">
                            System Overview
                          </span>
                          <span className="text-xs font-bold text-graphite">Return to Landing Page</span>
                        </div>
                        <ArrowRight className="w-4 h-4 text-cardinal shrink-0" />
                      </Spatial3DCard>
                    </Link>
                  </>
                ) : (
                  <>
                    <Link to="/admin/login" className="block">
                      <Spatial3DCard maxTilt={7} innerClassName="!rounded-[14px] p-3.5 flex items-center justify-between gap-2">
                        <div>
                          <span className="text-[10px] uppercase tracking-wider font-semibold text-graphite-muted block">
                            Security Console
                          </span>
                          <span className="text-xs font-bold text-graphite">Administrator Portal</span>
                        </div>
                        <ArrowRight className="w-4 h-4 text-cardinal shrink-0" />
                      </Spatial3DCard>
                    </Link>
                    <Link to="/application-status" className="block">
                      <Spatial3DCard maxTilt={7} innerClassName="!rounded-[14px] p-3.5 flex items-center justify-between gap-2">
                        <div>
                          <span className="text-[10px] uppercase tracking-wider font-semibold text-graphite-muted block">
                            New Applicants
                          </span>
                          <span className="text-xs font-bold text-graphite">Check Application Status</span>
                        </div>
                        <ArrowRight className="w-4 h-4 text-cardinal shrink-0" />
                      </Spatial3DCard>
                    </Link>
                  </>
                )}
              </div>
            </motion.div>
          </div>
        ) : (
          <div className="w-full max-w-md">
            <PulseLine mode="initial-draw" className="mb-4" />

            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 12, scale: 0.99 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
            >
              <Spatial3DCard maxTilt={4} innerClassName="!rounded-[20px] p-6 sm:p-8">
                <div className="mb-6">
                  <h1 className="text-xl sm:text-2xl font-bold font-heading text-graphite tracking-tight">
                    {title}
                  </h1>
                  <p className="text-xs sm:text-sm text-graphite-muted mt-1.5 max-w-[70ch] leading-relaxed">
                    {subtitle}
                  </p>
                </div>

                {children}
              </Spatial3DCard>
            </motion.div>

            {/* Footer Portal Switch */}
            <div className="mt-6 text-center text-xs text-graphite-muted flex items-center justify-center gap-3">
              {isAdmin ? (
                <Link to="/login">
                  <Button variant="outline" size="sm">
                    Switch to Doctor portal
                  </Button>
                </Link>
              ) : (
                <div className="flex flex-wrap items-center justify-center gap-2.5">
                  <Link to="/admin/login">
                    <Button variant="outline" size="sm">
                      Administrator portal
                    </Button>
                  </Link>
                  <Link to="/application-status">
                    <Button variant="outline" size="sm">
                      Check application status
                    </Button>
                  </Link>
                </div>
              )}
            </div>
          </div>
        )}
      </main>

      {/* Subtle glass footer */}
      <footer className="relative z-10 w-full py-4 px-6 border-t border-hairline/70 bg-white/75 backdrop-blur-sm text-center text-xs text-graphite-subtle">
        <p>
          ClinicalLens Multimodal Diagnostic System • Confidential Clinical Decision-Support • No external cloud dependencies
        </p>
      </footer>
    </div>
  );
};
