import React from 'react';
import { Database, ShieldCheck, Activity, Cpu, CheckCircle2, AlertCircle } from 'lucide-react';
import { Badge } from '../ui/Badge';

interface StatusBarProps {
  backendConnected: boolean;
  activeModel: string;
  activeTasksCount: number;
  isTrainingActive: boolean;
  isVisionActive: boolean;
  isVoiceActive: boolean;
  gpuName?: string;
  gpuAvailable?: boolean;
}

export function StatusBar({
  backendConnected,
  activeModel,
  activeTasksCount,
  isTrainingActive,
  isVisionActive,
  isVoiceActive,
  gpuName,
  gpuAvailable
}: StatusBarProps) {
  return (
    <footer className="h-6 bg-[var(--bg-rail)] border-t border-[var(--border-subtle)] px-3 flex items-center justify-between text-[11px] text-[var(--text-muted)] select-none shrink-0 z-10 tabular-nums">
      <div className="flex items-center gap-3">
        {/* Backend health */}
        <div className="flex items-center gap-1.5">
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              backendConnected
                ? 'bg-[var(--status-success)] shadow-[0_0_6px_var(--status-success)]'
                : 'bg-[var(--status-error)]'
            }`}
          />
          <span className="font-mono text-[10px] text-[var(--text-secondary)]">
            {backendConnected ? 'Core Online' : 'Disconnected'}
          </span>
        </div>

        <span className="text-[var(--border-strong)]">|</span>

        {/* Local model */}
        <div className="flex items-center gap-1.5">
          <Cpu size={11} className="text-[var(--accent-primary)]" />
          <span className="font-mono text-[10px] text-[var(--text-secondary)]">{activeModel}</span>
          <span className="text-[9px] font-mono px-1 py-0.2 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[var(--text-muted)]">8k ctx</span>
        </div>

        {/* Dynamic GPU Hardware Indicator */}
        <div
          className={`hidden sm:flex items-center gap-1 px-1.5 py-0.5 rounded-[var(--radius-xs)] ${
            gpuAvailable !== false
              ? 'bg-[var(--status-success)]/10 text-[var(--status-success)] border border-[var(--status-success)]/20'
              : 'bg-[var(--bg-elevated)] text-[var(--text-muted)] border border-[var(--border-subtle)]'
          } text-[10px] font-mono`}
          title={gpuAvailable !== false ? `Hardware Acceleration Active: ${gpuName || 'GPU'}` : 'Running on CPU'}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              gpuAvailable !== false ? 'bg-[var(--status-success)] animate-pulse' : 'bg-[var(--text-muted)]'
            }`}
          />
          <span>GPU: {gpuName || 'Detecting...'}</span>
        </div>

        {/* Active agent tasks */}
        {activeTasksCount > 0 && (
          <div className="hidden sm:flex items-center gap-1 text-[var(--accent-primary)] font-medium">
            <Activity size={12} className="animate-spin" />
            <span>{activeTasksCount} Active</span>
          </div>
        )}

        {/* Forge training */}
        {isTrainingActive && (
          <div className="hidden md:flex items-center gap-1 text-[var(--status-warning)] font-medium">
            <Cpu size={12} className="animate-pulse" />
            <span>Training Active (QLoRA)</span>
          </div>
        )}
      </div>

      <div className="flex items-center gap-2 sm:gap-4">
        {isVisionActive && (
          <span className="text-[10px] text-[var(--accent-primary)] hidden md:flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--accent-primary)] animate-ping" />
            Vision (xcap)
          </span>
        )}

        {isVoiceActive && (
          <span className="text-[10px] text-[var(--status-error)] flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--status-error)]" />
            Voice Active
          </span>
        )}

        {/* Security & Isolation */}
        <div className="hidden sm:flex items-center gap-1 text-[var(--text-secondary)]">
          <ShieldCheck size={12} className="text-[var(--status-success)]" />
          <span>Encrypted</span>
        </div>
      </div>
    </footer>
  );
}
