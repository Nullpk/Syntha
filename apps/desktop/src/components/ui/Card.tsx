import React from 'react';
import { cn } from './Button';

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  elevated?: boolean;
  glass?: boolean;
  glow?: boolean;
}

export function Card({ elevated = false, glass = false, glow = false, className, children, ...props }: CardProps) {
  return (
    <div
      className={cn(
        'rounded-[var(--radius-md)] border border-[var(--border-subtle)] transition-all duration-150',
        glass
          ? 'nexus-glass'
          : elevated
          ? 'bg-[var(--bg-surface-elevated)] nexus-card-specular'
          : 'bg-[var(--bg-surface)]',
        glow && 'hover:border-[var(--accent-border)] hover:shadow-[0_0_20px_var(--accent-glow)]',
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  icon?: React.ReactNode;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, icon, ...props }, ref) => {
    return (
      <div className="relative flex items-center w-full">
        {icon && (
          <div className="absolute left-2.5 text-[var(--text-muted)] pointer-events-none flex items-center">
            {icon}
          </div>
        )}
        <input
          ref={ref}
          className={cn(
            'w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[var(--text-primary)] placeholder-[var(--text-muted)]',
            'text-[13px] rounded-[var(--radius-sm)] py-1.5 px-3 outline-none transition-colors duration-150',
            'focus:border-[var(--accent-primary)] focus:bg-[var(--bg-main)] focus:ring-1 focus:ring-[var(--accent-primary)]',
            icon ? 'pl-8' : '',
            className
          )}
          {...props}
        />
      </div>
    );
  }
);
Input.displayName = 'Input';
