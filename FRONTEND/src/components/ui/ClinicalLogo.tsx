import React from 'react';
import { motion } from 'framer-motion';
import { Heart3DCanvas } from './Heart3DCanvas';

export interface ClinicalLogoProps {
  size?: 'sm' | 'md' | 'lg' | 'xl' | 'hero';
  mode?: 'idle' | 'loop' | 'repeat-2';
  showText?: boolean;
  showStethoscope?: boolean;
  onCycleComplete?: () => void;
  className?: string;
  subtitle?: string;
}

const sizeConfig = {
  sm: { icon: 38, text: 'text-sm', sub: 'text-[9px]', orbitals: false },
  md: { icon: 58, text: 'text-base', sub: 'text-[10px]', orbitals: false },
  lg: { icon: 96, text: 'text-xl', sub: 'text-xs', orbitals: true },
  xl: { icon: 144, text: 'text-2xl', sub: 'text-sm', orbitals: true },
  hero: { icon: 224, text: 'text-3xl', sub: 'text-base', orbitals: true },
};

export const ClinicalLogo: React.FC<ClinicalLogoProps> = ({
  size = 'md',
  mode = 'idle',
  showText = false,
  showStethoscope = true,
  onCycleComplete,
  className = '',
  subtitle,
}) => {
  const { icon, text, sub, orbitals } = sizeConfig[size];
  const isHero = size === 'lg' || size === 'xl' || size === 'hero';

  return (
    <div className={`inline-flex items-center gap-3 select-none ${className}`}>
      {/* Ultra-Premium 3D Sculpted Ruby Heart Emblem */}
      <div className="relative flex items-center justify-center shrink-0">
        {/* Soft Ambient Crimson Halo Pulse synchronized with slow cardiac rhythm */}
        <motion.div
          className={`absolute rounded-full pointer-events-none ${
            isHero
              ? '-inset-5 bg-gradient-to-tr from-cardinal/25 via-rose-400/15 to-transparent blur-2xl'
              : '-inset-1.5 bg-cardinal/15 blur-md'
          }`}
          initial={{ scale: 0.9, opacity: 0.25 }}
          animate={{
            scale: [0.92, 1.18, 0.98, 1.10, 0.92],
            opacity: isHero ? [0.3, 0.72, 0.42, 0.58, 0.3] : [0.2, 0.55, 0.3, 0.44, 0.2],
          }}
          transition={{
            duration: mode === 'repeat-2' ? 2.0 : 2.3,
            repeat: mode === 'repeat-2' ? 2 : Infinity,
            times: [0, 0.14, 0.23, 0.32, 1],
            ease: 'easeInOut',
          }}
        />

        {/* Delicate Concentric Pulse Ripple for Hero & Loading States */}
        {(isHero || mode === 'loop') && (
          <motion.div
            className="absolute inset-0 rounded-full border border-cardinal/30 pointer-events-none"
            initial={{ scale: 0.85, opacity: 0 }}
            animate={{
              scale: [0.88, 1.38],
              opacity: [0.55, 0],
            }}
            transition={{
              duration: mode === 'repeat-2' ? 2.0 : 2.3,
              repeat: mode === 'repeat-2' ? 2 : Infinity,
              ease: [0.16, 1, 0.3, 1],
            }}
          />
        )}

        {/* Real-Time Three.js PBR Studio-Lit 3D Heart + Articulated 3D Stethoscope */}
        <Heart3DCanvas
          pixelSize={icon}
          mode={mode}
          showOrbitals={orbitals}
          showStethoscope={showStethoscope}
          onCycleComplete={onCycleComplete}
          className="relative z-10 drop-shadow-[0_6px_14px_rgba(200,16,46,0.28)]"
        />
      </div>

      {/* Optional Wordmark */}
      {showText && (
        <div className="flex flex-col">
          <div className="flex items-center gap-1.5 leading-none">
            <span className={`font-heading font-bold text-graphite tracking-tight ${text}`}>
              ClinicalLens
            </span>
            <motion.span
              animate={{ scale: [1, 1.35, 1], opacity: [0.75, 1, 0.75] }}
              transition={{ duration: 2.3, repeat: Infinity, ease: 'easeInOut' }}
              className="w-1.5 h-1.5 rounded-full bg-cardinal inline-block shadow-[0_0_6px_rgba(200,16,46,0.6)]"
            />
          </div>
          {subtitle && (
            <span className={`font-body text-graphite-muted mt-1 leading-tight tracking-normal ${sub}`}>
              {subtitle}
            </span>
          )}
        </div>
      )}
    </div>
  );
};
