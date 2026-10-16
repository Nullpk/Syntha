import React, { useRef, useState } from 'react';
import { Globe, Play, Loader2, Sparkles, Crosshair } from 'lucide-react';
import type { BrowserControlMode, InteractiveElement } from '../types/browser';

interface BrowserViewportProps {
  isRunning: boolean;
  screenshotBase64: string | null;
  mode: BrowserControlMode;
  isLoading: boolean;
  interactiveElements: InteractiveElement[];
  onUserClick: (x: number, y: number) => void;
  onLaunch: () => void;
}

export function BrowserViewport({
  isRunning,
  screenshotBase64,
  mode,
  isLoading,
  interactiveElements,
  onUserClick,
  onLaunch
}: BrowserViewportProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hoveredPos, setHoveredPos] = useState<{ x: number; y: number } | null>(null);

  const handleImageClick = (e: React.MouseEvent<HTMLImageElement>) => {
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

  if (!isRunning) {
    return (
      <div className="flex-1 h-full bg-[var(--bg-app)] flex flex-col items-center justify-center p-6 text-center select-none">
        <div className="w-16 h-16 rounded-2xl bg-[var(--accent-subtle)] border border-[var(--border-subtle)] flex items-center justify-center mb-4 shadow-sm">
          <Globe className="w-8 h-8 text-[var(--accent-primary)]" />
        </div>
        <h2 className="text-base font-semibold text-[var(--text-primary)] mb-1">Nexus Autonomous Browser</h2>
        <p className="text-xs text-[var(--text-muted)] max-w-sm mb-5 leading-relaxed">
          Integrated Chromium runtime with DOM accessibility parsing, computer vision grounding, and continuous agent control.
        </p>
        <button
          onClick={onLaunch}
          disabled={isLoading}
          className="px-4 py-2 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-white text-xs font-medium flex items-center gap-2 shadow transition"
        >
          {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          <span>Launch Browser Engine</span>
        </button>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="flex-1 h-full bg-[#0a0a0c] overflow-auto flex items-center justify-center relative select-none"
    >
      {/* Live rendered browser viewport frame */}
      {screenshotBase64 ? (
        <div className="relative inline-block shadow-2xl border border-[var(--border-subtle)] rounded overflow-hidden">
          <img
            src={`data:image/jpeg;base64,${screenshotBase64}`}
            alt="Nexus Browser Live Viewport"
            onClick={handleImageClick}
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoveredPos(null)}
            className={`max-w-full max-h-[calc(100vh-180px)] block object-contain ${
              mode === 'USER_CONTROL' ? 'cursor-crosshair' : 'cursor-default'
            }`}
          />

          {/* Coordinate indicator in User Control mode */}
          {mode === 'USER_CONTROL' && hoveredPos && (
            <div className="absolute top-2 right-2 bg-black/75 backdrop-blur px-2 py-0.5 rounded text-[10px] font-mono text-zinc-300 pointer-events-none border border-white/10 flex items-center gap-1">
              <Crosshair className="w-3 h-3 text-blue-400" />
              <span>{hoveredPos.x}, {hoveredPos.y}</span>
            </div>
          )}

          {/* Agent Control status badge */}
          {mode === 'AGENT_CONTROL' && (
            <div className="absolute top-2 left-2 bg-black/75 backdrop-blur px-2 py-1 rounded text-[10px] font-medium text-emerald-400 pointer-events-none border border-emerald-500/20 flex items-center gap-1.5 shadow">
              <Sparkles className="w-3 h-3 animate-pulse" />
              <span>Agent Autonomous Loop Active</span>
            </div>
          )}
        </div>
      ) : (
        <div className="flex flex-col items-center gap-2 text-[var(--text-muted)] text-xs">
          <Loader2 className="w-6 h-6 animate-spin text-[var(--accent-primary)]" />
          <span>Streaming viewport frame...</span>
        </div>
      )}

      {/* Loading overlay */}
      {isLoading && (
        <div className="absolute inset-0 bg-black/40 backdrop-blur-[1px] flex items-center justify-center">
          <div className="bg-[var(--bg-card)] border border-[var(--border-subtle)] px-4 py-2 rounded-lg shadow-xl flex items-center gap-2.5 text-xs text-[var(--text-primary)]">
            <Loader2 className="w-4 h-4 animate-spin text-[var(--accent-primary)]" />
            <span>Loading page...</span>
          </div>
        </div>
      )}
    </div>
  );
}
