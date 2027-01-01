import React from 'react';
import { Search, Mic, MicOff, Eye, EyeOff, Minus, Square, X, Command, Menu, GraduationCap, Sparkles } from 'lucide-react';
import { getCurrentWindow } from '@tauri-apps/api/window';

interface TopBarProps {
  title: string;
  onOpenCommandPalette: () => void;
  activeModel: string;
  onChangeModel?: (model: string) => void;
  isOmniVoiceActive: boolean;
  onToggleOmniVoice: () => void;
  isVisionActive: boolean;
  onToggleVision: () => void;
  onToggleSidebar?: () => void;
  isTeacherModeActive?: boolean;
  onToggleTeacherMode?: () => void;
  isTrainingModeActive?: boolean;
  onToggleTrainingMode?: () => void;
}

export function TopBar({
  title,
  onOpenCommandPalette,
  activeModel,
  isOmniVoiceActive,
  onToggleOmniVoice,
  isVisionActive,
  onToggleVision,
  onToggleSidebar,
  isTeacherModeActive = false,
  onToggleTeacherMode,
  isTrainingModeActive = false,
  onToggleTrainingMode
}: TopBarProps) {
  const handleMinimize = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const win = getCurrentWindow();
      await win.minimize();
    } catch (err) {
      console.warn('Tauri window minimize error:', err);
    }
  };

  const handleMaximize = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const win = getCurrentWindow();
      if (typeof win.toggleMaximize === 'function') {
        await win.toggleMaximize();
      } else {
        const isMax = await win.isMaximized();
        if (isMax) {
          await win.unmaximize();
        } else {
          await win.maximize();
        }
      }
    } catch (err) {
      console.warn('Tauri window maximize error:', err);
    }
  };

  const handleClose = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const win = getCurrentWindow();
      await win.close();
    } catch (err) {
      console.warn('Tauri window close error:', err);
    }
  };

  return (
    <header className="h-12 nexus-glass border-b border-[var(--border-subtle)] px-2 sm:px-4 flex items-center justify-between shrink-0 select-none z-10 relative">
      {/* Title / Breadcrumb + Mobile Menu Toggle */}
      <div className="flex items-center gap-2 shrink-0">
        {onToggleSidebar && (
          <button
            onClick={onToggleSidebar}
            className="p-1.5 rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
            title="Toggle navigation sidebar"
          >
            <Menu size={16} />
          </button>
        )}
        <div data-tauri-drag-region className="flex items-center gap-1.5 sm:gap-2 cursor-default">
          <span className="text-[10px] sm:text-[11px] font-mono font-semibold tracking-widest text-[var(--accent-primary)] uppercase hidden xs:inline">
            Syntha
          </span>
          <span className="text-[11px] text-[var(--border-strong)] hidden xs:inline">/</span>
          <h1 className="text-[12px] sm:text-[13px] font-semibold text-[var(--text-primary)] truncate max-w-[120px] sm:max-w-[180px]">
            {title}
          </h1>
          <span className="hidden lg:inline-flex items-center gap-1.5 ml-2 px-2 py-0.5 rounded-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[10px] font-mono text-[var(--text-secondary)]">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--status-success)] shadow-[0_0_6px_var(--status-success)]" />
            {activeModel}
          </span>
        </div>
      </div>

      {/* Middle Window Drag Strip */}
      <div data-tauri-drag-region className="hidden md:block flex-1 h-full mx-2 cursor-default" />

      {/* Center Search / Command Trigger */}
      <div className="flex-1 max-w-xs sm:max-w-md mx-1 sm:mx-4 min-w-0">
        <button
          onClick={onOpenCommandPalette}
          className="w-full flex items-center justify-between px-2.5 py-1.5 bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] border border-[var(--border-subtle)] hover:border-[var(--border-strong)] rounded-[var(--radius-sm)] text-[12px] text-[var(--text-muted)] transition-colors cursor-pointer group shadow-xs truncate"
        >
          <div className="flex items-center gap-2 truncate">
            <Search size={13} className="shrink-0 group-hover:text-[var(--text-primary)] transition-colors" />
            <span className="group-hover:text-[var(--text-secondary)] truncate hidden sm:inline">
              Search, tasks, models...
            </span>
            <span className="group-hover:text-[var(--text-secondary)] sm:hidden text-[11px]">
              Search...
            </span>
          </div>
          <div className="hidden xs:flex items-center gap-1 bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-xs)] px-1.5 py-0.5 text-[10px] font-mono text-[var(--text-muted)] shrink-0 ml-1">
            <Command size={10} />
            <span>K</span>
          </div>
        </button>
      </div>

      {/* Another Window Drag Strip */}
      <div data-tauri-drag-region className="hidden lg:block flex-1 h-full mx-2 cursor-default" />

      {/* Right Controls */}
      <div className="flex items-center gap-1 sm:gap-1.5 shrink-0" data-tauri-drag-region="false">
        {/* Teacher Mode Toggle Button */}
        {onToggleTeacherMode && (
          <button
            onClick={onToggleTeacherMode}
            className={`h-7 px-2 rounded-[var(--radius-xs)] text-[11px] flex items-center gap-1.5 border transition-all duration-150 cursor-pointer active:scale-[0.98] ${
              isTeacherModeActive
                ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)] border-[var(--accent-border)] font-medium'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-transparent hover:bg-[var(--bg-hover)]'
            }`}
            title="Teacher Distillation Mode: Automatically escalates unknown problems to Claude / OpenAI / Gemini"
          >
            <GraduationCap size={13} />
            <span className="hidden xl:inline">Teacher: {isTeacherModeActive ? 'ON' : 'OFF'}</span>
          </button>
        )}

        {/* Training Mode Toggle Button */}
        {onToggleTrainingMode && (
          <button
            onClick={onToggleTrainingMode}
            className={`h-7 px-2 rounded-[var(--radius-xs)] text-[11px] flex items-center gap-1.5 border transition-all duration-150 cursor-pointer active:scale-[0.98] ${
              isTrainingModeActive
                ? 'bg-[var(--status-warning-bg)] text-[var(--status-warning)] border-[var(--status-warning-bg)] font-medium'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-transparent hover:bg-[var(--bg-hover)]'
            }`}
            title="Training Mode: Records verified trajectory traces for QLoRA fine-tuning"
          >
            <Sparkles size={13} />
            <span className="hidden xl:inline">Training: {isTrainingModeActive ? 'ON' : 'OFF'}</span>
          </button>
        )}

        {/* Multimodal Vision Toggle */}
        <button
          onClick={onToggleVision}
          className={`h-7 px-2 rounded-[var(--radius-xs)] text-[11px] flex items-center gap-1.5 border transition-all duration-150 cursor-pointer active:scale-[0.98] ${
            isVisionActive
              ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)] border-[var(--accent-border)] font-medium'
              : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-transparent hover:bg-[var(--bg-hover)]'
          }`}
          title="Toggle Screen Vision Capture (xcap)"
        >
          {isVisionActive ? <Eye size={13} /> : <EyeOff size={13} />}
          <span className="hidden lg:inline">Vision</span>
        </button>

        {/* Omni Voice Toggle */}
        <button
          onClick={onToggleOmniVoice}
          className={`h-7 px-2 rounded-[var(--radius-xs)] text-[11px] flex items-center gap-1.5 border transition-all duration-150 cursor-pointer active:scale-[0.98] ${
            isOmniVoiceActive
              ? 'bg-[var(--status-error-bg)] text-[var(--status-error)] border-[var(--status-error-bg)] font-medium'
              : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-transparent hover:bg-[var(--bg-hover)]'
          }`}
          title="Toggle Real-Time Voice STT/TTS"
        >
          {isOmniVoiceActive ? <Mic size={13} /> : <MicOff size={13} />}
          <span className="hidden lg:inline">Voice</span>
        </button>

        <div className="h-4 w-px bg-[var(--border-subtle)] mx-0.5 sm:mx-1" />

        {/* Native Window Controls (Minimize, Maximize, Close) */}
        <div className="flex items-center gap-0.5 z-20" data-tauri-drag-region="false">
          <button
            type="button"
            onClick={handleMinimize}
            onMouseDown={(e) => e.stopPropagation()}
            className="w-7 h-7 flex items-center justify-center text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] rounded-[var(--radius-xs)] transition-colors cursor-pointer active:scale-95"
            title="Minimize Window"
          >
            <Minus size={13} />
          </button>
          <button
            type="button"
            onClick={handleMaximize}
            onMouseDown={(e) => e.stopPropagation()}
            className="w-7 h-7 flex items-center justify-center text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] rounded-[var(--radius-xs)] transition-colors cursor-pointer active:scale-95"
            title="Maximize / Restore Window"
          >
            <Square size={11} />
          </button>
          <button
            type="button"
            onClick={handleClose}
            onMouseDown={(e) => e.stopPropagation()}
            className="w-7 h-7 flex items-center justify-center text-[var(--text-muted)] hover:text-[var(--status-error)] hover:bg-[var(--status-error-bg)] rounded-[var(--radius-xs)] transition-colors cursor-pointer active:scale-95"
            title="Close Application"
          >
            <X size={13} />
          </button>
        </div>
      </div>
    </header>
  );
}
