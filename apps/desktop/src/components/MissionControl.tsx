import React, { useState, useEffect } from 'react';
import { 
  Play, Pause, XCircle, CheckCircle2, Clock, AlertTriangle, 
  Terminal, ShieldCheck, Sparkles, RefreshCw, Plus, FileText, ChevronRight
} from 'lucide-react';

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
  mode: string;
  status: string;
  current_step_index: number;
  active_specialist: string;
  selected_model: string;
  steps: TaskStep[];
  pending_approvals: ApprovalRequest[];
  error?: string;
  created_at: number;
  updated_at: number;
  completed_at?: number;
}

export function MissionControl({ activeModel = "nullpk" }: { activeModel?: string }) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [newObjective, setNewObjective] = useState("");
  const [newMode, setNewMode] = useState("SUPERVISED");
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  const fetchTasks = async () => {
    setIsLoading(true);
    try {
      const res = await fetch("http://127.0.0.1:8000/agent/tasks");
      if (res.ok) {
        const data = await res.json();
        setTasks(data.tasks || []);
        if (data.tasks?.length > 0 && !selectedTask) {
          setSelectedTask(data.tasks[0]);
        } else if (selectedTask) {
          const updated = data.tasks?.find((t: Task) => t.id === selectedTask.id);
          if (updated) setSelectedTask(updated);
        }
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

    setIsSubmitting(true);
    setStatusMsg("");
    try {
      const res = await fetch("http://127.0.0.1:8000/agent/tasks/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          objective: newObjective.trim(),
          model: activeModel,
          mode: newMode
        })
      });
      if (res.ok) {
        const created: Task = await res.json();
        setNewObjective("");
        setStatusMsg(`Task ${created.id} created! Starting execution...`);
        // Start running immediately
        await fetch(`http://127.0.0.1:8000/agent/tasks/${created.id}/run`, { method: "POST" });
        await fetchTasks();
        setSelectedTask(created);
      } else {
        setStatusMsg("Failed to create mission.");
      }
    } catch (e) {
      setStatusMsg(`Error: ${e}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRun = async (taskId: string) => {
    try {
      await fetch(`http://127.0.0.1:8000/agent/tasks/${taskId}/run`, { method: "POST" });
      fetchTasks();
    } catch (e) {
      console.error("Run error", e);
    }
  };

  const handlePause = async (taskId: string) => {
    try {
      await fetch(`http://127.0.0.1:8000/agent/tasks/${taskId}/pause`, { method: "POST" });
      fetchTasks();
    } catch (e) {
      console.error("Pause error", e);
    }
  };

  const handleCancel = async (taskId: string) => {
    try {
      await fetch(`http://127.0.0.1:8000/agent/tasks/${taskId}/cancel`, { method: "POST" });
      fetchTasks();
    } catch (e) {
      console.error("Cancel error", e);
    }
  };

  const handleApproval = async (taskId: string, approvalId: string, approved: boolean) => {
    try {
      await fetch(`http://127.0.0.1:8000/agent/tasks/${taskId}/approvals/${approvalId}/respond`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approved })
      });
      fetchTasks();
    } catch (e) {
      console.error("Approval error", e);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "RUNNING":
        return <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-mono bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 animate-pulse"><span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>RUNNING</span>;
      case "COMPLETED":
        return <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-mono bg-emerald-950/40 text-emerald-300 border border-emerald-800"><CheckCircle2 size={11} />COMPLETED</span>;
      case "WAITING_FOR_APPROVAL":
        return <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-mono bg-amber-500/20 text-amber-400 border border-amber-500/30"><AlertTriangle size={11} />APPROVAL NEEDED</span>;
      case "PLANNING":
        return <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-mono bg-purple-500/20 text-purple-400 border border-purple-500/30"><Clock size={11} />PLANNING</span>;
      case "FAILED":
        return <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-mono bg-red-500/20 text-red-400 border border-red-500/30"><XCircle size={11} />FAILED</span>;
      case "PAUSED":
        return <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-mono bg-zinc-500/20 text-zinc-400 border border-zinc-500/30"><Pause size={11} />PAUSED</span>;
      default:
        return <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-mono bg-zinc-800 text-zinc-400">{status}</span>;
    }
  };

  return (
    <div className="flex-1 p-8 overflow-y-auto custom-scrollbar max-w-6xl mx-auto w-full">
      {/* Header */}
      <div className="flex items-center justify-between mb-8 pb-4 border-b border-[#282828]">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-[26px] font-medium text-[#e0e0e0]">Agent Mission Control</h2>
            <span className="text-[10px] bg-primary/20 text-primary px-2 py-0.5 rounded font-mono border border-primary/30">Autonomous Runtime</span>
          </div>
          <p className="text-xs text-[#888] mt-1">
            Deterministic state-machine orchestration, verified tool execution, checkpoints, and user approvals.
          </p>
        </div>
        <button
          onClick={fetchTasks}
          disabled={isLoading}
          className="flex items-center gap-2 px-3 py-1.5 bg-[#222] border border-[#383838] hover:border-[#555] rounded-lg text-xs text-[#e0e0e0] font-medium transition-colors"
        >
          <RefreshCw size={13} className={isLoading ? "animate-spin text-primary" : "text-[#888]"} />
          Refresh
        </button>
      </div>

      {/* New Mission Launcher */}
      <form onSubmit={handleCreateTask} className="mb-8 p-5 bg-[#171717] border border-[#2e2e2e] rounded-xl shadow-lg">
        <label className="block text-xs font-semibold text-[#ccc] uppercase tracking-wider mb-2">Launch Autonomous Mission</label>
        <div className="flex gap-3 mb-3">
          <input
            type="text"
            value={newObjective}
            onChange={(e) => setNewObjective(e.target.value)}
            placeholder="e.g. Inspect tests, fix syntax in calculator.py, and write a verification report in report.md"
            className="flex-1 bg-[#101010] border border-[#333] rounded-lg px-4 py-2.5 text-sm text-[#eee] focus:outline-none focus:border-primary font-mono placeholder:text-[#555]"
          />
          <select
            value={newMode}
            onChange={(e) => setNewMode(e.target.value)}
            className="bg-[#101010] border border-[#333] text-xs text-[#ccc] rounded-lg px-3 py-2.5 focus:outline-none focus:border-primary font-mono"
          >
            <option value="SUPERVISED">Supervised (Ask Approvals)</option>
            <option value="AUTONOMOUS_SCOPED">Autonomous Scoped</option>
            <option value="ASSIST">Assist (Read-Only)</option>
          </select>
          <button
            type="submit"
            disabled={isSubmitting || !newObjective.trim()}
            className="flex items-center gap-2 px-5 py-2.5 bg-primary text-black font-semibold rounded-lg text-xs hover:bg-primary/90 disabled:opacity-50 transition-colors"
          >
            <Plus size={15} />
            {isSubmitting ? "Launching..." : "Launch"}
          </button>
        </div>
        {statusMsg && <p className="text-xs text-primary font-mono">{statusMsg}</p>}
      </form>

      {/* Two Column Layout: Tasks List & Active Mission Detail */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Missions List */}
        <div className="space-y-3">
          <h3 className="text-xs font-bold text-[#888] uppercase tracking-wider mb-2">Missions ({tasks.length})</h3>
          {tasks.length === 0 ? (
            <div className="p-6 bg-[#141414] border border-[#242424] rounded-xl text-center text-xs text-[#666]">
              No active missions. Launch an objective above!
            </div>
          ) : (
            tasks.map((task) => (
              <div
                key={task.id}
                onClick={() => setSelectedTask(task)}
                className={`p-4 rounded-xl border cursor-pointer transition-all ${
                  selectedTask?.id === task.id
                    ? "bg-[#1f1f1f] border-primary/60 shadow-md"
                    : "bg-[#141414] border-[#252525] hover:border-[#383838]"
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[10px] font-mono text-[#777]">{task.id}</span>
                  {getStatusBadge(task.status)}
                </div>
                <h4 className="text-xs font-medium text-[#e0e0e0] line-clamp-2 mb-2">{task.objective}</h4>
                <div className="flex items-center justify-between text-[11px] text-[#666] font-mono">
                  <span>Steps: {task.steps?.length || 0}</span>
                  <span className="capitalize">{task.mode.toLowerCase()}</span>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Right Column: Mission Detail */}
        <div className="lg:col-span-2">
          {selectedTask ? (
            <div className="bg-[#151515] border border-[#282828] rounded-xl p-6">
              {/* Mission Controls Bar */}
              <div className="flex items-center justify-between pb-4 border-b border-[#252525] mb-5">
                <div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-mono text-[#888]">{selectedTask.id}</span>
                    {getStatusBadge(selectedTask.status)}
                  </div>
                  <h3 className="text-base font-semibold text-white mt-1">{selectedTask.objective}</h3>
                </div>
                <div className="flex items-center gap-2">
                  {selectedTask.status === "PAUSED" || selectedTask.status === "READY" ? (
                    <button
                      onClick={() => handleRun(selectedTask.id)}
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 rounded text-xs hover:bg-emerald-500/30"
                    >
                      <Play size={12} /> Run
                    </button>
                  ) : null}
                  {selectedTask.status === "RUNNING" ? (
                    <button
                      onClick={() => handlePause(selectedTask.id)}
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-amber-500/20 text-amber-400 border border-amber-500/30 rounded text-xs hover:bg-amber-500/30"
                    >
                      <Pause size={12} /> Pause
                    </button>
                  ) : null}
                  {selectedTask.status !== "COMPLETED" && selectedTask.status !== "CANCELLED" ? (
                    <button
                      onClick={() => handleCancel(selectedTask.id)}
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-red-500/20 text-red-400 border border-red-500/30 rounded text-xs hover:bg-red-500/30"
                    >
                      <XCircle size={12} /> Cancel
                    </button>
                  ) : null}
                </div>
              </div>

              {/* Pending Approvals Alert Banner */}
              {selectedTask.pending_approvals && selectedTask.pending_approvals.length > 0 && (
                <div className="mb-6 p-4 bg-amber-950/30 border border-amber-600/40 rounded-xl space-y-3">
                  <div className="flex items-center gap-2 text-amber-400 font-semibold text-xs uppercase tracking-wider">
                    <ShieldCheck size={16} /> User Authorization Required
                  </div>
                  {selectedTask.pending_approvals.map((appr) => (
                    <div key={appr.id} className="bg-[#121212] p-3 rounded-lg border border-amber-900/40">
                      <div className="flex items-center justify-between mb-1.5">
                        <span className="font-mono text-xs text-amber-300 font-medium">Tool: {appr.tool_invocation.tool_name}</span>
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/20 text-amber-400">{appr.permission_tier}</span>
                      </div>
                      <p className="text-xs text-[#bbb] mb-3">{appr.description}</p>
                      <div className="flex gap-2 justify-end">
                        <button
                          onClick={() => handleApproval(selectedTask.id, appr.id, false)}
                          className="px-3 py-1 text-xs bg-red-500/20 text-red-300 border border-red-500/30 rounded hover:bg-red-500/30"
                        >
                          Reject
                        </button>
                        <button
                          onClick={() => handleApproval(selectedTask.id, appr.id, true)}
                          className="px-3 py-1 text-xs bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 rounded hover:bg-emerald-500/30"
                        >
                          Approve & Execute
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Step Timeline */}
              <div className="space-y-4">
                <h4 className="text-xs font-bold text-[#888] uppercase tracking-wider">Step Execution Timeline</h4>
                {selectedTask.steps && selectedTask.steps.length > 0 ? (
                  selectedTask.steps.map((step, idx) => (
                    <div key={step.id || idx} className="p-4 bg-[#1a1a1a] border border-[#2b2b2b] rounded-xl">
                      <div className="flex items-center justify-between mb-2">
                        <div className="flex items-center gap-2">
                          <span className="w-5 h-5 rounded-full bg-[#2a2a2a] text-[10px] font-mono flex items-center justify-center text-primary font-bold">
                            {step.sequence_num}
                          </span>
                          <h5 className="text-xs font-medium text-white">{step.name}</h5>
                        </div>
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#252525] text-[#aaa]">
                          {step.status}
                        </span>
                      </div>
                      <p className="text-xs text-[#888] mb-3 ml-7">{step.description}</p>

                      {/* Tool Invocations inside step */}
                      {step.tool_results && step.tool_results.length > 0 && (
                        <div className="ml-7 space-y-2 mt-2 pt-2 border-t border-[#252525]">
                          <span className="text-[10px] font-mono uppercase text-[#666]">Tool Invocations & Verified Results</span>
                          {step.tool_results.map((tr, tIdx) => (
                            <div key={tIdx} className="bg-[#121212] p-2.5 rounded border border-[#262626] font-mono text-xs">
                              <div className="flex items-center justify-between mb-1">
                                <span className="text-primary font-bold">{tr.tool_name}</span>
                                <span className={`text-[10px] ${tr.success ? "text-emerald-400" : "text-red-400"}`}>
                                  {tr.success ? "✓ Success" : "✕ Failed"} ({Math.round(tr.duration_ms)}ms)
                                </span>
                              </div>
                              {tr.error && <p className="text-red-400 text-[11px] mt-1">{tr.error}</p>}
                              {tr.output && (
                                <pre className="text-[#888] text-[11px] overflow-x-auto max-h-24 whitespace-pre-wrap">
                                  {typeof tr.output === 'object' ? JSON.stringify(tr.output, null, 2) : String(tr.output)}
                                </pre>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Verification Results */}
                      {step.verification_results && step.verification_results.length > 0 && (
                        <div className="ml-7 mt-2 pt-2 border-t border-[#252525] flex items-center gap-2 text-xs font-mono">
                          <span className="text-[#666]">Verification:</span>
                          {step.verification_results.map((vr, vIdx) => (
                            <span key={vIdx} className={vr.passed ? "text-emerald-400" : "text-red-400"}>
                              {vr.rule_type}: {vr.passed ? "Passed" : "Failed"}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                ) : (
                  <div className="p-4 bg-[#181818] rounded-xl text-xs text-[#666] text-center font-mono">
                    Generating execution plan...
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="p-12 bg-[#151515] border border-[#252525] rounded-xl text-center text-xs text-[#666]">
              Select a mission on the left or launch a new mission to view live step execution.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
