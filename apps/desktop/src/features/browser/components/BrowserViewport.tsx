import React, { useRef, useState } from 'react';
import { 
  Globe, 
  Play, 
  Loader2, 
  Sparkles, 
  Crosshair, 
  ArrowUp, 
  ArrowDown, 
  ArrowLeft, 
  ArrowRight, 
  Send, 
  Keyboard, 
  CornerDownLeft,
  ChevronDown,
  ChevronUp,
  GitBranch,
  Folder,
  FileText,
  Layers,
  Terminal as TerminalIcon
} from 'lucide-react';
import type { BrowserControlMode, InteractiveElement } from '../types/browser';

interface BrowserViewportProps {
  isRunning: boolean;
  screenshotBase64: string | null;
  mode: BrowserControlMode;
  isLoading: boolean;
  interactiveElements: InteractiveElement[];
  onUserClick: (x: number, y: number) => void;
  onKeyPress?: (key: string) => void;
  onType?: (text: string, press_enter?: boolean) => void;
  onScroll?: (direction: 'up' | 'down' | 'left' | 'right', amount?: number) => void;
  onLaunch: () => void;
}

export function BrowserViewport({
  isRunning,
  screenshotBase64,
  mode,
  isLoading,
  interactiveElements,
  onUserClick,
  onKeyPress,
  onType,
  onScroll,
  onLaunch
}: BrowserViewportProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hoveredPos, setHoveredPos] = useState<{ x: number; y: number } | null>(null);
  const [isFocused, setIsFocused] = useState(false);
  const [typeInput, setTypeInput] = useState('');
  const [showRemoteControls, setShowRemoteControls] = useState(true);

  const handleImageClick = (e: React.MouseEvent<HTMLImageElement>) => {
    // Focus container to capture keyboard and arrow events
    containerRef.current?.focus();
    setIsFocused(true);

    if (mode !== 'USER_CONTROL') return;

    const img = e.currentTarget;
    const rect = img.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const clickY = e.clientY - rect.top;

    // Scale to internal standard viewport 1280x800
    const scaleX = 1280 / rect.width;
    const scaleY = 800 / rect.height;
    const targetX = Math.round(clickX * scaleX);
    const targetY = Math.round(clickY * scaleY);

    onUserClick(targetX, targetY);
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLImageElement>) => {
    if (mode !== 'USER_CONTROL') {
      if (hoveredPos) setHoveredPos(null);
      return;
    }
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Math.round((e.clientX - rect.left) * (1280 / rect.width));
    const y = Math.round((e.clientY - rect.top) * (800 / rect.height));
    setHoveredPos({ x, y });
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    // Ignore keyboard forwarding if typing inside an HTML input element
    if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) {
      return;
    }

    if (e.key === 'ArrowUp') {
      e.preventDefault();
      onScroll?.('up', 250);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      onScroll?.('down', 250);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      onScroll?.('left', 250);
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      onScroll?.('right', 250);
    } else if (e.key === 'PageUp') {
      e.preventDefault();
      onScroll?.('up', 600);
    } else if (e.key === 'PageDown') {
      e.preventDefault();
      onScroll?.('down', 600);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      onKeyPress?.('Enter');
    } else if (e.key === 'Backspace') {
      e.preventDefault();
      onKeyPress?.('Backspace');
    } else if (e.key === 'Tab') {
      e.preventDefault();
      onKeyPress?.('Tab');
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onKeyPress?.('Escape');
    } else if (e.key === ' ') {
      e.preventDefault();
      onScroll?.('down', 400);
    } else if (e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey) {
      onType?.(e.key, false);
    }
  };

  const handleWheel = (e: React.WheelEvent) => {
    if (e.deltaY !== 0) {
      onScroll?.(e.deltaY > 0 ? 'down' : 'up', Math.min(Math.abs(e.deltaY) * 2, 400));
    }
  };

  const handleSendType = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!typeInput) return;
    onType?.(typeInput, true);
    setTypeInput('');
  };

  if (!isRunning) {
    return (
      <div className="flex-1 h-full bg-[var(--bg-app)] flex flex-col p-5 overflow-y-auto select-none">
        {/* Tools Section (matching screenshot) */}
        <div className="mb-6">
          <div className="text-[12px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider mb-2.5">
            Tools
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              onClick={() => onKeyPress?.('Changes')}
              className="flex items-center justify-between p-2.5 rounded-xl bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] transition-all cursor-pointer shadow-xs"
            >
              <div className="flex items-center gap-2">
                <GitBranch size={14} className="text-[var(--text-muted)]" />
                <span className="font-medium">Changes</span>
              </div>
              <span className="text-[10px] font-mono text-[var(--text-muted)] bg-[var(--bg-app)] px-1.5 py-0.5 rounded border border-[var(--border-subtle)]">
                Ctrl+Shift+G
              </span>
            </button>

            <button
              onClick={() => onKeyPress?.('Terminal')}
              className="flex items-center justify-between p-2.5 rounded-xl bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] transition-all cursor-pointer shadow-xs"
            >
              <div className="flex items-center gap-2">
                <TerminalIcon size={14} className="text-[var(--text-muted)]" />
                <span className="font-medium">Terminal</span>
              </div>
              <span className="text-[10px] font-mono text-[var(--text-muted)] bg-[var(--bg-app)] px-1.5 py-0.5 rounded border border-[var(--border-subtle)]">
                Ctrl+'
              </span>
            </button>

            <button
              onClick={() => onKeyPress?.('Files')}
              className="flex items-center justify-between p-2.5 rounded-xl bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] transition-all cursor-pointer shadow-xs"
            >
              <div className="flex items-center gap-2">
                <FileText size={14} className="text-[var(--text-muted)]" />
                <span className="font-medium">Files</span>
              </div>
              <span className="text-[10px] font-mono text-[var(--text-muted)] bg-[var(--bg-app)] px-1.5 py-0.5 rounded border border-[var(--border-subtle)]">
                Ctrl+P
              </span>
            </button>

            <button
              onClick={onLaunch}
              className="flex items-center justify-between p-2.5 rounded-xl bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] transition-all cursor-pointer shadow-xs"
            >
              <div className="flex items-center gap-2">
                <Layers size={14} className="text-[var(--text-muted)]" />
                <span className="font-medium">More tools...</span>
              </div>
              <ChevronDown size={13} className="text-[var(--text-muted)]" />
            </button>
          </div>
        </div>

        {/* Suggested / Quick Action Cards */}
        <div className="mb-6">
          <div className="text-[12px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider mb-2.5">
            Suggested
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="p-3 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-subtle)] hover:border-[var(--accent-primary)]/40 transition-colors cursor-pointer group">
              <div className="w-6 h-6 rounded-lg bg-[var(--accent-subtle)] text-[var(--accent-primary)] flex items-center justify-center mb-2">
                <Globe size={14} />
              </div>
              <div className="text-[12px] font-medium text-[var(--text-primary)] group-hover:text-[var(--accent-primary)] transition-colors">
                Browse Docs & Web
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5 truncate">
                Autonomous browser session
              </div>
            </div>

            <div
              onClick={onLaunch}
              className="p-3 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-subtle)] hover:border-[var(--accent-primary)]/40 transition-colors cursor-pointer group"
            >
              <div className="w-6 h-6 rounded-lg bg-emerald-500/10 text-emerald-400 flex items-center justify-center mb-2">
                <Play size={14} />
              </div>
              <div className="text-[12px] font-medium text-[var(--text-primary)] group-hover:text-emerald-400 transition-colors">
                Launch Live Viewport
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5 truncate">
                Start Chromium runtime
              </div>
            </div>
          </div>
        </div>

        {/* Browser Engine Launch Card */}
        <div className="mt-auto p-4 rounded-xl bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] flex items-center justify-between gap-3 shadow-sm">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-[var(--accent-primary)]/10 text-[var(--accent-primary)] flex items-center justify-center shrink-0">
              <Globe size={16} />
            </div>
            <div className="min-w-0">
              <div className="text-[12px] font-medium text-[var(--text-primary)] truncate">
                Autonomous Browser Engine
              </div>
              <div className="text-[10px] text-[var(--text-muted)] truncate">
                Chromium DOM parsing & computer vision
              </div>
            </div>
          </div>
          <button
            onClick={onLaunch}
            disabled={isLoading}
            className="px-3 py-1.5 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--text-inverse)] text-[11px] font-medium flex items-center gap-1.5 shrink-0 transition cursor-pointer"
          >
            {isLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            <span>Launch</span>
          </button>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      tabIndex={0}
      onKeyDown={handleKeyDown}
      onWheel={handleWheel}
      onFocus={() => setIsFocused(true)}
      onBlur={() => setIsFocused(false)}
      className="flex-1 h-full bg-[#0a0a0c] overflow-auto flex flex-col items-center justify-center relative select-none outline-none focus:ring-1 focus:ring-[var(--accent-primary)]/40 transition-shadow"
    >
      {/* Live rendered browser viewport frame */}
      {screenshotBase64 ? (
        <div className="relative inline-block shadow-2xl border border-[var(--border-subtle)] rounded overflow-hidden">
          <img
            src={`data:image/jpeg;base64,${screenshotBase64}`}
            alt="Syntha Browser Live Viewport"
            onClick={handleImageClick}
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoveredPos(null)}
            className={`max-w-full max-h-[calc(100vh-210px)] block object-contain ${
              mode === 'USER_CONTROL' ? 'cursor-crosshair' : 'cursor-pointer'
            }`}
          />

          {/* Coordinate indicator in User Control mode */}
          {mode === 'USER_CONTROL' && hoveredPos && (
            <div className="absolute top-2 right-2 bg-black/80 backdrop-blur px-2 py-0.5 rounded text-[10px] font-mono text-zinc-300 pointer-events-none border border-white/10 flex items-center gap-1 z-10">
              <Crosshair className="w-3 h-3 text-blue-400" />
              <span>{hoveredPos.x}, {hoveredPos.y}</span>
            </div>
          )}

          {/* Agent Control status badge */}
          {mode === 'AGENT_CONTROL' && (
            <div className="absolute top-2 left-2 bg-black/80 backdrop-blur px-2 py-1 rounded text-[10px] font-medium text-emerald-400 pointer-events-none border border-emerald-500/20 flex items-center gap-1.5 shadow z-10">
              <Sparkles className="w-3 h-3 animate-pulse" />
              <span>Agent Autonomous Loop Active</span>
            </div>
          )}

          {/* Keyboard active hint */}
          {isFocused && (
            <div className="absolute top-2 left-1/2 -translate-x-1/2 bg-blue-950/80 backdrop-blur border border-blue-500/30 text-blue-300 text-[10px] font-medium px-2 py-0.5 rounded pointer-events-none flex items-center gap-1 z-10 animate-fadeIn">
              <Keyboard size={11} />
              <span>Direct Keyboard & Arrow Control Active</span>
            </div>
          )}
        </div>
      ) : (
        <div className="flex flex-col items-center gap-2 text-[var(--text-muted)] text-xs">
          <Loader2 className="w-6 h-6 animate-spin text-[var(--accent-primary)]" />
          <span>Streaming viewport frame...</span>
        </div>
      )}

      {/* Floating Interactive Remote Control & Typing Bar */}
      <div className="absolute bottom-2 inset-x-2 flex justify-center pointer-events-none z-20">
        <div className="pointer-events-auto bg-[var(--bg-card)]/90 backdrop-blur-md border border-[var(--border-subtle)] rounded-lg shadow-xl px-2.5 py-1.5 flex flex-wrap items-center gap-2 max-w-full text-xs transition-all">
          {/* Arrow navigation buttons */}
          <div className="flex items-center gap-0.5 bg-[var(--bg-surface)] p-0.5 rounded border border-[var(--border-subtle)]">
            <button
              onClick={() => onScroll?.('up', 250)}
              className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              title="Scroll Up (Arrow Up)"
            >
              <ArrowUp size={13} />
            </button>
            <button
              onClick={() => onScroll?.('down', 250)}
              className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              title="Scroll Down (Arrow Down)"
            >
              <ArrowDown size={13} />
            </button>
            <button
              onClick={() => onScroll?.('left', 250)}
              className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              title="Scroll Left (Arrow Left)"
            >
              <ArrowLeft size={13} />
            </button>
            <button
              onClick={() => onScroll?.('right', 250)}
              className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              title="Scroll Right (Arrow Right)"
            >
              <ArrowRight size={13} />
            </button>
          </div>

          {/* Quick Keys */}
          <div className="hidden sm:flex items-center gap-1">
            <button
              onClick={() => onKeyPress?.('Enter')}
              className="px-1.5 py-1 rounded bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] border border-[var(--border-subtle)] text-[10px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)] flex items-center gap-0.5 transition"
              title="Send Enter Key"
            >
              <span>Enter</span>
              <CornerDownLeft size={10} />
            </button>
            <button
              onClick={() => onKeyPress?.('Tab')}
              className="px-1.5 py-1 rounded bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] border border-[var(--border-subtle)] text-[10px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              title="Send Tab Key (Next Field)"
            >
              Tab ⇥
            </button>
            <button
              onClick={() => onKeyPress?.('Backspace')}
              className="px-1.5 py-1 rounded bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] border border-[var(--border-subtle)] text-[10px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
              title="Send Backspace Key"
            >
              ⌫
            </button>
          </div>

          {/* Direct typing input form */}
          <form onSubmit={handleSendType} className="flex items-center gap-1 min-w-[180px] sm:min-w-[240px]">
            <input
              type="text"
              value={typeInput}
              onChange={(e) => setTypeInput(e.target.value)}
              placeholder="Type directly to page..."
              className="h-7 px-2 bg-[var(--bg-input)] border border-[var(--border-subtle)] rounded text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:outline-none focus:border-[var(--accent-primary)] flex-1 min-w-0"
            />
            <button
              type="submit"
              disabled={!typeInput.trim()}
              className="h-7 px-2 rounded bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--text-inverse)] text-[11px] font-medium flex items-center gap-1 disabled:opacity-40 transition cursor-pointer"
              title="Send text and press Enter"
            >
              <span>Send</span>
              <Send size={11} />
            </button>
          </form>
        </div>
      </div>

      {/* Loading overlay */}
      {isLoading && (
        <div className="absolute inset-0 bg-black/40 backdrop-blur-[1px] flex items-center justify-center z-30">
          <div className="bg-[var(--bg-card)] border border-[var(--border-subtle)] px-4 py-2 rounded-lg shadow-xl flex items-center gap-2.5 text-xs text-[var(--text-primary)]">
            <Loader2 className="w-4 h-4 animate-spin text-[var(--accent-primary)]" />
            <span>Loading page...</span>
          </div>
        </div>
      )}
    </div>
  );
}
