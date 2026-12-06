import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { motion } from 'framer-motion';
import { toast } from 'sonner';
import { Heart3DCanvas } from './Heart3DCanvas';
import { Ambient3DCanvas } from './Ambient3DCanvas';

interface LoginIntroOverlayProps {
  name: string;
  role: 'doctor' | 'admin';
  onComplete: () => void;
}

const INTRO_TOTAL_MS = 7000;
const INTRO_EXIT_START_MS = 6150;

const AMBIENT_PARTICLES = [
  { left: '12%', top: '24%', size: 8, crimson: true, delay: 0.1, duration: 5.8 },
  { left: '86%', top: '20%', size: 7, crimson: false, delay: 0.6, duration: 6.4 },
  { left: '20%', top: '76%', size: 9, crimson: true, delay: 0.4, duration: 6.2 },
  { left: '80%', top: '74%', size: 7, crimson: true, delay: 1.0, duration: 5.6 },
  { left: '36%', top: '14%', size: 6, crimson: false, delay: 1.2, duration: 6.8 },
  { left: '66%', top: '84%', size: 8, crimson: false, delay: 0.7, duration: 6.0 },
];

export const LoginIntroOverlay: React.FC<LoginIntroOverlayProps> = ({
  name,
  role,
  onComplete,
}) => {
  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;

  const [isExiting, setIsExiting] = useState(false);
  const [logoPixelSize, setLogoPixelSize] = useState<number>(() => {
    if (typeof window === 'undefined') return 296;
    if (window.innerWidth >= 1024) return 296;
    if (window.innerWidth >= 640) return 248;
    return 204;
  });

  // Format user display name cleanly without duplicate prefixes
  const displayName = useMemo(() => {
    const clean = (name || '').trim();
    if (role === 'doctor') {
      if (!clean) return 'Doctor';
      return /^dr\.?\s/i.test(clean) ? clean : `Dr. ${clean}`;
    }
    return clean || 'Administrator';
  }, [name, role]);

  useEffect(() => {
    const updateSize = () => {
      if (window.innerWidth >= 1024) setLogoPixelSize(296);
      else if (window.innerWidth >= 640) setLogoPixelSize(248);
      else setLogoPixelSize(204);
    };
    window.addEventListener('resize', updateSize);
    return () => window.removeEventListener('resize', updateSize);
  }, []);

  // Dismiss lingering login toast and enforce exact 7-second full-screen showcase
  useEffect(() => {
    toast.dismiss();
    let completed = false;
    const exitTimer = window.setTimeout(() => {
      setIsExiting(true);
    }, INTRO_EXIT_START_MS);

    const doneTimer = window.setTimeout(() => {
      if (!completed) {
        completed = true;
        onCompleteRef.current?.();
      }
    }, INTRO_TOTAL_MS);

    return () => {
      window.clearTimeout(exitTimer);
      window.clearTimeout(doneTimer);
    };
  }, []);

  const overlay = (
    <motion.div
      role="status"
      aria-live="polite"
      aria-label={`Hello, ${displayName}`}
      initial={{ opacity: 1 }}
      animate={
        isExiting
          ? { opacity: 0, scale: 1.035, y: -12, filter: 'blur(8px)' }
          : { opacity: 1, scale: 1, y: 0, filter: 'blur(0px)' }
      }
      transition={{ duration: 0.85, ease: [0.16, 1, 0.3, 1] }}
      className="fixed inset-0 z-[2147483647] flex flex-col items-center justify-center w-screen h-screen overflow-hidden select-none cursor-default clinical-aurora-bg"
    >
      {/* Exact same Three.js 3D spatial orbital & neural particle background as all other pages */}
      <Ambient3DCanvas variant={role === 'admin' ? 'admin' : 'auth'} />

      {/* Organic full-viewport kinetic color auroras synchronized to cardiac cycle */}
      <motion.div
        aria-hidden="true"
        className="absolute top-[40%] left-1/2 -translate-x-1/2 -translate-y-1/2 w-[72vw] max-w-[880px] aspect-square rounded-full pointer-events-none"
        style={{
          background:
            'radial-gradient(circle, rgba(200, 16, 46, 0.13) 0%, rgba(244, 63, 94, 0.05) 45%, transparent 72%)',
          filter: 'blur(90px)',
        }}
        animate={{
          scale: [0.92, 1.14, 0.98, 1.08, 0.92],
          opacity: [0.55, 0.92, 0.65, 0.82, 0.55],
        }}
        transition={{
          duration: 2.3,
          repeat: Infinity,
          times: [0, 0.14, 0.23, 0.34, 1],
          ease: 'easeInOut',
        }}
      />

      {/* Secondary drifting slate-emerald balance aurora glow */}
      <motion.div
        aria-hidden="true"
        className="absolute bottom-[10%] right-[12%] w-[46vw] max-w-[600px] aspect-square rounded-full pointer-events-none"
        style={{
          background:
            'radial-gradient(circle, rgba(31, 122, 92, 0.07) 0%, rgba(15, 23, 42, 0.04) 48%, transparent 74%)',
          filter: 'blur(100px)',
        }}
        animate={{ x: [0, -28, 18, 0], y: [0, 18, -22, 0], opacity: [0.45, 0.75, 0.45] }}
        transition={{ duration: 6.8, repeat: Infinity, ease: 'easeInOut' }}
      />

      {/* Full-bleed edge-feathered ECG cardiac wave sweeping softly across the background */}
      <div
        aria-hidden="true"
        className="absolute inset-x-0 top-[44%] -translate-y-1/2 pointer-events-none overflow-hidden flex justify-center"
        style={{
          maskImage: 'linear-gradient(90deg, transparent 4%, black 22%, black 78%, transparent 96%)',
          WebkitMaskImage:
            'linear-gradient(90deg, transparent 4%, black 22%, black 78%, transparent 96%)',
        }}
      >
        <svg
          viewBox="0 0 1200 120"
          preserveAspectRatio="none"
          className="w-full max-w-[1440px] h-24 sm:h-28 overflow-visible"
          fill="none"
        >
          <defs>
            <linearGradient id="intro-ecg-grad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#C8102E" stopOpacity="0" />
              <stop offset="30%" stopColor="#C8102E" stopOpacity="0.22" />
              <stop offset="50%" stopColor="#E11D48" stopOpacity="0.34" />
              <stop offset="70%" stopColor="#C8102E" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#C8102E" stopOpacity="0" />
            </linearGradient>
          </defs>
          <motion.path
            d="M0 64 L390 64 L418 64 L434 52 L448 64 L478 64 L492 78 L510 14 L528 104 L544 64 L574 64 L592 48 L612 64 L1200 64"
            stroke="url(#intro-ecg-grad)"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            initial={{ pathLength: 0, opacity: 0 }}
            animate={{
              pathLength: [0, 1],
              opacity: [0, 0.9, 0.55, 0.9, 0.55],
            }}
            transition={{
              pathLength: { duration: 2.0, delay: 0.25, ease: [0.16, 1, 0.3, 1] },
              opacity: { duration: 4.6, repeat: Infinity, ease: 'easeInOut' },
            }}
          />
        </svg>
      </div>

      {/* Delicate floating translucent bokeh particles across the porcelain stage */}
      {AMBIENT_PARTICLES.map((p, idx) => (
        <motion.span
          key={idx}
          aria-hidden="true"
          className="absolute rounded-full pointer-events-none"
          style={{
            left: p.left,
            top: p.top,
            width: p.size,
            height: p.size,
            background: p.crimson
              ? 'radial-gradient(circle, rgba(200, 16, 46, 0.32) 0%, transparent 72%)'
              : 'radial-gradient(circle, rgba(37, 39, 45, 0.22) 0%, transparent 72%)',
            filter: 'blur(0.5px)',
          }}
          initial={{ opacity: 0, y: 18, scale: 0.6 }}
          animate={{
            opacity: [0, 0.7, 0.25, 0.65, 0],
            y: [18, -14, -38],
            scale: [0.6, 1.15, 0.85],
          }}
          transition={{
            duration: p.duration,
            delay: p.delay,
            repeat: Infinity,
            ease: 'easeInOut',
          }}
        />
      ))}

      {/* Unboxed centerpiece: strictly animated 3D Heart+Stethoscope logo and Hello username */}
      <div className="relative z-10 flex flex-col items-center justify-center w-full px-6 sm:px-12 text-center">
        {/* Open-air 3D emblem stage with continuous volumetric S1-S2 radial shockwaves */}
        <motion.div
          style={{ perspective: 1200 }}
          initial={{ opacity: 0, scale: 0.65, y: 36, rotateX: 12, filter: 'blur(10px)' }}
          animate={{ opacity: 1, scale: 1, y: 0, rotateX: 0, filter: 'blur(0px)' }}
          transition={{ delay: 0.1, duration: 1.15, ease: [0.16, 1, 0.3, 1] }}
          className="relative flex items-center justify-center"
        >
          {/* Lub-Dub expanding soft blush aura waves (pure light, zero borders) */}
          <motion.div
            aria-hidden="true"
            className="absolute inset-0 rounded-full pointer-events-none"
            style={{
              background:
                'radial-gradient(circle, rgba(200, 16, 46, 0.22) 0%, rgba(252, 235, 237, 0.35) 45%, transparent 72%)',
              filter: 'blur(26px)',
            }}
            animate={{
              scale: [0.86, 1.28, 0.96, 1.18, 0.86],
              opacity: [0.4, 0.88, 0.5, 0.72, 0.4],
            }}
            transition={{
              duration: 2.3,
              repeat: Infinity,
              times: [0, 0.14, 0.23, 0.34, 1],
              ease: 'easeInOut',
            }}
          />

          <motion.div
            aria-hidden="true"
            className="absolute -inset-6 rounded-full pointer-events-none"
            style={{
              background:
                'radial-gradient(circle, rgba(200, 16, 46, 0.12) 0%, transparent 66%)',
              filter: 'blur(22px)',
            }}
            animate={{
              scale: [0.88, 1.45],
              opacity: [0.55, 0],
            }}
            transition={{
              duration: 2.3,
              repeat: Infinity,
              ease: [0.16, 1, 0.3, 1],
            }}
          />

          <motion.div
            animate={{
              y: [-4, 5, -4],
              rotateY: [-3, 3, -3],
              rotateZ: [-0.8, 0.8, -0.8],
            }}
            transition={{ duration: 5.4, repeat: Infinity, ease: 'easeInOut' }}
            className="relative z-10"
          >
            <Heart3DCanvas
              pixelSize={logoPixelSize}
              mode="loop"
              showOrbitals={true}
              showStethoscope={true}
              className="drop-shadow-[0_26px_42px_rgba(200,16,46,0.24)]"
            />
          </motion.div>
        </motion.div>

        {/* Kinetic masked editorial greeting typography */}
        <div className="mt-6 sm:mt-8 flex flex-col items-center max-w-5xl">
          <div className="overflow-hidden py-1">
            <motion.span
              initial={{ y: '115%', opacity: 0, letterSpacing: '0.14em' }}
              animate={{ y: '0%', opacity: 1, letterSpacing: '0.02em' }}
              transition={{ delay: 0.32, duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
              className="block font-heading text-2xl sm:text-3xl md:text-4xl font-medium text-[#5A5E69]"
            >
              Hello,
            </motion.span>
          </div>

          <div className="overflow-hidden py-1.5">
            <motion.h1
              initial={{ y: '115%', opacity: 0, scale: 0.96, filter: 'blur(6px)' }}
              animate={{
                y: '0%',
                opacity: 1,
                scale: 1,
                filter: 'blur(0px)',
                backgroundPosition: ['0% 50%', '100% 50%', '0% 50%'],
              }}
              transition={{
                y: { delay: 0.5, duration: 0.9, ease: [0.16, 1, 0.3, 1] },
                opacity: { delay: 0.5, duration: 0.85, ease: [0.16, 1, 0.3, 1] },
                scale: { delay: 0.5, duration: 0.9, ease: [0.16, 1, 0.3, 1] },
                filter: { delay: 0.5, duration: 0.85, ease: [0.16, 1, 0.3, 1] },
                backgroundPosition: { duration: 4.8, delay: 1.3, repeat: Infinity, ease: 'easeInOut' },
              }}
              style={{
                backgroundImage:
                  'linear-gradient(110deg, #1F2228 0%, #25272D 28%, #C8102E 50%, #25272D 72%, #1F2228 100%)',
                backgroundSize: '220% 100%',
              }}
              className="font-heading font-bold text-4xl sm:text-6xl md:text-7xl leading-[1.1] tracking-[-0.03em] text-center bg-clip-text text-transparent drop-shadow-[0_8px_24px_rgba(200,16,46,0.12)]"
            >
              {displayName}
            </motion.h1>
          </div>
        </div>
      </div>
    </motion.div>
  );

  if (typeof document === 'undefined') {
    return overlay;
  }

  return createPortal(overlay, document.body);
};
