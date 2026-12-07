import React, { useEffect, useRef, useState } from 'react';
import { motion, useMotionValue, useSpring, useTransform } from 'framer-motion';
import clsx from 'clsx';

/**
 * Interactive glass card with subtle cursor-tracked specular radial highlight.
 */
interface SpotlightCardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  accentColor?: 'cardinal' | 'teal' | 'amber' | 'slate';
  interactive?: boolean;
}

const GLOW_COLORS = {
  cardinal: 'rgba(200, 16, 46, 0.09)',
  teal: 'rgba(31, 122, 92, 0.10)',
  amber: 'rgba(183, 121, 31, 0.10)',
  slate: 'rgba(37, 39, 45, 0.06)',
};

export const SpotlightCard: React.FC<SpotlightCardProps> = ({
  children,
  accentColor = 'cardinal',
  interactive = true,
  className = '',
  onMouseMove,
  ...rest
}) => {
  const [coords, setCoords] = useState<{ x: number; y: number; active: boolean }>({
    x: 0,
    y: 0,
    active: false,
  });

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (interactive) {
      const rect = e.currentTarget.getBoundingClientRect();
      setCoords({
        x: e.clientX - rect.left,
        y: e.clientY - rect.top,
        active: true,
      });
    }
    onMouseMove?.(e);
  };

  return (
    <motion.div
      whileHover={interactive ? { y: -3, scale: 1.006 } : undefined}
      transition={{ type: 'spring', stiffness: 380, damping: 26 }}
      onMouseMove={handleMouseMove}
      onMouseLeave={() => setCoords((prev) => ({ ...prev, active: false }))}
      className={clsx(
        'group relative overflow-hidden glass-panel rounded-[16px] transition-[box-shadow,border-color] duration-200',
        interactive &&
          'hover:border-cardinal/35 hover:shadow-[inset_0_1.5px_0_rgba(255,255,255,1),0_22px_44px_-14px_rgba(15,23,42,0.12),0_6px_16px_-4px_rgba(200,16,46,0.11)]',
        className
      )}
      {...(rest as any)}
    >
      {interactive && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 transition-opacity duration-300"
          style={{
            opacity: coords.active ? 1 : 0,
            background: `radial-gradient(280px circle at ${coords.x}px ${coords.y}px, ${GLOW_COLORS[accentColor]}, transparent 75%)`,
          }}
        />
      )}
      <div className="relative z-10">{children}</div>
    </motion.div>
  );
};

/**
 * Tactile Porcelain-White 3D Card with spring-driven perspective tilt, Z-depth layers,
 * specular light glaze, and optional subtle ambient 3D levitation.
 */
interface Spatial3DCardProps {
  children: React.ReactNode;
  className?: string;
  innerClassName?: string;
  maxTilt?: number;
  ambientFloat?: boolean;
  accentColor?: 'cardinal' | 'teal' | 'amber' | 'slate';
  onClick?: () => void;
  onMouseEnter?: () => void;
}

const GLARE_ACCENTS = {
  cardinal: 'rgba(200, 16, 46, 0.08)',
  teal: 'rgba(31, 122, 92, 0.09)',
  amber: 'rgba(217, 119, 6, 0.09)',
  slate: 'rgba(15, 23, 42, 0.05)',
};

export const Spatial3DCard: React.FC<Spatial3DCardProps> = ({
  children,
  className = '',
  innerClassName = '',
  maxTilt = 6.5,
  ambientFloat = false,
  accentColor = 'cardinal',
  onClick,
  onMouseEnter,
}) => {
  const cardRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState(false);
  const [glarePos, setGlarePos] = useState({ x: 50, y: 30 });

  const normX = useMotionValue(0);
  const normY = useMotionValue(0);

  const springConfig = { stiffness: 210, damping: 22, mass: 0.65 };
  const smoothX = useSpring(normX, springConfig);
  const smoothY = useSpring(normY, springConfig);

  const rotateY = useTransform(smoothX, [-1, 1], [-maxTilt, maxTilt]);
  const rotateX = useTransform(smoothY, [-1, 1], [maxTilt, -maxTilt]);

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const el = cardRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const rx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    const ry = ((e.clientY - rect.top) / rect.height) * 2 - 1;
    normX.set(rx);
    normY.set(ry);
    setGlarePos({
      x: ((e.clientX - rect.left) / rect.width) * 100,
      y: ((e.clientY - rect.top) / rect.height) * 100,
    });
  };

  const handlePointerLeave = () => {
    setHovered(false);
    normX.set(0);
    normY.set(0);
    setGlarePos({ x: 50, y: 25 });
  };

  return (
    <div style={{ perspective: '1150px' }} className={clsx('h-full', className)}>
      <motion.div
        ref={cardRef}
        onPointerMove={handlePointerMove}
        onPointerEnter={() => {
          setHovered(true);
          onMouseEnter?.();
        }}
        onPointerLeave={handlePointerLeave}
        onClick={onClick}
        style={{
          rotateX,
          rotateY,
          transformStyle: 'preserve-3d',
        }}
        animate={
          ambientFloat && !hovered
            ? {
                y: [0, -5, 0, -3, 0],
                rotateZ: [0, 0.35, 0, -0.35, 0],
              }
            : {
                y: hovered ? -4 : 0,
                scale: hovered ? 1.014 : 1,
                rotateZ: 0,
              }
        }
        transition={
          ambientFloat && !hovered
            ? { duration: 6.5, repeat: Infinity, ease: 'easeInOut' }
            : { duration: 0.28, ease: [0.16, 1, 0.3, 1] }
        }
        className={clsx(
          'relative h-full rounded-[20px]',
          'bg-gradient-to-br from-white via-[#FFFFFF] to-[#F9FAFC]',
          'border border-white/95 ring-1 ring-slate-200/80',
          'backdrop-blur-xl transition-shadow duration-300',
          hovered
            ? 'shadow-[inset_0_1.5px_0_rgba(255,255,255,1),0_28px_56px_-16px_rgba(15,23,42,0.13),0_10px_24px_-6px_rgba(200,16,46,0.11)] ring-cardinal/30'
            : 'shadow-[inset_0_1.5px_0_rgba(255,255,255,1),0_16px_38px_-14px_rgba(15,23,42,0.08),0_3px_10px_-2px_rgba(15,23,42,0.04)]',
          onClick && 'cursor-pointer',
          innerClassName
        )}
      >
        {/* Clipped decorative specular sheen so parent can maintain true preserve-3d Z-depth */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit]">
          <div
            className="absolute inset-0 transition-opacity duration-300"
            style={{
              opacity: hovered ? 1 : 0.45,
              background: `radial-gradient(360px circle at ${glarePos.x}% ${glarePos.y}%, ${GLARE_ACCENTS[accentColor]}, rgba(255,255,255,0) 70%)`,
            }}
          />
          <div className="absolute inset-x-4 top-0 h-[1.5px] bg-gradient-to-r from-transparent via-white to-transparent opacity-95" />
        </div>
        <div className="relative z-10 h-full" style={{ transform: 'translateZ(18px)' }}>
          {children}
        </div>
      </motion.div>
    </div>
  );
};

/**
 * Smooth cubic-out numeric ticker for clinical KPI telemetry.
 */
export const AnimatedCounter: React.FC<{ value: number | string; className?: string }> = ({
  value,
  className = '',
}) => {
  const numeric = typeof value === 'number' ? value : Number(value);
  const isNum = typeof value === 'number' || (typeof value === 'string' && value.trim() !== '' && !Number.isNaN(numeric));
  const [display, setDisplay] = useState<number>(isNum ? 0 : 0);

  useEffect(() => {
    if (!isNum) return;
    let frame = 0;
    const start = performance.now();
    const duration = 650;
    const target = numeric;
    const isFloat = !Number.isInteger(target);

    const step = (now: number) => {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = target * eased;
      setDisplay(isFloat ? Number(current.toFixed(1)) : Math.round(current));
      if (progress < 1) {
        frame = window.requestAnimationFrame(step);
      }
    };
    frame = window.requestAnimationFrame(step);
    return () => window.cancelAnimationFrame(frame);
  }, [numeric, isNum]);

  if (!isNum) {
    return <span className={clsx('tabular-nums', className)}>{value}</span>;
  }

  return <span className={clsx('tabular-nums', className)}>{display}</span>;
};

/**
 * Apple Health-inspired animated SVG concentric telemetry ring.
 */
export const TelemetryRing: React.FC<{
  percent: number;
  size?: number;
  strokeWidth?: number;
  color?: string;
  trackColor?: string;
  label?: string;
}> = ({
  percent,
  size = 52,
  strokeWidth = 5,
  color = '#C8102E',
  trackColor = '#E6E6E9',
  label,
}) => {
  const clamped = Math.max(0, Math.min(100, percent));
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - clamped / 100);

  return (
    <div className="relative inline-flex items-center justify-center shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={trackColor}
          strokeWidth={strokeWidth}
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 0.9, ease: [0.16, 1, 0.3, 1] }}
        />
      </svg>
      {label !== undefined && (
        <span className="absolute text-[10px] font-bold font-mono text-graphite tabular-nums">
          {label}
        </span>
      )}
    </div>
  );
};

/**
 * Bento telemetry stat card used across Doctor and Admin dashboards.
 */
interface BentoStatCardProps {
  label: string;
  value: number | string;
  subtitle?: string;
  icon: React.ComponentType<{ className?: string }>;
  tone?: 'cardinal' | 'teal' | 'amber' | 'blue' | 'slate';
  ringPercent?: number;
  ringLabel?: string;
  footerAction?: React.ReactNode;
  index?: number;
}

const TONE_MAP = {
  cardinal: {
    iconWrap: 'bg-blush text-cardinal border-red-200/70',
    valueText: 'text-cardinal',
    ring: '#C8102E',
    spotlight: 'cardinal' as const,
  },
  teal: {
    iconWrap: 'bg-emerald-50 text-[#1F7A5C] border-emerald-200/70',
    valueText: 'text-graphite',
    ring: '#1F7A5C',
    spotlight: 'teal' as const,
  },
  amber: {
    iconWrap: 'bg-amber-50 text-[#B7791F] border-amber-200/70',
    valueText: 'text-graphite',
    ring: '#B7791F',
    spotlight: 'amber' as const,
  },
  blue: {
    iconWrap: 'bg-blue-50 text-blue-700 border-blue-200/70',
    valueText: 'text-graphite',
    ring: '#2563EB',
    spotlight: 'slate' as const,
  },
  slate: {
    iconWrap: 'bg-snow text-graphite border-hairline',
    valueText: 'text-graphite',
    ring: '#25272D',
    spotlight: 'slate' as const,
  },
};

export const BentoStatCard: React.FC<BentoStatCardProps> = ({
  label,
  value,
  subtitle,
  icon: Icon,
  tone = 'slate',
  ringPercent,
  ringLabel,
  footerAction,
  index = 0,
}) => {
  const styles = TONE_MAP[tone];

  return (
    <motion.div
      initial={{ opacity: 0, y: 12, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.35, delay: Math.min(index * 0.05, 0.3), ease: [0.16, 1, 0.3, 1] }}
      className="h-full"
    >
      <Spatial3DCard
        maxTilt={7}
        accentColor={styles.spotlight}
        innerClassName="!rounded-[16px] p-4 sm:p-5 flex flex-col justify-between"
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-graphite-muted block">
              {label}
            </span>
            <div className={clsx('text-2xl sm:text-[28px] font-bold font-heading mt-1.5 leading-none', styles.valueText)}>
              <AnimatedCounter value={value} />
            </div>
          </div>

          {typeof ringPercent === 'number' ? (
            <TelemetryRing percent={ringPercent} color={styles.ring} size={46} strokeWidth={4.5} label={ringLabel} />
          ) : (
            <div className={clsx('w-9 h-9 rounded-[10px] border flex items-center justify-center shrink-0 transition-transform duration-200 group-hover:scale-110 shadow-subtle', styles.iconWrap)}>
              <Icon className="w-4 h-4" />
            </div>
          )}
        </div>

        {(subtitle || footerAction) && (
          <div className="mt-3 pt-2.5 border-t border-hairline/70 flex items-center justify-between gap-2">
            {subtitle && <span className="text-[11px] text-graphite-muted leading-tight">{subtitle}</span>}
            {footerAction}
          </div>
        )}
      </Spatial3DCard>
    </motion.div>
  );
};

/**
 * Precision skeleton shimmer grid for async workspace fetches.
 */
export const LuxurySkeletonGrid: React.FC<{ count?: number; columns?: string }> = ({
  count = 4,
  columns = 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4',
}) => (
  <div className={clsx('grid gap-4', columns)}>
    {Array.from({ length: count }).map((_, idx) => (
      <div key={idx} className="glass-panel rounded-[14px] p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="h-3 w-24 rounded-full skeleton-shimmer" />
          <div className="h-8 w-8 rounded-[10px] skeleton-shimmer" />
        </div>
        <div className="h-7 w-16 rounded-[8px] skeleton-shimmer" />
        <div className="h-2.5 w-32 rounded-full skeleton-shimmer" />
      </div>
    ))}
  </div>
);

/**
 * Refined empty state box with subtle icon halo and call-to-action slot.
 */
export const LuxuryEmptyState: React.FC<{
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon: Icon, title, description, action }) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
    className="glass-panel rounded-[14px] py-12 px-6 text-center flex flex-col items-center justify-center"
  >
    <div className="w-12 h-12 rounded-2xl bg-blush/80 border border-red-200/70 text-cardinal flex items-center justify-center mb-3 shadow-[0_10px_22px_-8px_rgba(200,16,46,0.28)]">
      <Icon className="w-5 h-5" />
    </div>
    <h4 className="text-sm font-bold font-heading text-graphite">{title}</h4>
    <p className="text-xs text-graphite-muted mt-1 max-w-md leading-relaxed">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </motion.div>
);
