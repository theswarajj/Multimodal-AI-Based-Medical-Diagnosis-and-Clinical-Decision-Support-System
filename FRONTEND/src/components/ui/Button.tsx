import React, { useState, type ButtonHTMLAttributes } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import clsx from 'clsx';

interface ButtonProps
  extends Omit<
    ButtonHTMLAttributes<HTMLButtonElement>,
    'style' | 'onAnimationStart' | 'onDragStart' | 'onDragEnd' | 'onDrag'
  > {
  variant?: 'primary' | 'premium' | 'secondary' | 'ghost' | 'outline' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  isLoading?: boolean;
  style?: React.CSSProperties;
}

export const Button: React.FC<ButtonProps> = ({
  children,
  variant = 'primary',
  size = 'md',
  isLoading = false,
  className = '',
  disabled,
  onPointerMove,
  onPointerLeave,
  onPointerDown,
  ...props
}) => {
  const [spot, setSpot] = useState<{ x: number; y: number; active: boolean }>({
    x: 0,
    y: 0,
    active: false,
  });
  const [ripple, setRipple] = useState<{ x: number; y: number; key: number } | null>(null);

  const isDisabled = Boolean(disabled || isLoading);

  const baseStyles =
    'group relative overflow-hidden inline-flex items-center justify-center font-semibold tracking-[-0.01em] transition-[box-shadow,border-color,background,color] duration-200 rounded-[11px] select-none disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cardinal focus-visible:ring-offset-2 [&_svg]:transition-transform [&_svg]:duration-200';

  const variants = {
    primary:
      'bg-gradient-to-br from-[#D91636] via-[#C8102E] to-[#980920] text-porcelain border border-[#FF7A91]/40 shadow-[inset_0_1px_0_rgba(255,255,255,0.38),inset_0_-1.5px_0_rgba(0,0,0,0.22),0_8px_20px_-4px_rgba(200,16,46,0.38),0_2px_5px_rgba(15,23,42,0.12)] hover:from-[#E51B3E] hover:via-[#D11130] hover:to-[#A40B23] hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.48),inset_0_-1.5px_0_rgba(0,0,0,0.22),0_14px_30px_-4px_rgba(200,16,46,0.52),0_6px_12px_-2px_rgba(15,23,42,0.15)]',
    premium:
      'bg-gradient-to-r from-[#8F061D] via-[#C8102E] to-[#E11D48] text-porcelain border border-[#FF9EB0]/45 ring-1 ring-[#7F061A]/30 shadow-[inset_0_1px_0_rgba(255,255,255,0.46),inset_0_-2px_0_rgba(0,0,0,0.24),0_12px_26px_-4px_rgba(200,16,46,0.48),0_4px_10px_-1px_rgba(15,23,42,0.15)] hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.56),inset_0_-2px_0_rgba(0,0,0,0.24),0_18px_38px_-4px_rgba(200,16,46,0.58),0_8px_16px_-2px_rgba(15,23,42,0.18)]',
    secondary:
      'bg-gradient-to-b from-white via-[#FCFDFE] to-[#F1F3F7] text-graphite border border-[#D9DCE3] shadow-[inset_0_1px_0_rgba(255,255,255,1),inset_0_-1.5px_0_rgba(15,23,42,0.05),0_4px_12px_-3px_rgba(15,23,42,0.08)] hover:border-cardinal/40 hover:text-cardinal hover:shadow-[inset_0_1px_0_rgba(255,255,255,1),0_10px_22px_-4px_rgba(200,16,46,0.16)]',
    outline:
      'bg-gradient-to-b from-white/98 to-[#F7F8FA]/95 backdrop-blur-sm text-graphite border border-[#D5D8DF] shadow-[inset_0_1px_0_rgba(255,255,255,1),inset_0_-1px_0_rgba(15,23,42,0.04),0_4px_10px_-2px_rgba(15,23,42,0.07)] hover:border-cardinal/50 hover:from-white hover:to-[#FFF4F6] hover:text-cardinal hover:shadow-[inset_0_1px_0_rgba(255,255,255,1),0_12px_24px_-5px_rgba(200,16,46,0.18)]',
    ghost:
      'text-graphite-muted border border-transparent hover:text-graphite hover:bg-white/95 hover:border-hairline hover:shadow-[0_4px_12px_-3px_rgba(15,23,42,0.09)]',
    danger:
      'bg-gradient-to-br from-[#E11D48] via-[#C8102E] to-[#880A1E] text-porcelain border border-[#FF8FA3]/40 shadow-[inset_0_1px_0_rgba(255,255,255,0.36),inset_0_-1.5px_0_rgba(0,0,0,0.22),0_8px_18px_-3px_rgba(200,16,46,0.40)] hover:shadow-[0_14px_28px_-4px_rgba(200,16,46,0.52)]',
  };

  const sizes = {
    sm: 'text-xs px-3.5 py-1.5 h-8',
    md: 'text-sm px-4 py-2 h-9',
    lg: 'text-sm sm:text-[15px] px-5 py-2.5 h-11',
  };

  const handleMove = (e: React.PointerEvent<HTMLButtonElement>) => {
    if (!isDisabled) {
      const rect = e.currentTarget.getBoundingClientRect();
      setSpot({ x: e.clientX - rect.left, y: e.clientY - rect.top, active: true });
    }
    onPointerMove?.(e);
  };

  const handleLeave = (e: React.PointerEvent<HTMLButtonElement>) => {
    setSpot((prev) => ({ ...prev, active: false }));
    onPointerLeave?.(e);
  };

  const handleDown = (e: React.PointerEvent<HTMLButtonElement>) => {
    if (!isDisabled) {
      const rect = e.currentTarget.getBoundingClientRect();
      setRipple({ x: e.clientX - rect.left, y: e.clientY - rect.top, key: Date.now() });
    }
    onPointerDown?.(e);
  };

  const isLightSurface = variant === 'outline' || variant === 'secondary' || variant === 'ghost';

  return (
    <motion.button
      whileHover={isDisabled ? undefined : { y: -2, scale: 1.016 }}
      whileTap={isDisabled ? undefined : { y: 0.5, scale: 0.97 }}
      transition={{ type: 'spring', stiffness: 460, damping: 24, mass: 0.58 }}
      onPointerMove={handleMove}
      onPointerLeave={handleLeave}
      onPointerDown={handleDown}
      className={clsx(baseStyles, variants[variant], sizes[size], className)}
      disabled={isDisabled}
      {...(props as any)}
    >
      {/* Interactive cursor-tracked radial glow inside button */}
      {!isDisabled && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 transition-opacity duration-200"
          style={{
            opacity: spot.active ? 1 : 0,
            background: isLightSurface
              ? `radial-gradient(110px circle at ${spot.x}px ${spot.y}px, rgba(200,16,46,0.11), transparent 72%)`
              : `radial-gradient(120px circle at ${spot.x}px ${spot.y}px, rgba(255,255,255,0.28), transparent 70%)`,
          }}
        />
      )}

      {/* Ambient periodic specular shimmer on flagship buttons + crisp hover glide */}
      {(variant === 'premium' || variant === 'primary') && !isDisabled && (
        <motion.span
          aria-hidden="true"
          initial={{ x: '-140%' }}
          animate={{ x: ['-140%', '260%'] }}
          transition={{ duration: 2.2, repeat: Infinity, repeatDelay: 4.5, ease: [0.16, 1, 0.3, 1] }}
          className="pointer-events-none absolute inset-y-0 w-1/3 -skew-x-12 bg-gradient-to-r from-transparent via-white/25 to-transparent"
        />
      )}

      {variant !== 'ghost' && (
        <span
          aria-hidden="true"
          className={clsx(
            'pointer-events-none absolute inset-y-0 -left-full w-1/2 -skew-x-12 transition-transform duration-700 ease-out group-hover:translate-x-[340%]',
            isLightSurface
              ? 'bg-gradient-to-r from-transparent via-cardinal/12 to-transparent'
              : 'bg-gradient-to-r from-transparent via-white/30 to-transparent'
          )}
        />
      )}

      {/* Tactile magnetic press ripple */}
      <AnimatePresence>
        {ripple && (
          <motion.span
            key={ripple.key}
            aria-hidden="true"
            initial={{ scale: 0, opacity: 0.5 }}
            animate={{ scale: 3.4, opacity: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.55, ease: 'easeOut' }}
            onAnimationComplete={() => setRipple(null)}
            style={{ left: ripple.x - 16, top: ripple.y - 16 }}
            className={clsx(
              'pointer-events-none absolute w-8 h-8 rounded-full',
              isLightSurface ? 'bg-cardinal/20' : 'bg-white/35'
            )}
          />
        )}
      </AnimatePresence>

      {isLoading ? (
        <span className="relative z-10 flex items-center gap-2">
          <svg
            className="animate-spin h-4 w-4 text-current"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            aria-hidden="true"
          >
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path
              className="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
            />
          </svg>
          <span>{children}</span>
        </span>
      ) : (
        <span className="relative z-10 inline-flex items-center justify-center">{children}</span>
      )}
    </motion.button>
  );
};
