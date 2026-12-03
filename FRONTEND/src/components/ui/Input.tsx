import React, { InputHTMLAttributes, forwardRef } from 'react';
import clsx from 'clsx';

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  helperText?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ label, error, helperText, className = '', id, ...props }, ref) => {
    const inputId = id || props.name || Math.random().toString(36).substring(2, 9);

    return (
      <div className="w-full flex flex-col gap-1.5">
        {label && (
          <label
            htmlFor={inputId}
            className="text-xs font-semibold text-graphite flex items-center justify-between"
          >
            <span>{label}</span>
          </label>
        )}
        <input
          id={inputId}
          ref={ref}
          className={clsx(
            'w-full px-3.5 py-2 text-sm bg-gradient-to-b from-white to-[#FAFAFC] text-graphite rounded-[8px] border transition-all duration-200 shadow-[inset_0_1px_2px_rgba(15,23,42,0.03)]',
            'placeholder:text-graphite-light',
            'focus:outline-none focus:border-cardinal focus:bg-white focus:ring-2 focus:ring-cardinal/20 focus:shadow-[0_4px_14px_-4px_rgba(200,16,46,0.16)]',
            error
              ? 'border-cardinal focus:border-cardinal'
              : 'border-[#DCE0E8] hover:border-graphite-light',
            'disabled:bg-snow disabled:text-graphite-subtle disabled:cursor-not-allowed',
            className
          )}
          {...props}
        />
        {error ? (
          <p className="text-xs text-cardinal font-medium mt-0.5">{error}</p>
        ) : helperText ? (
          <p className="text-xs text-graphite-muted mt-0.5">{helperText}</p>
        ) : null}
      </div>
    );
  }
);

Input.displayName = 'Input';
