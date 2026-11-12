import React from 'react';
import { cn } from './Button';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: 'neutral' | 'success' | 'warning' | 'error' | 'accent';
  size?: 'sm' | 'md';
  dot?: boolean;
}

export function Badge({
  variant = 'neutral',
  size = 'sm',
  dot = false,
  className,
  children,
  ...props
}: BadgeProps) {
  const variantStyles = {
    neutral: 'bg-[var(--bg-hover)] text-[var(--text-secondary)] border-[var(--border-subtle)]',
    success: 'bg-[var(--status-success-bg)] text-[var(--status-success)] border-[var(--status-success)]/25',
    warning: 'bg-[var(--status-warning-bg)] text-[var(--status-warning)] border-[var(--status-warning)]/25',
    error: 'bg-[var(--status-error-bg)] text-[var(--status-error)] border-[var(--status-error)]/25',
    accent: 'bg-[var(--accent-subtle)] text-[var(--accent-primary)] border-[var(--accent-border)]',
  }[variant];

  const dotColor = {
    neutral: 'bg-[var(--text-muted)]',
    success: 'bg-[var(--status-success)]',
    warning: 'bg-[var(--status-warning)]',
    error: 'bg-[var(--status-error)]',
    accent: 'bg-[var(--accent-primary)]',
  }[variant];

  const sizeStyles = {
    sm: 'text-[10px] px-1.5 py-0.5 rounded-[var(--radius-xs)] font-medium tracking-tight',
    md: 'text-[11px] px-2 py-0.5 rounded-[var(--radius-sm)] font-medium',
  }[size];

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 border shrink-0 uppercase tracking-wider tabular-nums',
        variantStyles,
        sizeStyles,
        className
      )}
      {...props}
    >
      {dot && <span className={cn('w-1.5 h-1.5 rounded-full shrink-0', dotColor)} />}
      {children}
    </span>
  );
}
