import React from 'react';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'outline' | 'danger';
  size?: 'xs' | 'sm' | 'md' | 'lg';
  icon?: React.ReactNode;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'secondary', size = 'sm', icon, children, disabled, ...props }, ref) => {
    const baseClasses =
      'inline-flex items-center justify-center font-medium tracking-[-0.01em] select-none outline-none focus-visible:ring-1 focus-visible:ring-[var(--accent-primary)] focus-visible:ring-offset-1 focus-visible:ring-offset-[var(--bg-main)] disabled:opacity-40 disabled:pointer-events-none cursor-pointer transition-all duration-150 ease-out active:scale-[0.98]';

    const sizeClasses = {
      xs: 'text-[11px] h-6 px-2 gap-1 rounded-[5px] leading-none',
      sm: 'text-[12px] h-7 px-2.5 gap-1.5 rounded-[var(--radius-sm)] leading-none',
      md: 'text-[13px] h-8 px-3 gap-2 rounded-[var(--radius-sm)] leading-none',
      lg: 'text-[14px] h-9.5 px-3.5 gap-2 rounded-[var(--radius-md)] leading-none',
    }[size];

    const variantClasses = {
      primary:
        'bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-white shadow-[0_1px_2px_rgba(0,0,0,0.22),inset_0_1px_0_rgba(255,255,255,0.18)] border border-[rgba(255,255,255,0.12)] active:bg-[var(--accent-primary)] disabled:bg-[var(--bg-surface)] disabled:text-[var(--text-muted)] disabled:border-[var(--border-subtle)] disabled:shadow-none disabled:opacity-50',
      secondary:
        'bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-subtle)] hover:border-[var(--border-strong)] shadow-[0_1px_2px_rgba(0,0,0,0.12)] active:bg-[var(--bg-active)]',
      ghost:
        'bg-transparent hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-transparent active:bg-[var(--bg-active)]',
      outline:
        'bg-transparent hover:bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border-subtle)] hover:border-[var(--border-strong)] active:bg-[var(--bg-active)]',
      danger:
        'bg-[var(--status-error-bg)] hover:bg-[rgba(239,68,68,0.2)] text-[var(--status-error)] border border-[rgba(239,68,68,0.2)] active:scale-[0.98]',
    }[variant];

    return (
      <button
        ref={ref}
        disabled={disabled}
        className={cn(baseClasses, sizeClasses, variantClasses, className)}
        {...props}
      >
        {icon && <span className="shrink-0 flex items-center leading-none">{icon}</span>}
        {children && <span className="leading-none">{children}</span>}
      </button>
    );
  }
);
Button.displayName = 'Button';
