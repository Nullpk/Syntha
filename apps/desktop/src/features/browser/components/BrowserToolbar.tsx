import React from 'react';
import { 
  ArrowLeft, 
  ArrowRight, 
  RotateCw, 
  Plus, 
  Lock, 
  ShieldAlert, 
  UserCheck, 
  Bot, 
  Power, 
  Loader2 
} from 'lucide-react';
import type { BrowserStatus, BrowserControlMode } from '../types/browser';

interface BrowserToolbarProps {
  status: BrowserStatus | null;
  urlInput: string;
  setUrlInput: (val: string) => void;
  onNavigate: (url: string) => void;
  onBack: () => void;
  onForward: () => void;
  onReload: () => void;
  onNewTab: () => void;
  onLaunch: () => void;
  onClose: () => void;
  onToggleControlMode: () => void;
  isNavigating: boolean;
}

export function BrowserToolbar({
  status,
  urlInput,
  setUrlInput,
  onNavigate,
  onBack,
  onForward,
  onReload,
  onNewTab,
  onLaunch,
  onClose,
  onToggleControlMode,
  isNavigating
}: BrowserToolbarProps) {
  const isRunning = Boolean(status?.running);
  const mode = status?.mode || 'AGENT_CONTROL';

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (urlInput.trim()) {
      onNavigate(urlInput.trim());
    }
  };

  return (
    <div className="h-12 border-b border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 flex items-center justify-between gap-3 shrink-0 select-none">
      {/* Navigation Controls */}
      <div className="flex items-center gap-1">
        <button
          onClick={onBack}
          disabled={!isRunning || isNavigating}
          className="p-1.5 rounded hover:bg-[var(--bg-hover)] disabled:opacity-40 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
          title="Back"
        >
          <ArrowLeft className="w-4 h-4" />
        </button>
        <button
          onClick={onForward}
          disabled={!isRunning || isNavigating}
          className="p-1.5 rounded hover:bg-[var(--bg-hover)] disabled:opacity-40 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
          title="Forward"
        >
          <ArrowRight className="w-4 h-4" />
        </button>
        <button
          onClick={onReload}
          disabled={!isRunning || isNavigating}
          className="p-1.5 rounded hover:bg-[var(--bg-hover)] disabled:opacity-40 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
          title="Reload"
        >
          {isNavigating ? <Loader2 className="w-4 h-4 animate-spin text-[var(--accent-primary)]" /> : <RotateCw className="w-4 h-4" />}
        </button>
      </div>

      {/* Address Bar */}
      <form onSubmit={handleSubmit} className="flex-1 max-w-2xl relative flex items-center">
        <div className="absolute left-2.5 flex items-center pointer-events-none text-[var(--text-muted)]">
          <Lock className="w-3.5 h-3.5 text-emerald-500" />
        </div>
        <input
          type="text"
          value={urlInput}
          onChange={(e) => setUrlInput(e.target.value)}
          placeholder={isRunning ? "Enter web address or search query..." : "Browser offline. Click Launch to start."}
          disabled={!isRunning}
          className="w-full h-8 pl-8 pr-16 bg-[var(--bg-input)] border border-[var(--border-subtle)] rounded-md text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:outline-none focus:border-[var(--accent-primary)] transition"
        />
        <div className="absolute right-1.5 flex items-center">
          <button
            type="submit"
            disabled={!isRunning || !urlInput.trim()}
            className="px-2 py-0.5 text-[10px] font-medium rounded bg-[var(--bg-hover)] hover:bg-[var(--bg-active)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] disabled:opacity-40 transition"
          >
            Go
          </button>
        </div>
      </form>

      {/* Mode Status Pill & Takeover */}
      <div className="flex items-center gap-2">
        <button
          onClick={onNewTab}
          disabled={!isRunning}
          className="p-1.5 rounded hover:bg-[var(--bg-hover)] disabled:opacity-40 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition flex items-center gap-1 text-xs"
          title="New Tab"
        >
          <Plus className="w-4 h-4" />
        </button>

        {isRunning && (
          <button
            onClick={onToggleControlMode}
            className={`px-2.5 py-1 rounded text-xs font-medium flex items-center gap-1.5 transition border ${
              mode === 'APPROVAL_REQUIRED'
                ? 'bg-amber-500/10 border-amber-500/30 text-amber-400 animate-pulse'
                : mode === 'USER_CONTROL'
                ? 'bg-blue-500/10 border-blue-500/30 text-blue-400'
                : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
            }`}
            title="Click to toggle between Agent Control and Human Takeover"
          >
            {mode === 'APPROVAL_REQUIRED' ? (
              <>
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>Approval Needed</span>
              </>
            ) : mode === 'USER_CONTROL' ? (
              <>
                <UserCheck className="w-3.5 h-3.5" />
                <span>User Takeover</span>
              </>
            ) : (
              <>
                <Bot className="w-3.5 h-3.5" />
                <span>Agent Control</span>
              </>
            )}
          </button>
        )}

        {/* Engine Power Launch/Stop */}
        <button
          onClick={isRunning ? onClose : onLaunch}
          className={`px-2.5 py-1 rounded text-xs font-medium flex items-center gap-1.5 transition ${
            isRunning
              ? 'bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/20'
              : 'bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--text-inverse)]'
          }`}
          title={isRunning ? "Close Browser Session" : "Launch Autonomous Browser Engine"}
        >
          <Power className="w-3.5 h-3.5" />
          <span>{isRunning ? "Close" : "Launch"}</span>
        </button>
      </div>
    </div>
  );
}
