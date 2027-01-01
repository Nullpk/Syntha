import React, { useState, useEffect } from 'react';
import { 
  Play, 
  Pause, 
  XCircle, 
  CheckCircle2, 
  Clock, 
  AlertTriangle, 
  Terminal, 
  ShieldCheck, 
  Sparkles, 
  RefreshCw, 
  Plus, 
  FileText, 
  ChevronRight,
  ChevronLeft,
  Filter,
  Check,
  X
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { Modal } from '../../components/ui/Modal';
import { Input } from '../../components/ui/Card';
import { api } from '../../services/api';


interface TaskStep {
  id: string;
  sequence_num: number;
  name: string;
  description: string;
  status: string;
  tool_invocations: Array<{
    id: string;
    tool_name: string;
    arguments: Record<string, any>;
  }>;
  tool_results: Array<{
    tool_name: string;
    success: boolean;
    output?: any;
    error?: string;
    duration_ms: number;
  }>;
  verification_results: Array<{
    rule_type: string;
    passed: boolean;
    evidence?: string;
  }>;
  retry_count: number;
  error?: string;
}

interface ApprovalRequest {
  id: string;
  task_id: string;
  step_id?: string;
  permission_tier: string;
  description: string;
  tool_invocation: {
    tool_name: string;
    arguments: Record<string, any>;
  };
}

interface Task {
  id: string;
  objective: string;
  workspace_root?: string;
  file_outcome_contract?: unknown;
  file_outcome_result?: { passed: boolean; checks: unknown[]; error?: string };
  mode: string;
  status: string;
  current_step_index: number;
  active_specialist: string;
  selected_model: string;
  steps: TaskStep[];
  pending_approvals: ApprovalRequest[];
  recovery_count?: number;
  recovery_history?: Array<{ attempt: number; reason: string; status: string }>;
  error?: string;
  created_at: number;
  updated_at: number;
  completed_at?: number;
}

export function MissionControlView({ activeModel = "nullpk" }: { activeModel?: string }) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [newObjective, setNewObjective] = useState("");
  const [newWorkspace, setNewWorkspace] = useState('');
  const [useFileContract, setUseFileContract] = useState(false);
  const [expectedPath, setExpectedPath] = useState('');
  const [expectedContent, setExpectedContent] = useState('');
  const [protectedPaths, setProtectedPaths] = useState('');
  const [newMode, setNewMode] = useState("SUPERVISED");
  const [newEngine, setNewEngine] = useState<"native" | "opencode">("native");
  const [openCodeStatus, setOpenCodeStatus] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [filterStatus, setFilterStatus] = useState<string>("ALL");
  const [mobileDetailView, setMobileDetailView] = useState(false);

  const fetchTasks = async () => {
    setIsLoading(true);
    try {
      const data = await api.getTasks();
      if (data) {
        const taskList = (data as any).tasks || (Array.isArray(data) ? data : []);
        setTasks(taskList);
        setSelectedTask(current => current
          ? taskList.find((task: Task) => task.id === current.id) || current
          : taskList[0] || null);
      }
    } catch (e) {
      console.error("Failed to fetch agent tasks", e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchTasks();
    const interval = setInterval(fetchTasks, 3000);
    return () => clearInterval(interval);
  }, []);

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newObjective.trim()) return;
    setStatusMsg('');
    try {
      await api.createTask(newObjective, newObjective, newMode, {
        model: activeModel,
        agent_engine: newEngine,
        workspace_root: newWorkspace.trim() || undefined,
        file_outcome_contract: useFileContract ? {
          expected_outputs: { [expectedPath.trim()]: expectedContent },
          protected_inputs: protectedPaths.split('\n').map(path => path.trim()).filter(Boolean),
          reject_extra_files: true
        } : undefined
      });
      setNewObjective("");
      setIsModalOpen(false);
      fetchTasks();
    } catch (err: any) {
      setStatusMsg(`Mission creation failed: ${err.message || err}`);
    }
  };

  const handleRunTask = async (taskId: string) => {
    try {
      await api.runTask(taskId);
      fetchTasks();
    } catch (e) {
      console.error(e);
    }
  };

  const handleCancelTask = async (taskId: string) => {
    try {
      await api.cancelTask(taskId);
      fetchTasks();
    } catch (e) {
      console.error(e);
    }
  };

  const handleResolveApproval = async (taskId: string, approvalId: string, approved: boolean) => {
    try {
      await api.respondApproval(taskId, approvalId, approved);
      fetchTasks();
    } catch (e) {
      console.error(e);
    }
  };


  const getStatusBadge = (status: string) => {
    switch (status) {
      case "COMPLETED":
        return <Badge variant="success">Completed</Badge>;
      case "RUNNING":
        return <Badge variant="accent">Running</Badge>;
      case "WAITING_FOR_APPROVAL":
        return <Badge variant="warning">Approval Required</Badge>;
      case "FAILED":
        return <Badge variant="error">Failed</Badge>;
      default:
        return <Badge variant="neutral">{status}</Badge>;
    }
  };

  const filteredTasks = tasks.filter((t) => {
    if (filterStatus === "ALL") return true;
    return t.status === filterStatus;
  });

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top Header */}
      <div className="h-auto min-h-12 py-2 px-3 sm:px-6 border-b border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2 bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-2 sm:gap-3">
          <h2 className="nexus-h2 text-[14px] sm:text-[15px]">Agent Mission Control</h2>
          <Badge variant="neutral" size="sm">
            {tasks.length} Total
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
          {/* Status Filter */}
          <div className="flex items-center gap-0.5 sm:gap-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-0.5 text-[10px] sm:text-[11px] overflow-x-auto">
            {['ALL', 'RUNNING', 'WAITING_FOR_APPROVAL', 'COMPLETED'].map((st) => (
              <button
                key={st}
                onClick={() => setFilterStatus(st)}
                className={`px-1.5 sm:px-2 py-0.5 rounded-[var(--radius-xs)] font-medium transition-colors whitespace-nowrap ${
                  filterStatus === st
                    ? 'bg-[var(--accent-primary)] text-[var(--text-inverse)]'
                    : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                }`}
              >
                {st === 'ALL' ? 'All' : st === 'WAITING_FOR_APPROVAL' ? 'Approval' : st.replace(/_/g, ' ')}
              </button>
            ))}
          </div>

          <Button
            variant="primary"
            size="sm"
            icon={<Plus size={13} />}
            onClick={() => setIsModalOpen(true)}
          >
            New Mission
          </Button>

          <Button
            variant="ghost"
            size="sm"
            icon={<RefreshCw size={13} className={isLoading ? "animate-spin" : ""} />}
            onClick={fetchTasks}
            title="Refresh Tasks"
          />
        </div>
      </div>

      {/* Main Split Layout: Tasks List on Left, Selected Task Detail on Right */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left List */}
        <div className={`w-full md:w-[300px] lg:w-[360px] border-r border-[var(--border-subtle)] overflow-y-auto p-3 space-y-2 bg-[var(--bg-sidebar)] shrink-0 ${
          mobileDetailView ? 'hidden md:block' : 'block'
        }`}>
          {filteredTasks.length === 0 ? (
            <div className="py-16 text-center text-[13px] text-[var(--text-muted)]">
              No tasks found. Create a mission to deploy autonomous agents.
            </div>
          ) : (
            filteredTasks.map((task) => {
              const isSelected = selectedTask?.id === task.id;
              return (
                <div
                  key={task.id}
                  onClick={() => {
                    setSelectedTask(task);
                    setMobileDetailView(true);
                  }}
                  className={`p-3 rounded-[var(--radius-md)] border cursor-pointer transition-colors ${
                    isSelected
                      ? 'bg-[var(--bg-surface)] border-[var(--accent-primary)] shadow-xs'
                      : 'bg-[var(--bg-surface)] border-[var(--border-subtle)] hover:border-[var(--border-strong)]'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="font-mono text-[11px] text-[var(--text-muted)]">
                      {task.id.slice(0, 8)}
                    </span>
                    {getStatusBadge(task.status)}
                  </div>
                  <h4 className="text-[13px] font-medium text-[var(--text-primary)] line-clamp-2 leading-snug mb-2">
                    {task.objective}
                  </h4>
                  <div className="flex items-center justify-between text-[11px] text-[var(--text-muted)]">
                    <span className="font-mono">{task.selected_model}</span>
                    <span>{task.steps?.length || 0} steps</span>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Right Detail Panel */}
        <div className={`flex-1 overflow-y-auto p-4 sm:p-6 bg-[var(--bg-main)] ${
          !mobileDetailView ? 'hidden md:block' : 'block'
        }`}>
          {selectedTask ? (
            <div className="max-w-3xl space-y-4 sm:space-y-6">
              {/* Mobile Back Button */}
              <div className="md:hidden">
                <Button
                  variant="ghost"
                  size="xs"
                  icon={<ChevronLeft size={13} />}
                  onClick={() => setMobileDetailView(false)}
                >
                  Back to Missions List
                </Button>
              </div>
              {/* Task Header */}
              <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-lg)] p-5">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2 mb-2">
                      <span className="font-mono text-[11px] text-[var(--text-muted)]">
                        ID: {selectedTask.id}
                      </span>
                      {getStatusBadge(selectedTask.status)}
                      <Badge variant="neutral">{selectedTask.mode}</Badge>
                    </div>
                    <h3 className="nexus-h2 text-[17px] font-semibold text-[var(--text-primary)]">
                      {selectedTask.objective}
                    </h3>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {selectedTask.status === "READY" || selectedTask.status === "PAUSED" ? (
                      <Button
                        variant="primary"
                        size="sm"
                        icon={<Play size={12} />}
                        onClick={() => handleRunTask(selectedTask.id)}
                      >
                        Execute
                      </Button>
                    ) : null}
                    {selectedTask.status === "RUNNING" ? (
                      <Button
                        variant="danger"
                        size="sm"
                        icon={<XCircle size={12} />}
                        onClick={() => handleCancelTask(selectedTask.id)}
                      >
                        Cancel
                      </Button>
                    ) : null}
                  </div>
                </div>

                {selectedTask.file_outcome_contract != null && <details className="mt-4 text-[12px]">
                  <summary>File outcome: {selectedTask.file_outcome_result ? (selectedTask.file_outcome_result.passed ? 'Passed' : 'Failed') : 'Awaiting verification'}</summary>
                  <pre className="mt-2 whitespace-pre-wrap break-all">{JSON.stringify(selectedTask.file_outcome_result || selectedTask.file_outcome_contract, null, 2)}</pre>
                </details>}

                {!!selectedTask.recovery_count && (
                  <details className="mt-3 rounded border border-slate-600 p-3 text-xs">
                    <summary>Automatic recovery: {selectedTask.recovery_count} attempts</summary>
                    {selectedTask.recovery_history?.map(attempt => (
                      <p key={attempt.attempt} className="mt-2 whitespace-pre-wrap">
                        Attempt {attempt.attempt}: {attempt.status}: {attempt.reason}
                      </p>
                    ))}
                  </details>
                )}

                {/* Approvals Banner */}
                {selectedTask.pending_approvals && selectedTask.pending_approvals.length > 0 && (
                  <div className="mt-4 p-3 bg-[var(--status-warning-bg)] border border-[var(--status-warning)] rounded-[var(--radius-md)] space-y-2">
                    <div className="flex items-center gap-2 text-[var(--status-warning)] font-semibold text-[12px]">
                      <AlertTriangle size={14} />
                      <span>Permission Approval Requested</span>
                    </div>
                    {selectedTask.pending_approvals.map((req) => (
                      <div key={req.id} className="text-[12px] flex items-center justify-between bg-[var(--bg-main)] p-2 rounded border border-[var(--border-subtle)]">
                        <div>
                          <div className="font-medium text-[var(--text-primary)]">{req.description}</div>
                          <div className="text-[10px] text-[var(--text-muted)] font-mono">
                            Tool: {req.tool_invocation?.tool_name} • Tier: {req.permission_tier}
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Button
                            variant="primary"
                            size="xs"
                            icon={<Check size={11} />}
                            onClick={() => handleResolveApproval(selectedTask.id, req.id, true)}
                          >
                            Approve
                          </Button>
                          <Button
                            variant="danger"
                            size="xs"
                            icon={<X size={11} />}
                            onClick={() => handleResolveApproval(selectedTask.id, req.id, false)}
                          >
                            Deny
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Steps Vertical Timeline */}
              <div className="space-y-3">
                <h4 className="text-[13px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                  Execution Steps Timeline
                </h4>

                {selectedTask.steps && selectedTask.steps.length > 0 ? (
                  <div className="space-y-2.5">
                    {selectedTask.steps.map((step, idx) => (
                      <div
                        key={step.id || idx}
                        className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-md)] p-3 text-[13px]"
                      >
                        <div className="flex items-center justify-between mb-1.5">
                          <div className="flex items-center gap-2">
                            <span className="w-5 h-5 rounded-full bg-[var(--bg-main)] border border-[var(--border-subtle)] flex items-center justify-center font-mono text-[10px] text-[var(--text-muted)]">
                              {step.sequence_num || idx + 1}
                            </span>
                            <span className="font-medium text-[var(--text-primary)]">{step.name}</span>
                          </div>
                          {getStatusBadge(step.status)}
                        </div>

                        {step.description && (
                          <p className="text-[12px] text-[var(--text-secondary)] mb-2 pl-7">
                            {step.description}
                          </p>
                        )}

                        {/* Tool Invocations within Step */}
                        {step.tool_invocations && step.tool_invocations.length > 0 && (
                          <div className="pl-7 pt-1 space-y-1 font-mono text-[11px]">
                            {step.tool_invocations.map((ti, tIdx) => (
                              <div key={tIdx} className="p-2 bg-[var(--bg-main)] rounded border border-[var(--border-subtle)]">
                                <span className="text-[var(--accent-primary)] font-semibold">{ti.tool_name}</span>
                                <pre className="text-[var(--text-muted)] text-[10px] mt-1 overflow-x-auto whitespace-pre-wrap">
                                  {JSON.stringify(ti.arguments, null, 2)}
                                </pre>
                              </div>
                            ))}
                          </div>
                        )}

                        {/* Verification Evidence */}
                        {step.verification_results && step.verification_results.length > 0 && (
                          <div className="pl-7 pt-2 flex items-center gap-2 text-[11px] text-[var(--status-success)]">
                            <ShieldCheck size={13} />
                            <span>Outcome verified and validated with deterministic assertions.</span>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-6 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-md)] text-center text-[12px] text-[var(--text-muted)]">
                    No steps generated yet. Click Execute to begin planning and dispatching tools.
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="h-full flex items-center justify-center text-[13px] text-[var(--text-muted)]">
              Select a task from the list or create a new mission.
            </div>
          )}
        </div>
      </div>

      {/* New Task Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Deploy Autonomous Mission"
        description="Describe the goal for the autonomous agent runtime."
      >
        <form onSubmit={handleCreateTask} className="space-y-4">
          {statusMsg && <p role="status" className="text-[12px]">{statusMsg}</p>}
          <div>
            <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1.5">
              Mission Objective
            </label>
            <textarea
              rows={3}
              value={newObjective}
              onChange={(e) => setNewObjective(e.target.value)}
              placeholder="e.g. Inspect the codebase, run automated tests, and compile verified trajectory skills"
              className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2.5 outline-none focus:border-[var(--accent-primary)] focus:ring-1 focus:ring-[var(--accent-primary)] placeholder-[var(--text-muted)]"
              required
            />
          </div>

          <label className="block text-[12px] space-y-1">
            <span>Workspace folder {useFileContract ? '(required)' : '(optional)'}</span>
            <input value={newWorkspace} onChange={e => setNewWorkspace(e.target.value)} required={useFileContract}
              placeholder="C:\workspace\my-task" className="w-full p-2 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)]" />
          </label>
          <label className="flex gap-2 items-center text-[12px]">
            <input type="checkbox" checked={useFileContract} onChange={e => setUseFileContract(e.target.checked)} />
            Verify an exact file outcome
          </label>
          {useFileContract && <div className="space-y-2 text-[12px]">
            <p>Use a dedicated task folder. Exact contents are checked after execution; new files other than the expected output are rejected. Describe the same requirements in the mission objective.</p>
            <label className="block">Output path relative to workspace
              <input value={expectedPath} onChange={e => setExpectedPath(e.target.value)} required placeholder="result.txt"
                className="w-full p-2 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)]" />
            </label>
            <label className="block">Exact expected contents (including newlines)
              <textarea value={expectedContent} onChange={e => setExpectedContent(e.target.value)} rows={3}
                className="w-full p-2 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)]" />
            </label>
            <label className="block">Existing input files to preserve (one relative path per line)
              <textarea value={protectedPaths} onChange={e => setProtectedPaths(e.target.value)} rows={2}
                className="w-full p-2 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)]" />
            </label>
            <p>Successful checks provide review evidence in Forge. Training still requires separate consent and approval.</p>
          </div>}

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1.5">
                Agent Engine
              </label>
              <select
                value={newEngine}
                onChange={(e) => {
                  const eng = e.target.value as "native" | "opencode";
                  setNewEngine(eng);
                  if (eng === "opencode") {
                    api.getOpenCodeStatus(newWorkspace.trim() || undefined).then(setOpenCodeStatus).catch(() => {});
                  }
                }}
                className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2 outline-none"
              >
                <option value="native">Syntha Native Agent</option>
                <option value="opencode">OpenCode Coding Agent</option>
              </select>
              {newEngine === "opencode" && (
                <div className="mt-1.5 text-[11px] text-[var(--text-muted)] flex items-center gap-1.5">
                  <span className={`w-2 h-2 rounded-full ${openCodeStatus?.reachable ? 'bg-emerald-500' : 'bg-amber-500'}`} />
                  <span>{openCodeStatus?.state || "Probing OpenCode server..."}</span>
                </div>
              )}
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1.5">
                Execution Mode
              </label>
              <select
                value={newMode}
                onChange={(e) => setNewMode(e.target.value)}
                className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2 outline-none"
              >
                <option value="SUPERVISED">Supervised (Approve High Risk)</option>
                <option value="AUTONOMOUS">Autonomous (Full Velocity)</option>
                <option value="VERIFY_FIRST">Verify First (Dry Run)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1.5">
              Target Model
            </label>
            <input
              type="text"
              disabled
              value={activeModel}
              className="w-full bg-[var(--bg-hover)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-muted)] rounded-[var(--radius-sm)] p-2 font-mono"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-[var(--border-subtle)]">
            <Button variant="ghost" size="sm" type="button" onClick={() => setIsModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit">
              Launch Mission
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
