import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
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
    <div
      onMouseMove={handleMouseMove}
      onMouseLeave={() => setCoords((prev) => ({ ...prev, active: false }))}
      className={clsx(
        'relative overflow-hidden glass-panel rounded-[14px] transition-all duration-200 ease-[cubic-bezier(0.16,1,0.3,1)]',
        interactive &&
          'hover:-translate-y-0.5 hover:border-cardinal/30 hover:shadow-[inset_0_1px_0_rgba(255,255,255,1),0_20px_40px_-14px_rgba(15,23,42,0.12),0_4px_14px_-4px_rgba(200,16,46,0.1)]',
        className
      )}
      {...rest}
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
}) => {
  const styles = TONE_MAP[tone];

  return (
    <SpotlightCard accentColor={styles.spotlight} className="p-4 sm:p-5 h-full flex flex-col justify-between">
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
          <div className={clsx('w-9 h-9 rounded-[10px] border flex items-center justify-center shrink-0', styles.iconWrap)}>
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
    </SpotlightCard>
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
