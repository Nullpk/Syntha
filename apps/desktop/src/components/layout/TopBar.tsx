import React from 'react';
import { Search, Mic, MicOff, Eye, EyeOff, Minus, Square, X, Sparkles, Command } from 'lucide-react';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';

interface TopBarProps {
  title: string;
  onOpenCommandPalette: () => void;
  activeModel: string;
  onChangeModel?: (model: string) => void;
  isOmniVoiceActive: boolean;
  onToggleOmniVoice: () => void;
  isVisionActive: boolean;
  onToggleVision: () => void;
}

export function TopBar({
  title,
  onOpenCommandPalette,
  activeModel,
  isOmniVoiceActive,
  onToggleOmniVoice,
  isVisionActive,
  onToggleVision
}: TopBarProps) {
  const handleMinimize = async () => {
    try {
      await getCurrentWindow().minimize();
    } catch (e) {
      console.warn('Tauri window minimize unavailable in browser preview');
    }
  };

  const handleMaximize = async () => {
    try {
      await getCurrentWindow().toggleMaximize();
    } catch (e) {
      console.warn('Tauri window maximize unavailable in browser preview');
    }
  };

  const handleClose = async () => {
    try {
      await getCurrentWindow().close();
    } catch (e) {
      console.warn('Tauri window close unavailable in browser preview');
    }
  };

  return (
    <header
      data-tauri-drag-region
      className="h-12 bg-[var(--bg-main)] border-b border-[var(--border-subtle)] px-4 flex items-center justify-between shrink-0 select-none z-10"
    >
      {/* Title / Breadcrumb */}
      <div className="flex items-center gap-2.5">
        <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">Nexus</span>
        <span className="text-[11px] text-[var(--border-strong)]">/</span>
        <h1 className="text-[13px] font-semibold text-[var(--text-primary)]">{title}</h1>
      </div>

      {/* Center Search / Command Trigger */}
      <div className="flex-1 max-w-md mx-6">
        <button
          onClick={onOpenCommandPalette}
          className="w-full flex items-center justify-between px-3 py-1.5 bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] border border-[var(--border-subtle)] hover:border-[var(--border-strong)] rounded-[var(--radius-sm)] text-[12px] text-[var(--text-muted)] transition-colors cursor-pointer group shadow-xs"
        >
          <div className="flex items-center gap-2">
            <Search size={13} className="group-hover:text-[var(--text-primary)] transition-colors" />
            <span className="group-hover:text-[var(--text-secondary)]">Search, tasks, models, or command...</span>
          </div>
          <div className="flex items-center gap-1 bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-xs)] px-1.5 py-0.5 text-[10px] font-mono text-[var(--text-muted)]">
            <Command size={10} />
            <span>K</span>
          </div>
        </button>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2">
        {/* Multimodal Vision Toggle */}
        <button
          onClick={onToggleVision}
          className={`px-2 py-1 rounded-[var(--radius-sm)] text-[11px] flex items-center gap-1.5 border transition-colors ${
            isVisionActive
              ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)] border-[var(--accent-border)]'
              : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-transparent hover:bg-[var(--bg-hover)]'
          }`}
          title="Toggle Screen Vision Capture (xcap)"
        >
          {isVisionActive ? <Eye size={13} /> : <EyeOff size={13} />}
          <span className="hidden sm:inline">Vision</span>
        </button>

        {/* Omni Voice Toggle */}
        <button
          onClick={onToggleOmniVoice}
          className={`px-2 py-1 rounded-[var(--radius-sm)] text-[11px] flex items-center gap-1.5 border transition-colors ${
            isOmniVoiceActive
              ? 'bg-[var(--status-error-bg)] text-[var(--status-error)] border-[var(--status-error-bg)] animate-pulse'
              : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-transparent hover:bg-[var(--bg-hover)]'
          }`}
          title="Toggle Real-Time Voice STT/TTS"
        >
          {isOmniVoiceActive ? <Mic size={13} /> : <MicOff size={13} />}
          <span className="hidden sm:inline">Omni Voice</span>
        </button>

        <div className="h-4 w-px bg-[var(--border-subtle)] mx-1" />

        {/* Window Controls */}
        <div className="flex items-center gap-0.5">
          <button
            onClick={handleMinimize}
            className="w-7 h-7 flex items-center justify-center text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] rounded-[var(--radius-xs)] transition-colors"
            title="Minimize"
          >
            <Minus size={13} />
          </button>
          <button
            onClick={handleMaximize}
            className="w-7 h-7 flex items-center justify-center text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] rounded-[var(--radius-xs)] transition-colors"
            title="Maximize"
          >
            <Square size={11} />
          </button>
          <button
            onClick={handleClose}
            className="w-7 h-7 flex items-center justify-center text-[var(--text-muted)] hover:text-white hover:bg-[var(--status-error)] rounded-[var(--radius-xs)] transition-colors"
            title="Close"
          >
            <X size={13} />
          </button>
        </div>
      </div>
    </header>
  );
}
