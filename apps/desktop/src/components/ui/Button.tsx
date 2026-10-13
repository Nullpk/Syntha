import React from 'react';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'xs' | 'sm' | 'md';
  icon?: React.ReactNode;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'secondary', size = 'sm', icon, children, disabled, ...props }, ref) => {
    const baseClasses =
      'inline-flex items-center justify-center font-medium transition-all duration-150 select-none outline-none focus-visible:ring-1 focus-visible:ring-[var(--accent-primary)] disabled:opacity-40 disabled:pointer-events-none cursor-pointer';

    const sizeClasses = {
      xs: 'text-[11px] h-6 px-2 gap-1 rounded-[var(--radius-xs)]',
      sm: 'text-[12px] h-7 px-2.5 gap-1.5 rounded-[var(--radius-sm)]',
      md: 'text-[13px] h-8.5 px-3.5 gap-2 rounded-[var(--radius-md)]',
    }[size];

    const variantClasses = {
      primary:
        'bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-white shadow-sm border border-transparent',
      secondary:
        'bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-subtle)] active:bg-[var(--bg-active)]',
      ghost:
        'bg-transparent hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-transparent',
      danger:
        'bg-[var(--status-error-bg)] hover:bg-[var(--status-error)] hover:text-white text-[var(--status-error)] border border-[var(--status-error-bg)]',
    }[variant];

    return (
      <button
        ref={ref}
        disabled={disabled}
        className={cn(baseClasses, sizeClasses, variantClasses, className)}
        {...props}
      >
        {icon && <span className="shrink-0 flex items-center">{icon}</span>}
        {children && <span>{children}</span>}
      </button>
    );
  }
);
Button.displayName = 'Button';
