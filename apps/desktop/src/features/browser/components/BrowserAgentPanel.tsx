import React from 'react';
import { 
  Bot, 
  Sparkles, 
  ShieldAlert, 
  CheckCircle2, 
  XCircle, 
  Play, 
  Pause, 
  Square, 
  UserCheck, 
  ArrowRight,
  Clock
} from 'lucide-react';
import type { BrowserStatus, BrowserControlMode } from '../types/browser';

interface BrowserAgentPanelProps {
  status: BrowserStatus | null;
  onSetControlMode: (mode: BrowserControlMode) => void;
  onResolveApproval: (approvalId: string, approved: boolean) => void;
}

export function BrowserAgentPanel({
  status,
  onSetControlMode,
  onResolveApproval
}: BrowserAgentPanelProps) {
  const isRunning = Boolean(status?.running);
  const mode = status?.mode || 'AGENT_CONTROL';
  const approval = status?.pending_approval;
  const objective = status?.active_objective || "Autonomous Web Research & Navigation";
  const taskId = status?.active_task_id;

  return (
    <div className="w-80 h-full bg-[var(--bg-card)] border-l border-[var(--border-subtle)] flex flex-col shrink-0 select-none">
      {/* Header */}
      <div className="p-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Bot className="w-4 h-4 text-[var(--accent-primary)]" />
          <span className="text-xs font-semibold text-[var(--text-primary)]">Agent Mission Control</span>
        </div>
        <span className="text-[10px] font-mono text-[var(--text-muted)]">
          {taskId ? taskId.substring(0, 12) : 'STANDBY'}
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-4">
        {/* Pending Approval Gate Alert */}
        {approval && (
          <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300 space-y-2.5 animate-fadeIn">
            <div className="flex items-center gap-2 text-xs font-semibold text-amber-400">
              <ShieldAlert className="w-4 h-4 shrink-0 text-amber-400" />
              <span>Sensitive Action Gate</span>
            </div>
            <p className="text-xs leading-relaxed text-amber-200/90">{approval.reason}</p>
            <div className="text-[10px] font-mono bg-black/40 p-2 rounded border border-amber-500/20 break-all text-amber-300">
              Action: <span className="text-white font-bold">{approval.action}</span>
              {approval.details?.url && <div>URL: {approval.details.url}</div>}
              {approval.details?.selector && <div>Selector: {approval.details.selector}</div>}
            </div>
            <div className="flex items-center gap-2 pt-1">
              <button
                onClick={() => onResolveApproval(approval.approval_id, true)}
                className="flex-1 py-1 px-2.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium flex items-center justify-center gap-1.5 transition shadow-sm"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Approve</span>
              </button>
              <button
                onClick={() => onResolveApproval(approval.approval_id, false)}
                className="flex-1 py-1 px-2.5 rounded bg-red-600/80 hover:bg-red-600 text-white text-xs font-medium flex items-center justify-center gap-1.5 transition shadow-sm"
              >
                <XCircle className="w-3.5 h-3.5" />
                <span>Reject</span>
              </button>
            </div>
          </div>
        )}

        {/* Current Objective */}
        <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3 space-y-1.5">
          <div className="text-[10px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
            Active Goal
          </div>
          <div className="text-xs font-medium text-[var(--text-primary)] leading-snug">
            {objective}
          </div>
        </div>

        {/* Control Mode Card */}
        <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3 space-y-2.5">
          <div className="text-[10px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
            Operation Authority
          </div>
          <div className="flex items-center justify-between text-xs">
            <span className="text-[var(--text-secondary)]">Current Control:</span>
            <span className={`font-semibold ${
              mode === 'USER_CONTROL' ? 'text-blue-400' : 'text-emerald-400'
            }`}>
              {mode === 'USER_CONTROL' ? 'Human Takeover' : 'Agent Autonomous'}
            </span>
          </div>
          <div className="flex items-center gap-2 pt-1">
            <button
              onClick={() => onSetControlMode('AGENT_CONTROL')}
              disabled={!isRunning || mode === 'AGENT_CONTROL'}
              className="flex-1 py-1.5 px-2 rounded border border-[var(--border-subtle)] hover:border-[var(--accent-primary)] disabled:opacity-40 text-xs font-medium flex items-center justify-center gap-1 transition"
            >
              <Bot className="w-3.5 h-3.5 text-emerald-400" />
              <span>Agent</span>
            </button>
            <button
              onClick={() => onSetControlMode('USER_CONTROL')}
              disabled={!isRunning || mode === 'USER_CONTROL'}
              className="flex-1 py-1.5 px-2 rounded border border-[var(--border-subtle)] hover:border-blue-500 disabled:opacity-40 text-xs font-medium flex items-center justify-center gap-1 transition"
            >
              <UserCheck className="w-3.5 h-3.5 text-blue-400" />
              <span>Takeover</span>
            </button>
          </div>
        </div>

        {/* Session Vitals */}
        <div className="bg-[var(--bg-app)] border border-[var(--border-subtle)] rounded-lg p-3 space-y-2">
          <div className="text-[10px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
            Session Vitals
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="p-2 rounded bg-[var(--bg-card)] border border-[var(--border-subtle)]">
              <div className="text-[10px] text-[var(--text-muted)]">Open Tabs</div>
              <div className="text-sm font-bold text-[var(--text-primary)]">{status?.tabs_count || 0}</div>
            </div>
            <div className="p-2 rounded bg-[var(--bg-card)] border border-[var(--border-subtle)]">
              <div className="text-[10px] text-[var(--text-muted)]">Downloads</div>
              <div className="text-sm font-bold text-[var(--text-primary)]">{status?.downloads_count || 0}</div>
            </div>
            <div className="p-2 rounded bg-[var(--bg-card)] border border-[var(--border-subtle)]">
              <div className="text-[10px] text-[var(--text-muted)]">Console Warnings</div>
              <div className={`text-sm font-bold ${(status?.console_errors_count || 0) > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
                {status?.console_errors_count || 0}
              </div>
            </div>
            <div className="p-2 rounded bg-[var(--bg-card)] border border-[var(--border-subtle)]">
              <div className="text-[10px] text-[var(--text-muted)]">Network Failures</div>
              <div className={`text-sm font-bold ${(status?.network_failures_count || 0) > 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                {status?.network_failures_count || 0}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
