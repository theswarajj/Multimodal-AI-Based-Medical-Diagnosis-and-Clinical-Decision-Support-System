import React, { ButtonHTMLAttributes } from 'react';
import clsx from 'clsx';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'premium' | 'secondary' | 'ghost' | 'outline' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  isLoading?: boolean;
}

export const Button: React.FC<ButtonProps> = ({
  children,
  variant = 'primary',
  size = 'md',
  isLoading = false,
  className = '',
  disabled,
  ...props
}) => {
  const baseStyles =
    'group relative overflow-hidden inline-flex items-center justify-center font-semibold tracking-[-0.01em] transition-all duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] rounded-[10px] select-none disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cardinal focus-visible:ring-offset-2 active:translate-y-[1px] active:scale-[0.975]';

  const variants = {
    primary:
      'bg-gradient-to-br from-[#D91636] via-[#C8102E] to-[#980920] text-porcelain border border-[#FF7A91]/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.34),inset_0_-1.5px_0_rgba(0,0,0,0.22),0_6px_16px_-3px_rgba(200,16,46,0.36),0_2px_4px_rgba(15,23,42,0.12)] hover:-translate-y-[1.5px] hover:from-[#E31A3C] hover:via-[#D11130] hover:to-[#A40B23] hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.42),inset_0_-1.5px_0_rgba(0,0,0,0.22),0_12px_26px_-4px_rgba(200,16,46,0.48),0_4px_10px_-2px_rgba(15,23,42,0.14)]',
    premium:
      'bg-gradient-to-r from-[#8F061D] via-[#C8102E] to-[#E11D48] text-porcelain border border-[#FF9EB0]/45 ring-1 ring-[#7F061A]/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.42),inset_0_-2px_0_rgba(0,0,0,0.24),0_10px_24px_-4px_rgba(200,16,46,0.46),0_3px_8px_-1px_rgba(15,23,42,0.16)] hover:-translate-y-[2px] hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.5),inset_0_-2px_0_rgba(0,0,0,0.24),0_16px_34px_-4px_rgba(200,16,46,0.56),0_6px_14px_-2px_rgba(15,23,42,0.18)]',
    secondary:
      'bg-gradient-to-b from-white via-[#FBFBFC] to-[#EFF1F5] text-graphite border border-[#D9DCE3] shadow-[inset_0_1px_0_rgba(255,255,255,1),inset_0_-1.5px_0_rgba(15,23,42,0.06),0_3px_8px_-2px_rgba(15,23,42,0.07)] hover:-translate-y-[1.5px] hover:border-cardinal/40 hover:text-cardinal hover:shadow-[inset_0_1px_0_rgba(255,255,255,1),0_8px_18px_-4px_rgba(200,16,46,0.16)]',
    outline:
      'bg-gradient-to-b from-white/95 to-[#F7F8FA]/95 backdrop-blur-sm text-graphite border border-[#D5D8DF] shadow-[inset_0_1px_0_rgba(255,255,255,0.98),inset_0_-1px_0_rgba(15,23,42,0.05),0_2px_6px_-1px_rgba(15,23,42,0.06)] hover:-translate-y-[1.5px] hover:border-cardinal/50 hover:from-white hover:to-[#FFF3F5] hover:text-cardinal hover:shadow-[inset_0_1px_0_rgba(255,255,255,1),0_8px_20px_-4px_rgba(200,16,46,0.18)]',
    ghost:
      'text-graphite-muted border border-transparent hover:text-graphite hover:bg-white/90 hover:border-hairline hover:shadow-[0_2px_8px_-2px_rgba(15,23,42,0.08)] hover:-translate-y-[0.5px]',
    danger:
      'bg-gradient-to-br from-[#E11D48] via-[#C8102E] to-[#880A1E] text-porcelain border border-[#FF8FA3]/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.32),inset_0_-1.5px_0_rgba(0,0,0,0.22),0_6px_16px_-3px_rgba(200,16,46,0.38)] hover:-translate-y-[1.5px] hover:shadow-[0_12px_26px_-4px_rgba(200,16,46,0.48)]',
  };

  const sizes = {
    sm: 'text-xs px-3.5 py-1.5 h-8',
    md: 'text-sm px-4 py-2 h-9',
    lg: 'text-base px-5 py-2.5 h-11',
  };

  return (
    <button
      className={clsx(baseStyles, variants[variant], sizes[size], className)}
      disabled={disabled || isLoading}
      {...props}
    >
      {/* Dynamic specular light sheen sweep across every non-ghost button */}
      {variant !== 'ghost' && (
        <span
          aria-hidden="true"
          className={clsx(
            'pointer-events-none absolute inset-y-0 -left-full w-1/2 -skew-x-12 transition-transform duration-700 ease-out group-hover:translate-x-[340%]',
            variant === 'outline' || variant === 'secondary'
              ? 'bg-gradient-to-r from-transparent via-cardinal/10 to-transparent'
              : 'bg-gradient-to-r from-transparent via-white/25 to-transparent'
          )}
        />
      )}

      {isLoading ? (
        <span className="relative z-10 flex items-center gap-2">
          <svg
            className="animate-spin h-4 w-4 text-current"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            aria-hidden="true"
          >
            <circle
              className="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="4"
            />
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
    </button>
  );
};
