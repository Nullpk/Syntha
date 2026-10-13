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
}

export function StatusBar({
  backendConnected,
  activeModel,
  activeTasksCount,
  isTrainingActive,
  isVisionActive,
  isVoiceActive
}: StatusBarProps) {
  return (
    <footer className="h-6 bg-[var(--bg-sidebar)] border-t border-[var(--border-subtle)] px-3 flex items-center justify-between text-[11px] text-[var(--text-muted)] select-none shrink-0 z-10">
      <div className="flex items-center gap-4">
        {/* Backend health */}
        <div className="flex items-center gap-1.5">
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              backendConnected ? 'bg-[var(--status-success)]' : 'bg-[var(--status-error)]'
            }`}
          />
          <span className="font-mono text-[10px]">
            {backendConnected ? '127.0.0.1:8000' : 'Disconnected'}
          </span>
        </div>

        {/* Local model */}
        <div className="flex items-center gap-1">
          <Cpu size={12} className="text-[var(--text-muted)]" />
          <span className="font-mono text-[10px] text-[var(--text-secondary)]">{activeModel}</span>
        </div>

        {/* Active agent tasks */}
        {activeTasksCount > 0 && (
          <div className="flex items-center gap-1 text-[var(--accent-primary)] font-medium">
            <Activity size={12} className="animate-spin" />
            <span>{activeTasksCount} Agent Task{activeTasksCount > 1 ? 's' : ''} Active</span>
          </div>
        )}

        {/* Forge training */}
        {isTrainingActive && (
          <div className="flex items-center gap-1 text-[var(--status-warning)] font-medium">
            <Cpu size={12} className="animate-pulse" />
            <span>Training Active (QLoRA)</span>
          </div>
        )}
      </div>

      <div className="flex items-center gap-4">
        {isVisionActive && (
          <span className="text-[10px] text-[var(--accent-primary)] flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--accent-primary)] animate-ping" />
            Vision Stream (xcap)
          </span>
        )}

        {isVoiceActive && (
          <span className="text-[10px] text-[var(--status-error)] flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--status-error)]" />
            Omni Voice Realtime
          </span>
        )}

        {/* Security & Isolation */}
        <div className="flex items-center gap-1 text-[var(--text-secondary)]">
          <ShieldCheck size={12} className="text-[var(--status-success)]" />
          <span>Local-First Encrypted</span>
        </div>
      </div>
    </footer>
  );
}
