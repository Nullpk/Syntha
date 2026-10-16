import React, { useState } from 'react';
import { 
  Activity, 
  Code2, 
  AlertTriangle, 
  Download, 
  ChevronDown, 
  ChevronUp, 
  MousePointerClick, 
  FileText,
  Clock
} from 'lucide-react';
import type { InteractiveElement } from '../types/browser';

interface BrowserActivityTimelineProps {
  interactiveElements: InteractiveElement[];
  activityData: {
    history: any[];
    console_errors: any[];
    network_failures: any[];
    downloads: any[];
  };
  onInteractElement: (selector: string) => void;
  defaultCollapsed?: boolean;
}

export function BrowserActivityTimeline({
  interactiveElements,
  activityData,
  onInteractElement,
  defaultCollapsed = false
}: BrowserActivityTimelineProps) {
  const [activeTab, setActiveTab] = useState<'activity' | 'dom' | 'console' | 'downloads'>('activity');
  const [isCollapsed, setIsCollapsed] = useState<boolean>(defaultCollapsed);

  const history = activityData.history || [];
  const errors = activityData.console_errors || [];
  const networkFails = activityData.network_failures || [];
  const downloads = activityData.downloads || [];

  return (
    <div className={`border-t border-[var(--border-subtle)] bg-[var(--bg-card)] flex flex-col transition-all duration-200 shrink-0 ${
      isCollapsed ? 'h-9' : 'h-48'
    }`}>
      {/* Header Tabs */}
      <div className="h-9 px-3 border-b border-[var(--border-subtle)] flex items-center justify-between select-none">
        <div className="flex items-center gap-1">
          <button
            onClick={() => { setActiveTab('activity'); setIsCollapsed(false); }}
            className={`px-2.5 py-1 rounded text-xs font-medium flex items-center gap-1.5 transition ${
              activeTab === 'activity' && !isCollapsed
                ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
          >
            <Activity className="w-3.5 h-3.5" />
            <span>Activity</span>
            <span className="text-[10px] opacity-70">({history.length})</span>
          </button>

          <button
            onClick={() => { setActiveTab('dom'); setIsCollapsed(false); }}
            className={`px-2.5 py-1 rounded text-xs font-medium flex items-center gap-1.5 transition ${
              activeTab === 'dom' && !isCollapsed
                ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
          >
            <Code2 className="w-3.5 h-3.5" />
            <span>DOM & Accessibility</span>
            <span className="text-[10px] opacity-70">({interactiveElements.length})</span>
          </button>

          <button
            onClick={() => { setActiveTab('console'); setIsCollapsed(false); }}
            className={`px-2.5 py-1 rounded text-xs font-medium flex items-center gap-1.5 transition ${
              activeTab === 'console' && !isCollapsed
                ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
          >
            <AlertTriangle className="w-3.5 h-3.5" />
            <span>Console & Network</span>
            <span className={`text-[10px] ${errors.length + networkFails.length > 0 ? 'text-amber-400 font-bold' : 'opacity-70'}`}>
              ({errors.length + networkFails.length})
            </span>
          </button>

          <button
            onClick={() => { setActiveTab('downloads'); setIsCollapsed(false); }}
            className={`px-2.5 py-1 rounded text-xs font-medium flex items-center gap-1.5 transition ${
              activeTab === 'downloads' && !isCollapsed
                ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
          >
            <Download className="w-3.5 h-3.5" />
            <span>Downloads</span>
            <span className="text-[10px] opacity-70">({downloads.length})</span>
          </button>
        </div>

        <button
          onClick={() => setIsCollapsed(!isCollapsed)}
          className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition"
          title={isCollapsed ? "Expand panel" : "Collapse panel"}
        >
          {isCollapsed ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </button>
      </div>

      {/* Panel Content */}
      {!isCollapsed && (
        <div className="flex-1 overflow-y-auto p-3 text-xs font-mono">
          {activeTab === 'activity' && (
            <div className="space-y-1.5">
              {history.length === 0 ? (
                <div className="text-[var(--text-muted)] italic">No actions recorded yet.</div>
              ) : (
                history.slice().reverse().map((item, idx) => (
                  <div key={idx} className="flex items-center justify-between p-1.5 rounded hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] border border-transparent hover:border-[var(--border-subtle)]">
                    <div className="flex items-center gap-2 truncate">
                      <span className="font-bold text-[var(--accent-primary)]">{item.action}</span>
                      <span className="truncate text-zinc-400">{JSON.stringify(item.details)}</span>
                    </div>
                    <span className="text-[10px] text-[var(--text-muted)] shrink-0 ml-2">
                      {new Date(item.timestamp * 1000).toLocaleTimeString()}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === 'dom' && (
            <div className="space-y-1.5">
              {interactiveElements.length === 0 ? (
                <div className="text-[var(--text-muted)] italic">No interactive elements discovered on page.</div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-1.5">
                  {interactiveElements.map((el) => (
                    <div
                      key={el.ref_id}
                      className="p-2 rounded bg-[var(--bg-app)] border border-[var(--border-subtle)] flex items-center justify-between gap-2 hover:border-[var(--accent-primary)] transition"
                    >
                      <div className="flex items-center gap-2 truncate">
                        <span className="px-1.5 py-0.5 rounded bg-[var(--accent-subtle)] text-[var(--accent-primary)] text-[10px] font-bold">
                          {el.ref_id}
                        </span>
                        <span className="text-[10px] uppercase text-[var(--text-muted)] font-semibold">[{el.role}]</span>
                        <span className="truncate font-sans text-xs text-[var(--text-primary)]">
                          {el.label || el.selector}
                        </span>
                      </div>
                      <button
                        onClick={() => onInteractElement(el.ref_id)}
                        className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--accent-primary)] shrink-0"
                        title={`Click element ${el.ref_id}`}
                      >
                        <MousePointerClick className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === 'console' && (
            <div className="space-y-2">
              <div>
                <div className="text-[10px] uppercase font-bold text-amber-400 mb-1">Console Messages & Errors</div>
                {errors.length === 0 ? (
                  <div className="text-[var(--text-muted)] italic">Clean console. No runtime errors recorded.</div>
                ) : (
                  errors.map((err, i) => (
                    <div key={i} className="p-1 rounded bg-amber-500/10 text-amber-300 text-[11px] mb-1">
                      [{err.type}] {err.text}
                    </div>
                  ))
                )}
              </div>
              <div className="pt-2 border-t border-[var(--border-subtle)]">
                <div className="text-[10px] uppercase font-bold text-red-400 mb-1">Network Failures</div>
                {networkFails.length === 0 ? (
                  <div className="text-[var(--text-muted)] italic">All network resources loaded successfully.</div>
                ) : (
                  networkFails.map((fail, i) => (
                    <div key={i} className="p-1 rounded bg-red-500/10 text-red-300 text-[11px] mb-1">
                      {fail.method} {fail.url} - {fail.failure || "Failed"}
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {activeTab === 'downloads' && (
            <div className="space-y-1.5">
              {downloads.length === 0 ? (
                <div className="text-[var(--text-muted)] italic">No downloaded files in session.</div>
              ) : (
                downloads.map((dl, i) => (
                  <div key={i} className="p-2 rounded bg-[var(--bg-app)] border border-[var(--border-subtle)] flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <FileText className="w-4 h-4 text-emerald-400" />
                      <div>
                        <div className="font-sans text-xs text-[var(--text-primary)] font-medium">{dl.filename}</div>
                        <div className="text-[10px] text-[var(--text-muted)]">{dl.path}</div>
                      </div>
                    </div>
                    <span className="text-[10px] font-mono text-zinc-400">
                      {(dl.size_bytes / 1024).toFixed(1)} KB
                    </span>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
