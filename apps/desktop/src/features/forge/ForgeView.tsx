import React, { useState, useEffect } from 'react';
import { 
  Cpu, 
  Sparkles, 
  Layers, 
  Database, 
  Play, 
  RefreshCw, 
  CheckCircle2, 
  FileCode, 
  ShieldCheck, 
  TrendingDown, 
  Clock, 
  ChevronRight,
  Filter
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';

export function ForgeView() {
  const [activeTab, setActiveTab] = useState<'overview' | 'trajectories' | 'skills' | 'training'>('overview');
  const [stats, setStats] = useState({
    total_examples: 0,
    current_loss: null as number | null,
    intelligence_score: null as number | null,
    total_training_jobs: 0,
    latest_job_status: 'IDLE',
    recent_activity: [] as any[]
  });
  const [trajectories, setTrajectories] = useState<any[]>([]);
  const [skills, setSkills] = useState<any[]>([]);
  const [trainingJobs, setTrainingJobs] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const fetchStats = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8000/forge/stats');
      if (res.ok) {
        const data = await res.json();
        setStats(data);
      }
    } catch (e) {
      console.warn('Forge stats offline', e);
    }
  };

  const fetchTrajectories = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8000/forge/trajectories');
      if (res.ok) {
        const data = await res.json();
        setTrajectories(data.trajectories || []);
      }
    } catch (e) {
      console.warn('Trajectories fetch offline', e);
    }
  };

  const fetchSkills = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8000/forge/skills');
      if (res.ok) {
        const data = await res.json();
        setSkills(data.skills || []);
      }
    } catch (e) {
      console.warn('Skills fetch offline', e);
    }
  };

  const fetchJobs = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8000/forge/train/jobs');
      if (res.ok) {
        const data = await res.json();
        setTrainingJobs(data.jobs || []);
      }
    } catch (e) {
      console.warn('Training jobs fetch offline', e);
    }
  };

  const refreshAll = () => {
    setIsLoading(true);
    Promise.all([fetchStats(), fetchTrajectories(), fetchSkills(), fetchJobs()]).finally(() => {
      setIsLoading(false);
    });
  };

  useEffect(() => {
    refreshAll();
  }, []);

  const handleCurateDataset = async () => {
    setIsSubmitting(true);
    try {
      await fetch('http://127.0.0.1:8000/forge/dataset/curate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ min_success_rate: 1.0 })
      });
      refreshAll();
    } catch (e) {
      console.error(e);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStartTraining = async () => {
    setIsSubmitting(true);
    try {
      await fetch('http://127.0.0.1:8000/forge/train/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          base_model: 'nullpk-3b.gguf',
          epochs: 3,
          learning_rate: 0.0002,
          lora_r: 16
        })
      });
      refreshAll();
    } catch (e) {
      console.error(e);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top Header */}
      <div className="h-12 px-6 border-b border-[var(--border-subtle)] flex items-center justify-between bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-3">
          <h2 className="nexus-h2 text-[15px]">The Forge — Intelligence Laboratory</h2>
          <Badge variant="accent" size="sm">Self-Improving</Badge>
        </div>

        <div className="flex items-center gap-2">
          {/* Tabs */}
          <div className="flex items-center gap-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-0.5 text-[11px]">
            {(['overview', 'trajectories', 'skills', 'training'] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`px-2.5 py-0.5 rounded-[var(--radius-xs)] font-medium capitalize transition-colors ${
                  activeTab === tab
                    ? 'bg-[var(--accent-primary)] text-white'
                    : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                }`}
              >
                {tab}
              </button>
            ))}
          </div>

          <Button
            variant="ghost"
            size="sm"
            icon={<RefreshCw size={13} className={isLoading ? 'animate-spin' : ''} />}
            onClick={refreshAll}
            title="Refresh Metrics"
          />
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-5xl mx-auto space-y-6">
          {/* Top Metrics Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Verified Trajectories
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">
                {stats.total_examples || trajectories.length}
              </div>
              <span className="text-[11px] text-[var(--status-success)] flex items-center gap-1">
                <ShieldCheck size={12} /> Success provenance only
              </span>
            </Card>

            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Extracted Skills
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">
                {skills.length}
              </div>
              <span className="text-[11px] text-[var(--text-muted)]">Synthesized tools</span>
            </Card>

            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Training Loss
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">
                {stats.current_loss !== null ? stats.current_loss.toFixed(4) : '—'}
              </div>
              <span className="text-[11px] text-[var(--text-muted)]">Empirical cross-entropy</span>
            </Card>

            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Training Status
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">
                {stats.latest_job_status}
              </div>
              <span className="text-[11px] text-[var(--text-muted)]">Background QLoRA</span>
            </Card>
          </div>

          {/* Tab Views */}
          {activeTab === 'overview' && (
            <div className="space-y-6">
              <Card className="p-4 sm:p-5 space-y-4">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 sm:gap-4">
                  <div>
                    <h3 className="nexus-h2 text-[15px]">Autonomous Self-Distillation Engine</h3>
                    <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                      Nexus records real verified agent executions, scrubs sensitive credentials, curates balanced 80/20 train/eval datasets, and fine-tunes local models with verifiable rollback safety.
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={handleCurateDataset}
                      disabled={isSubmitting}
                    >
                      Curate Dataset
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      icon={<Play size={12} />}
                      onClick={handleStartTraining}
                      disabled={isSubmitting}
                    >
                      Trigger QLoRA
                    </Button>
                  </div>
                </div>

                <div className="border-t border-[var(--border-subtle)] pt-4 grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4 text-[12px]">
                  <div>
                    <span className="text-[var(--text-muted)]">Base Weights:</span>
                    <div className="font-mono font-medium text-[var(--text-primary)]">nullpk-3b.gguf</div>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Format:</span>
                    <div className="font-mono font-medium text-[var(--text-primary)]">LoRA Adapters (GGUF / PEFT)</div>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Security Gate:</span>
                    <div className="font-mono font-medium text-[var(--status-success)]">Rollback Lineage Active</div>
                  </div>
                </div>
              </Card>

              {/* Recent Trajectories snippet */}
              <div className="space-y-2">
                <h4 className="text-[13px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                  Recent Verified Workflows
                </h4>
                {trajectories.length === 0 ? (
                  <Card className="p-8 text-center text-[12px] text-[var(--text-muted)]">
                    No verified training trajectories recorded yet. Run agent tasks in Mission Control to build the dataset.
                  </Card>
                ) : (
                  <div className="space-y-2">
                    {trajectories.slice(0, 5).map((t, idx) => (
                      <Card key={idx} className="p-3 flex items-center justify-between text-[12px]">
                        <div className="flex items-center gap-3">
                          <CheckCircle2 size={15} className="text-[var(--status-success)]" />
                          <div>
                            <div className="font-medium text-[var(--text-primary)]">{t.task_objective || t.id}</div>
                            <div className="text-[10px] text-[var(--text-muted)] font-mono">
                              Steps: {t.steps_count || 1} • Model: {t.model_used || 'nullpk'}
                            </div>
                          </div>
                        </div>
                        <Badge variant="success">Verified</Badge>
                      </Card>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {activeTab === 'trajectories' && (
            <div className="space-y-3">
              <h4 className="text-[13px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                Full Verified Trajectory Provenance
              </h4>
              {trajectories.length === 0 ? (
                <Card className="p-8 text-center text-[12px] text-[var(--text-muted)]">
                  No verified trajectories recorded yet.
                </Card>
              ) : (
                <div className="space-y-2">
                  {trajectories.map((t, idx) => (
                    <Card key={idx} className="p-4 space-y-2 text-[12px]">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-medium text-[var(--text-primary)]">{t.id}</span>
                        <Badge variant="success">Verified Success</Badge>
                      </div>
                      <p className="text-[var(--text-secondary)]">{t.task_objective}</p>
                      <div className="text-[11px] text-[var(--text-muted)] font-mono">
                        Redacted: {t.scrubbed ? 'Yes (Zero secrets)' : 'Clean'} • SHA256: {t.hash?.slice(0, 16)}...
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === 'skills' && (
            <div className="space-y-3">
              <h4 className="text-[13px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                Synthesized Reusable Skills
              </h4>
              {skills.length === 0 ? (
                <Card className="p-8 text-center text-[12px] text-[var(--text-muted)]">
                  No skills compiled yet. Click "Curate Dataset" to synthesize repeated successful action sequences into skills.
                </Card>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {skills.map((skill, idx) => (
                    <Card key={idx} className="p-4 space-y-1.5 text-[12px]">
                      <div className="flex items-center gap-2 font-medium text-[var(--text-primary)]">
                        <FileCode size={14} className="text-[var(--accent-primary)]" />
                        <span>{skill.name}</span>
                      </div>
                      <p className="text-[11px] text-[var(--text-secondary)]">{skill.description}</p>
                      <div className="text-[10px] text-[var(--text-muted)] font-mono">
                        Triggers: {skill.trigger_patterns?.join(', ') || 'Auto'}
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === 'training' && (
            <div className="space-y-3">
              <h4 className="text-[13px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                QLoRA Training Jobs History
              </h4>
              {trainingJobs.length === 0 ? (
                <Card className="p-8 text-center text-[12px] text-[var(--text-muted)]">
                  No training jobs submitted yet. Start training when dataset has reached sufficient verified examples.
                </Card>
              ) : (
                <div className="space-y-2">
                  {trainingJobs.map((job, idx) => (
                    <Card key={idx} className="p-4 flex items-center justify-between text-[12px]">
                      <div>
                        <div className="font-mono font-medium text-[var(--text-primary)]">{job.job_id}</div>
                        <div className="text-[11px] text-[var(--text-muted)]">
                          Epochs: {job.epochs} • Final Loss: {job.final_loss?.toFixed(4) || 'Pending'}
                        </div>
                      </div>
                      <Badge variant={job.status === 'COMPLETED' ? 'success' : 'accent'}>
                        {job.status}
                      </Badge>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
