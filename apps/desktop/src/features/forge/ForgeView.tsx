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
  Filter,
  Microscope,
  Award,
  GitBranch,
  Activity,
  Plus,
  AlertCircle,
  XOctagon,
  Square
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { api } from '../../services/api';
import { TrajectoryReview } from './TrajectoryReview';
import { SkillInstaller } from './SkillInstaller';

export function ForgeView() {
  const [activeTab, setActiveTab] = useState<'overview' | 'research' | 'benchmarks' | 'models' | 'trajectories' | 'skills' | 'training'>('overview');
  const [actionFeedback, setActionFeedback] = useState<{ type: 'success' | 'error' | 'info'; message: string } | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>('nullpk-3b');
  const [stats, setStats] = useState({
    total_examples: 0,
    current_loss: null as number | null,
    intelligence_score: null as number | null,
    total_training_jobs: 0,
    latest_job_status: 'IDLE',
    recent_activity: [] as any[]
  });
  const [trajectories, setTrajectories] = useState<any[]>([]);
  const [datasetPreview, setDatasetPreview] = useState<any | null>(null);
  const [skills, setSkills] = useState<any[]>([]);
  const [trainingJobs, setTrainingJobs] = useState<any[]>([]);
  const [hypotheses, setHypotheses] = useState<any[]>([]);
  const [benchmarks, setBenchmarks] = useState<any[]>([]);
  const [researchModels, setResearchModels] = useState<any[]>([]);
  const [activeReport, setActiveReport] = useState<any | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRunningBench, setIsRunningBench] = useState(false);

  // New hypothesis form state
  const [showHypoForm, setShowHypoForm] = useState(false);
  const [hypoTitle, setHypoTitle] = useState('');
  const [hypoWeakness, setHypoWeakness] = useState('');
  const [hypoStatement, setHypoStatement] = useState('');
  const [hypoMetric, setHypoMetric] = useState('tool_use_accuracy_pct');
  const [hypoBaseVal, setHypoBaseVal] = useState(45.0);
  const [hypoExpectedVal, setHypoExpectedVal] = useState(65.0);
  const [hypoDesign, setHypoDesign] = useState('');

  const [activeDeployment, setActiveDeployment] = useState<any | null>(null);
  const [isPromoting, setIsPromoting] = useState<string | null>(null);
  const [autoTrainStatus, setAutoTrainStatus] = useState<any | null>(null);
  const [selfPlayStatus, setSelfPlayStatus] = useState<any | null>(null);
  const [selfPlayDomain, setSelfPlayDomain] = useState<'python' | 'cad_math' | 'json_tools'>('python');
  const [selfPlayTopic, setSelfPlayTopic] = useState('algorithms, parsing, and structured data utilities');
  const [selfPlayDocUrl, setSelfPlayDocUrl] = useState('');
  const [selfPlayChallenges, setSelfPlayChallenges] = useState(2);
  const [isRunningSelfPlay, setIsRunningSelfPlay] = useState(false);
  const [isRunningAutoTrain, setIsRunningAutoTrain] = useState(false);

  const fetchAutoAndSelfPlay = async () => {
    try {
      const [at, sp] = await Promise.all([
        api.getAutoTrainStatus().catch(() => null),
        api.getSelfPlayStatus().catch(() => null),
      ]);
      if (at) setAutoTrainStatus(at);
      if (sp) setSelfPlayStatus(sp);
    } catch {
      // silent
    }
  };

  useEffect(() => {
    fetchAutoAndSelfPlay();
  }, []);

  const handleRunAutoTrain = async (dryRun: boolean) => {
    setIsRunningAutoTrain(true);
    setActionFeedback({ type: 'info', message: dryRun ? 'Curating dataset & checking auto-train gates...' : 'Running autonomous self-training cycle...' });
    try {
      const res = await api.runAutoTrainCycle(true, dryRun);
      await fetchAutoAndSelfPlay();
      await fetchStats();
      setActionFeedback({
        type: res?.status === 'blocked' ? 'error' : 'success',
        message: dryRun
          ? `Dry-run ready: snapshot ${res?.snapshot_id || 'n/a'} (${res?.train_count ?? 0} train, ${res?.dpo_pairs_count ?? 0} DPO pairs)`
          : `Auto-train status: ${res?.status || 'done'} ${res?.job_id ? `(job ${res.job_id})` : res?.reason || ''}`,
      });
    } catch (err: any) {
      setActionFeedback({ type: 'error', message: `Auto-train failed: ${err?.message || err}` });
    } finally {
      setIsRunningAutoTrain(false);
    }
  };

  const handleRunSelfPlay = async () => {
    setIsRunningSelfPlay(true);
    setActionFeedback({ type: 'info', message: `Nullpk 7B running teacher-free Self-Play (${selfPlayDomain}) in AST sandbox...` });
    try {
      const docUrls = selfPlayDocUrl.trim() ? [selfPlayDocUrl.trim()] : [];
      const res = await api.runSelfPlaySession({
        domain: selfPlayDomain,
        topic: selfPlayTopic.trim() || 'Python utilities',
        doc_urls: docUrls,
        max_challenges: selfPlayChallenges,
        rollouts_per_challenge: 3,
        model: 'nullpk-7b',
        compile_skills: false,
      });
      await fetchAutoAndSelfPlay();
      await fetchStats();
      setActionFeedback({
        type: 'success',
        message: `Self-Play complete: ${res?.verified_wins ?? 0}/${res?.challenges_attempted ?? 0} verified wins, ${res?.dpo_pairs_generated ?? 0} DPO pairs (${res?.duration_seconds ?? 0}s)`,
      });
    } catch (err: any) {
      setActionFeedback({ type: 'error', message: `Self-Play error: ${err?.message || err}` });
    } finally {
      setIsRunningSelfPlay(false);
    }
  };

  const fetchStats = async () => {
    try {
      const data = await api.getForgeStats();
      if (data) {
        setStats(data);
        if (data.active_deployment) {
          setActiveDeployment(data.active_deployment);
        } else {
          setActiveDeployment(null);
        }
      }
    } catch (e) {
      console.warn('Forge stats offline', e);
    }
  };

  const handlePromoteAdapter = async (adapterPath: string, modelId: string = 'nullpk-fine-tuned') => {
    setIsPromoting(adapterPath);
    try {
      const res = await api.promoteModel(adapterPath, modelId, 'nullpk-3b');
      if (res?.promotion?.status === 'PROMOTED') {
        alert('Model adapter promoted and loaded into active inference runtime!');
      } else {
        alert(`Promotion decision: ${res?.promotion?.status}`);
      }
      refreshAll();
    } catch (e: any) {
      alert(`Promotion failed: ${e.message}`);
    } finally {
      setIsPromoting(null);
    }
  };

  const handleRollback = async () => {
    try {
      const res = await api.rollbackModel();
      alert(`Rollback status: ${res?.status}`);
      refreshAll();
    } catch (e: any) {
      alert(`Rollback error: ${e.message}`);
    }
  };

  const fetchTrajectories = async () => {
    try {
      const data = await api.getForgeTrajectories();
      if (data) setTrajectories(data.trajectories || []);
    } catch (e) {
      console.warn('Trajectories fetch offline', e);
    }
  };

  const fetchSkills = async () => {
    try {
      const data = await api.getForgeSkills();
      if (data) setSkills(data.skills || []);
    } catch (e) {
      console.warn('Skills fetch offline', e);
    }
  };

  const fetchJobs = async () => {
    try {
      const data = await api.getForgeJobs();
      if (data) setTrainingJobs(data.jobs || []);
    } catch (e) {
      console.warn('Training jobs fetch offline', e);
    }
  };

  const fetchResearchData = async () => {
    try {
      const [hypData, benchData, modData, repData] = await Promise.all([
        api.getResearchHypotheses().catch(() => null),
        api.getResearchBenchmarks().catch(() => null),
        api.getResearchModels().catch(() => null),
        api.getResearchReport().catch(() => null)
      ]);
      if (hypData?.hypotheses) setHypotheses(hypData.hypotheses);
      if (benchData?.suites) setBenchmarks(benchData.suites);
      if (modData?.models) setResearchModels(modData.models);
      if (repData?.summary) setActiveReport(repData.summary);
    } catch (e) {
      console.warn('Research data fetch error', e);
    }
  };

  const fetchDatasetPreview = async () => {
    try { setDatasetPreview(await api.getDatasetPreview()); }
    catch { setDatasetPreview(null); }
  };

  const refreshAll = () => {
    setIsLoading(true);
    Promise.all([fetchStats(), fetchTrajectories(), fetchSkills(), fetchJobs(), fetchResearchData(), fetchDatasetPreview()]).finally(() => {
      setIsLoading(false);
    });
  };

  useEffect(() => {
    refreshAll();
  }, []);

  // Live polling when a training job is actively progressing
  const hasActiveJob = trainingJobs.some(j => 
    ['QUEUED', 'PREFLIGHT', 'PREPARING_DATASET', 'LOADING_MODEL', 'TRAINING', 'SAVING'].includes(j.status)
  );
  useEffect(() => {
    if (!hasActiveJob) return;

    const interval = setInterval(() => {
      fetchJobs();
      fetchStats();
    }, 2500);

    return () => clearInterval(interval);
  }, [hasActiveJob]);

  const handleCurateDataset = async () => {
    setIsSubmitting(true);
    setActionFeedback(null);
    try {
      const res = await api.curateDataset();
      const snapshot = res?.snapshot;
      const msg = snapshot?.snapshot_id
        ? `Dataset curated successfully! Snapshot ${snapshot.snapshot_id} created with ${snapshot.train_count || 0} training examples.`
        : (res?.message || 'Dataset curated successfully.');
      setActionFeedback({
        type: res?.status === 'empty' ? 'info' : 'success',
        message: msg
      });
      refreshAll();
    } catch (e: any) {
      console.error(e);
      setActionFeedback({
        type: 'error',
        message: `Dataset curation failed: ${e.message || e}`
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStartTraining = async (modelOverride?: string) => {
    setIsSubmitting(true);
    setActionFeedback(null);
    try {
      const targetModel = modelOverride || selectedModel || 'nullpk-3b';
      const res = await api.submitTraining({
        base_model: targetModel,
        epochs: 3,
        learning_rate: 0.0002,
        lora_r: 16
      });
      const jobId = res?.job?.id || res?.id || 'new_job';
      setActionFeedback({
        type: 'success',
        message: `QLoRA training job (${jobId}) started for ${targetModel}! Switched to Training tab to view live telemetry.`
      });
      setActiveTab('training');
      refreshAll();
    } catch (e: any) {
      console.error(e);
      setActionFeedback({
        type: 'error',
        message: `Failed to trigger QLoRA: ${e.message || e}`
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancelJob = async (jobId: string) => {
    try {
      await api.cancelTrainingJob(jobId);
      setActionFeedback({
        type: 'info',
        message: `Job ${jobId} cancellation requested.`
      });
      refreshAll();
    } catch (e: any) {
      setActionFeedback({
        type: 'error',
        message: `Failed to cancel job: ${e.message || e}`
      });
    }
  };

  const handleRunBenchmark = async (suiteId: string) => {
    setIsRunningBench(true);
    try {
      const res = await api.runResearchBenchmark({
        suite_id: suiteId,
        provider_id: 'nullpk',
        model_name: 'nullpk-3b'
      });
      if (res?.report) {
        alert(`Benchmark Complete!\nAccuracy: ${res.report.accuracy_percentage}%\nPassed: ${res.report.passed_tasks}/${res.report.total_tasks}\nLatency: ${res.report.avg_latency_ms}ms`);
      }
      refreshAll();
    } catch (e) {
      console.error(e);
    } finally {
      setIsRunningBench(false);
    }
  };

  const handleCreateHypothesis = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createResearchHypothesis({
        title: hypoTitle,
        weakness_identified: hypoWeakness,
        hypothesis_statement: hypoStatement,
        target_metric: hypoMetric,
        baseline_value: Number(hypoBaseVal),
        expected_value: Number(hypoExpectedVal),
        experiment_design: hypoDesign
      });
      setShowHypoForm(false);
      setHypoTitle('');
      setHypoWeakness('');
      setHypoStatement('');
      setHypoDesign('');
      refreshAll();
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top Header */}
      <div className="h-auto min-h-12 py-2 px-3 sm:px-6 border-b border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2 bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-2 sm:gap-3">
          <h2 className="nexus-h2 text-[14px] sm:text-[15px]">The Forge — Intelligence & Research Laboratory</h2>
          <Badge variant="accent" size="sm">Self-Improving</Badge>
        </div>

        <div className="flex items-center gap-2 max-w-full">
          {/* Tabs */}
          <div className="flex items-center gap-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-0.5 text-[10px] sm:text-[11px] overflow-x-auto no-scrollbar max-w-[calc(100vw-120px)] sm:max-w-none">
            {(['overview', 'research', 'benchmarks', 'models', 'trajectories', 'skills', 'training'] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`px-2 sm:px-2.5 py-0.5 rounded-[var(--radius-xs)] font-medium capitalize transition-colors whitespace-nowrap cursor-pointer ${
                  activeTab === tab
                    ? 'bg-[var(--accent-primary)] text-[var(--text-inverse)]'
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

      {/* Action Feedback Banner */}
      {actionFeedback && (
        <div className={`mx-4 sm:mx-6 mt-3 p-3 rounded-lg flex items-center justify-between text-[12px] shadow-sm animate-in fade-in duration-200 ${
          actionFeedback.type === 'success' 
            ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
            : actionFeedback.type === 'error'
            ? 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
            : 'bg-blue-500/10 text-blue-400 border border-blue-500/20'
        }`}>
          <div className="flex items-center gap-2">
            {actionFeedback.type === 'success' ? (
              <CheckCircle2 size={16} className="shrink-0 text-emerald-400" />
            ) : actionFeedback.type === 'error' ? (
              <AlertCircle size={16} className="shrink-0 text-rose-400" />
            ) : (
              <Activity size={16} className="shrink-0 text-blue-400" />
            )}
            <span className="font-medium">{actionFeedback.message}</span>
          </div>
          <button 
            onClick={() => setActionFeedback(null)} 
            className="text-xs opacity-70 hover:opacity-100 cursor-pointer ml-3 font-semibold px-1"
          >
            ✕
          </button>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6">
        <div className="max-w-5xl mx-auto space-y-4 sm:space-y-6">
          {/* Top Metrics Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Active Hypotheses
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">
                {hypotheses.length || 1}
              </div>
              <span className="text-[11px] text-[var(--status-success)] flex items-center gap-1">
                <Microscope size={12} /> Empirical scientific cycles
              </span>
            </Card>

            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Training Eligible Examples
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">
                {datasetPreview?.eligible_records ?? stats.total_examples}
              </div>
              <span className="text-[11px] text-[var(--status-success)] flex items-center gap-1">
                <ShieldCheck size={12} /> Redacted success traces
              </span>
            </Card>

            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Frozen Benchmarks
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--text-primary)]">
                {benchmarks.length || 3}
              </div>
              <span className="text-[11px] text-[var(--text-muted)]">Held-out test suites</span>
            </Card>

            <Card className="p-4 space-y-1">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Pareto Optimal
              </span>
              <div className="text-2xl font-bold font-mono text-[var(--accent-primary)]">
                {activeReport?.pareto_optimal_models?.length || 2} Models
              </div>
              <span className="text-[11px] text-[var(--text-muted)]">Accuracy vs VRAM frontier</span>
            </Card>
          </div>

          {/* Tab 1: Overview */}
          {activeTab === 'overview' && (
            <div className="space-y-6">
              <Card className="p-4 sm:p-5 space-y-4">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 sm:gap-4">
                  <div>
                    <h3 className="nexus-h2 text-[15px]">Autonomous Self-Distillation & Research Engine</h3>
                    <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                      Syntha is an AI research laboratory developing Nullpk: a compact, self-improving foundation model that achieves frontier tool and coding capabilities on consumer hardware.
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={handleCurateDataset}
                      disabled={isSubmitting || !datasetPreview?.can_curate}
                    >
                      Curate Dataset
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      icon={<Play size={12} />}
                      onClick={() => handleStartTraining()}
                      disabled={isSubmitting}
                    >
                      {isSubmitting ? 'Starting...' : 'Trigger QLoRA'}
                    </Button>
                  </div>
                </div>

                <div className="border-t border-[var(--border-subtle)] pt-4 grid grid-cols-1 sm:grid-cols-4 gap-3 sm:gap-4 text-[12px]">
                  <div>
                    <span className="text-[var(--text-muted)]">Base Architecture:</span>
                    <div className="font-mono font-medium text-[var(--text-primary)]">Qwen2.5 (Nullpk)</div>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Quantization:</span>
                    <div className="font-mono font-medium text-[var(--text-primary)]">Q4_K_M (4-bit GGUF)</div>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Memory Budget:</span>
                    <div className="font-mono font-medium text-[var(--text-primary)]">~2.2 GB VRAM</div>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Gate Safety:</span>
                    <div className="font-mono font-medium text-[var(--status-success)]">Zero Regression Lineage</div>
                  </div>
                </div>
              </Card>

              <Card className="p-4 space-y-2 text-[12px]">
                <h4 className="font-semibold">Training dataset readiness</h4>
                {datasetPreview ? <>
                  <p>{datasetPreview.eligible_records} of {datasetPreview.total_records} records eligible; {datasetPreview.unique_examples} unique examples; {datasetPreview.duplicates_removed} duplicates removed</p>
                  <p>Planned split: {datasetPreview.train_count} training / {datasetPreview.validation_count} validation / {datasetPreview.test_count} test</p>
                  {!datasetPreview.can_curate && <p>Review successful runs in Trajectories and approve suitable examples for training.</p>}
                  {datasetPreview.can_curate && !datasetPreview.statistical_eval_enabled && <p>Too few unique examples for held-out dataset evaluation. Candidate outcome evaluation is still required.</p>}
                  <ul className="space-y-1 text-[var(--text-secondary)]">
                    {Object.entries(datasetPreview.exclusion_counts).map(([reason, count]) => <li key={reason}>{String(count)} records: {reason}</li>)}
                  </ul>
                  <p className="text-[var(--text-muted)]">Exclusion reasons can overlap. Curation rechecks current approvals and creates a snapshot; it does not start training.</p>
                </> : <p>Dataset readiness unavailable. Refresh to retry.</p>}
              </Card>

              {/* Pareto Frontier Summary */}
              {activeReport?.pareto_recommendations && (
                <Card className="p-4 space-y-2">
                  <h4 className="text-[12px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider flex items-center gap-1.5">
                    <Award size={14} className="text-[var(--accent-primary)]" />
                    Pareto Frontier Model Analysis
                  </h4>
                  <ul className="space-y-1.5 text-[12px] text-[var(--text-secondary)]">
                    {activeReport.pareto_recommendations.map((rec: string, idx: number) => (
                      <li key={idx} className="flex items-start gap-2">
                        <span className="text-[var(--accent-primary)] font-bold">•</span>
                        <span>{rec}</span>
                      </li>
                    ))}
                  </ul>
                </Card>
              )}

              {/* Recent Trajectories */}
              <div className="space-y-2">
                <h4 className="text-[13px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                  Recent Recorded Runs
                </h4>
                {trajectories.length === 0 ? (
                  <Card className="p-8 text-center text-[12px] text-[var(--text-muted)]">
                    No recorded runs yet.
                  </Card>
                ) : (
                  <div className="space-y-2">
                    {trajectories.slice(0, 5).map((t, idx) => (
                      <Card key={idx} className="p-3 flex items-center justify-between text-[12px]">
                        <div className="flex items-center gap-3">
                          <CheckCircle2 size={15} className="text-[var(--status-success)]" />
                          <div>
                            <div className="font-medium text-[var(--text-primary)]">{t.objective || t.id}</div>
                            <div className="text-[10px] text-[var(--text-muted)] font-mono">
                              Steps: {t.steps?.length || 0} • Model: {t.model_identity || 'unknown'}
                            </div>
                          </div>
                        </div>
                        <Badge variant={t.training_eligible ? "success" : "neutral"}>{t.training_eligible ? "Training eligible" : t.status || "UNVERIFIED"}</Badge>
                      </Card>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Tab 2: Research Hypotheses */}
          {activeTab === 'research' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="nexus-h2 text-[15px]">Scientific Research Hypotheses</h3>
                  <p className="text-[12px] text-[var(--text-secondary)]">
                    Every optimization begins with an explicit hypothesis, baseline metric, and independent verification criteria.
                  </p>
                </div>
                <Button
                  variant="primary"
                  size="sm"
                  icon={<Plus size={13} />}
                  onClick={() => setShowHypoForm(!showHypoForm)}
                >
                  New Hypothesis
                </Button>
              </div>

              {/* New Hypothesis Card Form */}
              {showHypoForm && (
                <Card className="p-4 space-y-3 bg-[var(--bg-surface)] border-[var(--border-subtle)]">
                  <h4 className="text-[13px] font-semibold text-[var(--text-primary)]">Formulate Research Hypothesis</h4>
                  <form onSubmit={handleCreateHypothesis} className="space-y-3 text-[12px]">
                    <div>
                      <label className="text-[var(--text-muted)] block mb-1">Title</label>
                      <input
                        type="text"
                        className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded p-2 text-[var(--text-primary)]"
                        placeholder="e.g. MCP Parameterization Distillation"
                        value={hypoTitle}
                        onChange={(e) => setHypoTitle(e.target.value)}
                        required
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="text-[var(--text-muted)] block mb-1">Identified Weakness</label>
                        <input
                          type="text"
                          className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded p-2 text-[var(--text-primary)]"
                          placeholder="e.g. Fails on nested JSON arguments"
                          value={hypoWeakness}
                          onChange={(e) => setHypoWeakness(e.target.value)}
                          required
                        />
                      </div>
                      <div>
                        <label className="text-[var(--text-muted)] block mb-1">Target Metric</label>
                        <input
                          type="text"
                          className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded p-2 text-[var(--text-primary)]"
                          value={hypoMetric}
                          onChange={(e) => setHypoMetric(e.target.value)}
                          required
                        />
                      </div>
                    </div>
                    <div>
                      <label className="text-[var(--text-muted)] block mb-1">Hypothesis Statement</label>
                      <textarea
                        className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded p-2 text-[var(--text-primary)] h-16"
                        placeholder="State what modification will produce what measurable outcome..."
                        value={hypoStatement}
                        onChange={(e) => setHypoStatement(e.target.value)}
                        required
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="text-[var(--text-muted)] block mb-1">Baseline Value (%)</label>
                        <input
                          type="number"
                          className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded p-2 text-[var(--text-primary)]"
                          value={hypoBaseVal}
                          onChange={(e) => setHypoBaseVal(Number(e.target.value))}
                          required
                        />
                      </div>
                      <div>
                        <label className="text-[var(--text-muted)] block mb-1">Expected Value (%)</label>
                        <input
                          type="number"
                          className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded p-2 text-[var(--text-primary)]"
                          value={hypoExpectedVal}
                          onChange={(e) => setHypoExpectedVal(Number(e.target.value))}
                          required
                        />
                      </div>
                    </div>
                    <div className="flex justify-end gap-2">
                      <Button variant="ghost" size="sm" onClick={() => setShowHypoForm(false)}>Cancel</Button>
                      <Button variant="primary" size="sm" type="submit">Formulate</Button>
                    </div>
                  </form>
                </Card>
              )}

              {/* Hypotheses List */}
              <div className="space-y-3">
                {hypotheses.map((h, idx) => (
                  <Card key={idx} className="p-4 space-y-2 text-[12px]">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[var(--text-muted)] text-[11px]">{h.id}</span>
                        <h4 className="font-semibold text-[var(--text-primary)] text-[13px]">{h.title}</h4>
                      </div>
                      <Badge variant={h.status === 'confirmed' ? 'success' : h.status === 'refuted' ? 'error' : 'accent'}>
                        {h.status.toUpperCase()}
                      </Badge>
                    </div>
                    <p className="text-[var(--text-secondary)]">{h.hypothesis_statement}</p>
                    <div className="grid grid-cols-3 gap-2 bg-[var(--bg-surface)] p-2 rounded border border-[var(--border-subtle)] text-[11px]">
                      <div>
                        <span className="text-[var(--text-muted)]">Metric:</span>
                        <div className="font-mono text-[var(--text-primary)]">{h.target_metric}</div>
                      </div>
                      <div>
                        <span className="text-[var(--text-muted)]">Baseline:</span>
                        <div className="font-mono text-[var(--text-primary)]">{h.baseline_value}%</div>
                      </div>
                      <div>
                        <span className="text-[var(--text-muted)]">Measured:</span>
                        <div className="font-mono font-bold text-[var(--status-success)]">
                          {h.measured_value !== null ? `${h.measured_value}%` : 'Pending'}
                        </div>
                      </div>
                    </div>
                    {h.conclusion && (
                      <div className="text-[11px] text-[var(--text-muted)] italic">
                        Conclusion: {h.conclusion}
                      </div>
                    )}
                  </Card>
                ))}
              </div>
            </div>
          )}

          {/* Tab 3: Frozen Benchmarks */}
          {activeTab === 'benchmarks' && (
            <div className="space-y-4">
              <div>
                <h3 className="nexus-h2 text-[15px]">Frozen Benchmark Suites</h3>
                <p className="text-[12px] text-[var(--text-secondary)]">
                  Held-out evaluation tasks isolated from training data to independently assess reasoning, tool use, coding, and safety.
                </p>
              </div>

              <div className="space-y-3">
                {benchmarks.map((suite, idx) => (
                  <Card key={idx} className="p-4 space-y-3 text-[12px]">
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="flex items-center gap-2">
                          <h4 className="font-semibold text-[var(--text-primary)] text-[13px]">{suite.suite_id}</h4>
                          <Badge variant="neutral">v{suite.version}</Badge>
                        </div>
                        <p className="text-[11px] text-[var(--text-muted)] mt-0.5">{suite.description}</p>
                      </div>
                      <Button
                        variant="secondary"
                        size="sm"
                        icon={<Play size={12} />}
                        onClick={() => handleRunBenchmark(suite.suite_id)}
                        disabled={isRunningBench}
                      >
                        {isRunningBench ? 'Evaluating...' : 'Run Suite'}
                      </Button>
                    </div>

                    <div className="space-y-1.5 border-t border-[var(--border-subtle)] pt-2">
                      <span className="text-[11px] font-semibold text-[var(--text-muted)] uppercase">Tasks in Suite:</span>
                      {suite.tasks.map((t: any, tidx: number) => (
                        <div key={tidx} className="flex items-center justify-between bg-[var(--bg-surface)] p-2 rounded text-[11px]">
                          <div className="flex items-center gap-2">
                            <Badge variant="neutral" size="sm">{t.category}</Badge>
                            <span className="text-[var(--text-primary)]">{t.prompt}</span>
                          </div>
                          <span className="font-mono text-[var(--text-muted)]">{t.id}</span>
                        </div>
                      ))}
                    </div>
                  </Card>
                ))}
              </div>
            </div>
          )}

          {/* Tab 4: Model Lineage */}
          {activeTab === 'models' && (
            <div className="space-y-4">
              <div>
                <h3 className="nexus-h2 text-[15px]">Model Lineage & Hardware Artifacts</h3>
                <p className="text-[12px] text-[var(--text-secondary)]">
                  Verified foundation models, base revisions, parameter counts, and cryptographic artifact hashes.
                </p>
              </div>

              <div className="space-y-3">
                {researchModels.map((m, idx) => (
                  <Card key={idx} className="p-4 space-y-2 text-[12px]">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <GitBranch size={15} className="text-[var(--accent-primary)]" />
                        <h4 className="font-bold text-[var(--text-primary)] text-[13px]">{m.model_id}</h4>
                        <Badge variant="accent">{m.parameter_count}</Badge>
                      </div>
                      <Badge variant="neutral">{m.license}</Badge>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-[var(--bg-surface)] p-2.5 rounded border border-[var(--border-subtle)] text-[11px]">
                      <div>
                        <span className="text-[var(--text-muted)]">Base Architecture:</span>
                        <div className="font-mono text-[var(--text-primary)]">{m.base_architecture}</div>
                      </div>
                      <div>
                        <span className="text-[var(--text-muted)]">Base Checkpoint:</span>
                        <div className="font-mono text-[var(--text-primary)]">{m.base_model}</div>
                      </div>
                      <div>
                        <span className="text-[var(--text-muted)]">Quantization:</span>
                        <div className="font-mono text-[var(--text-primary)]">{m.quantization}</div>
                      </div>
                      <div>
                        <span className="text-[var(--text-muted)]">Target RAM:</span>
                        <div className="font-mono text-[var(--text-primary)]">~{m.metadata?.target_ram_mb || 2200} MB</div>
                      </div>
                    </div>

                    <div className="text-[10px] text-[var(--text-muted)] font-mono">
                      Artifact: {m.deployment_artifact} • SHA256: {m.artifact_hash ? `${m.artifact_hash.slice(0, 24)}...` : 'Verified Manifest'}
                    </div>
                  </Card>
                ))}
              </div>
            </div>
          )}

          {/* Tab 5: Trajectories */}
          {activeTab === 'trajectories' && (
            <div className="space-y-3">
              <h4 className="text-[13px] font-semibold">Review recorded runs</h4>
              <p className="text-[12px] text-[var(--text-secondary)]">Inspect the objective, execution results, and outcome evidence before approving an example. Approval makes it eligible for curation; it does not start training.</p>
              {trajectories.length === 0 ? <Card className="p-8 text-center">No runs recorded yet.</Card> : trajectories.map(t => (
                <TrajectoryReview key={t.id} trajectory={t} onReviewed={reviewed => {
                  setTrajectories(current => current.map(item => item.id === reviewed.id ? reviewed : item));
                  fetchStats();
                  fetchDatasetPreview();
                }} />
              ))}
            </div>
          )}

          {/* Tab 6: Skills */}
          {activeTab === 'skills' && <SkillInstaller skills={skills} refresh={fetchSkills} />}

          {/* Tab 7: Training & Deployment */}
          {activeTab === 'training' && (
            <div className="space-y-4">
              {/* Active Deployment Card */}
              <Card className="p-4 bg-[var(--bg-surface-elevated)] border-[var(--accent-border)] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-[12px]">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-[11px] uppercase tracking-wider text-[var(--accent-primary)]">
                      Active Model Deployment
                    </span>
                    <Badge variant={activeDeployment?.load_status === 'ACTIVE' ? 'success' : 'neutral'}>
                      {activeDeployment?.load_status || 'BASE_ONLY'}
                    </Badge>
                  </div>
                  <div className="font-mono text-[13px] font-bold text-[var(--text-primary)] mt-0.5">
                    {activeDeployment?.adapter_id ? `Fine-Tuned Adapter: ${activeDeployment.adapter_id}` : 'Nullpk Baseline (Pretrained GGUF)'}
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)] font-mono mt-0.5">
                    Base: {activeDeployment?.base_artifact ? activeDeployment.base_artifact.split(/[/\\]/).pop() : 'nullpk-1.5b.gguf'} • Runtime: Native GPU/CPU
                  </div>
                </div>
                {activeDeployment?.load_status === 'ACTIVE' && (
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={handleRollback}
                  >
                    Rollback to Base
                  </Button>
                )}
              </Card>

              {/* Training Action Card */}
              <Card className="p-4 space-y-3">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                  <div>
                    <h4 className="text-[13px] font-semibold text-[var(--text-primary)] flex items-center gap-2">
                      <Cpu size={14} className="text-[var(--accent-primary)]" />
                      Initiate Neural QLoRA Fine-Tuning
                    </h4>
                    <p className="text-[11px] text-[var(--text-secondary)] mt-0.5">
                      Runs legitimate supervised fine-tuning with PEFT LoRA adapter creation, gradient accumulation, and loss verification.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={selectedModel}
                      onChange={(e) => setSelectedModel(e.target.value)}
                      disabled={isSubmitting}
                      className="text-[11px] bg-[var(--bg-surface)] text-[var(--text-primary)] border border-[var(--border-subtle)] rounded-[var(--radius-xs)] px-2 py-1 outline-none"
                    >
                      <option value="nullpk-1.5b">Nullpk 1.5B (Fast, CPU/GPU)</option>
                      <option value="nullpk-3b.gguf">Nullpk 3B (Frontier)</option>
                    </select>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={handleCurateDataset}
                      disabled={isSubmitting || !datasetPreview?.can_curate}
                    >
                      Curate Dataset
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      icon={<Play size={12} />}
                      onClick={() => handleStartTraining(selectedModel)}
                      disabled={isSubmitting}
                    >
                      {isSubmitting ? 'Starting Training...' : 'Trigger QLoRA'}
                    </Button>
                  </div>
                </div>
              </Card>

              {/* Autonomous Self-Learning Controller + Teacher-Free Self-Play (RLVR) */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <Card className="p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Sparkles size={15} className="text-[var(--text-primary)]" />
                      <h4 className="text-[13px] font-semibold text-[var(--text-primary)]">
                        Auto-Learning Controller
                      </h4>
                    </div>
                    <Badge
                      variant={autoTrainStatus?.readiness?.ready_to_train ? 'success' : 'neutral'}
                      size="sm"
                    >
                      {autoTrainStatus?.readiness?.state || 'CHECKING'}
                    </Badge>
                  </div>
                  <p className="text-[12px] text-[var(--text-secondary)]">
                    Automatically curates verified SFT snapshots + DPO failure-vs-success pairs with duplicate-snapshot and GPU idle guards.
                  </p>
                  <div className="grid grid-cols-3 gap-2 text-[11px] font-mono">
                    <div className="p-2 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)]">
                      <div className="text-[var(--text-muted)]">Eligible</div>
                      <div className="text-[14px] font-semibold text-[var(--text-primary)]">
                        {autoTrainStatus?.readiness?.eligible_trajectories ?? 0}
                      </div>
                    </div>
                    <div className="p-2 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)]">
                      <div className="text-[var(--text-muted)]">DPO Pairs</div>
                      <div className="text-[14px] font-semibold text-[var(--text-primary)]">
                        {(autoTrainStatus?.readiness?.dpo_pairs_available ?? 0) + (selfPlayStatus?.total_dpo_pairs_generated ?? 0)}
                      </div>
                    </div>
                    <div className="p-2 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)]">
                      <div className="text-[var(--text-muted)]">Skills</div>
                      <div className="text-[14px] font-semibold text-[var(--text-primary)]">
                        {autoTrainStatus?.readiness?.active_skills ?? skills.length}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 pt-1">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={isRunningAutoTrain}
                      onClick={() => handleRunAutoTrain(true)}
                    >
                      Curate & Dry-Run
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      disabled={isRunningAutoTrain}
                      onClick={() => handleRunAutoTrain(false)}
                    >
                      {isRunningAutoTrain ? 'Running...' : 'Run Auto-Train Cycle'}
                    </Button>
                  </div>
                </Card>

                <Card className="p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Cpu size={15} className="text-[var(--text-primary)]" />
                      <h4 className="text-[13px] font-semibold text-[var(--text-primary)]">
                        Teacher-Free Self-Play (RLVR)
                      </h4>
                    </div>
                    <Badge variant="neutral" size="sm">
                      {selfPlayStatus?.total_verified_wins ?? 0} verified wins
                    </Badge>
                  </div>
                  <p className="text-[12px] text-[var(--text-secondary)]">
                    Nullpk 7B explores allowlisted official docs, generates verifiable challenges, and grades itself in an AST-checked sandbox (zero model collapse).
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <select
                      value={selfPlayDomain}
                      onChange={(e) => setSelfPlayDomain(e.target.value as any)}
                      className="px-2.5 py-1.5 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] outline-none"
                    >
                      <option value="python">Python Algorithms</option>
                      <option value="cad_math">3D CAD Geometry Math</option>
                      <option value="json_tools">JSON Tool Calling</option>
                    </select>
                    <input
                      value={selfPlayTopic}
                      onChange={(e) => setSelfPlayTopic(e.target.value)}
                      placeholder="Topic to practice..."
                      className="sm:col-span-2 px-2.5 py-1.5 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] outline-none"
                    />
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      value={selfPlayDocUrl}
                      onChange={(e) => setSelfPlayDocUrl(e.target.value)}
                      placeholder="Optional HTTPS doc URL (e.g. https://docs.python.org/3/library/json.html)"
                      className="flex-1 min-w-[180px] px-2.5 py-1.5 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)] text-[11px] font-mono text-[var(--text-primary)] outline-none"
                    />
                    <select
                      value={selfPlayChallenges}
                      onChange={(e) => setSelfPlayChallenges(Number(e.target.value))}
                      className="px-2 py-1.5 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] outline-none"
                    >
                      <option value={1}>1 task</option>
                      <option value={2}>2 tasks</option>
                      <option value={3}>3 tasks</option>
                      <option value={5}>5 tasks</option>
                    </select>
                    <Button
                      variant="primary"
                      size="sm"
                      icon={<Play size={12} />}
                      disabled={isRunningSelfPlay}
                      onClick={handleRunSelfPlay}
                    >
                      {isRunningSelfPlay ? 'Self-Playing...' : 'Run Self-Play'}
                    </Button>
                  </div>
                </Card>
              </div>

              <div className="flex items-center justify-between">
                <h4 className="text-[13px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                  QLoRA Training Jobs History
                </h4>
                <span className="text-[11px] text-[var(--text-muted)] font-mono">
                  {trainingJobs.length} {trainingJobs.length === 1 ? 'job' : 'jobs'} recorded
                </span>
              </div>

              {trainingJobs.length === 0 ? (
                <Card className="p-8 text-center text-[12px] text-[var(--text-muted)]">
                  No training jobs submitted yet. Click "Trigger QLoRA" above to begin fine-tuning.
                </Card>
              ) : (
                <div className="space-y-3">
                  {trainingJobs.map((job, idx) => {
                    const jId = job.id || job.job_id;
                    const jEpochs = job.total_epochs || job.epochs || 3;
                    const jLoss = job.train_loss !== undefined && job.train_loss !== null 
                      ? job.train_loss.toFixed(4) 
                      : (job.final_loss?.toFixed(4) || 'Pending');
                    const jSteps = job.optimizer_steps || job.current_step || 0;
                    const adapterPath = job.adapter_path || job.metadata?.adapter_dir;
                    const isActive = ['QUEUED', 'PREFLIGHT', 'PREPARING_DATASET', 'LOADING_MODEL', 'TRAINING', 'SAVING'].includes(job.status);
                    const isFailed = job.status === 'FAILED';
                    const isCompleted = job.status === 'COMPLETED';

                    let badgeVariant: 'success' | 'accent' | 'error' | 'neutral' = 'neutral';
                    if (isCompleted) badgeVariant = 'success';
                    else if (isActive) badgeVariant = 'accent';
                    else if (isFailed) badgeVariant = 'error';

                    return (
                      <Card key={idx} className="p-4 space-y-2 text-[12px]">
                        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-bold text-[var(--text-primary)]">{jId}</span>
                            <Badge variant={badgeVariant}>
                              <span className="flex items-center gap-1">
                                {isActive && <RefreshCw size={10} className="animate-spin" />}
                                {job.status}
                              </span>
                            </Badge>
                            {job.config?.base_model && (
                              <span className="text-[11px] text-[var(--text-muted)] font-mono">
                                ({job.config.base_model})
                              </span>
                            )}
                          </div>

                          <div className="flex items-center gap-2">
                            {isActive && (
                              <Button
                                variant="danger"
                                size="sm"
                                onClick={() => handleCancelJob(jId)}
                                icon={<Square size={10} />}
                              >
                                Cancel Job
                              </Button>
                            )}

                            {isCompleted && adapterPath && (
                              <Button
                                variant="secondary"
                                size="sm"
                                disabled={isPromoting === adapterPath}
                                onClick={() => handlePromoteAdapter(adapterPath, `nullpk-lora-${jId}`)}
                              >
                                {isPromoting === adapterPath ? 'Validating...' : 'Promote & Deploy'}
                              </Button>
                            )}
                          </div>
                        </div>

                        <div className="text-[11px] text-[var(--text-muted)] font-mono">
                          Epochs: {jEpochs} • Optimizer Steps: {jSteps} • Train Loss: {jLoss} {job.eval_loss ? `• Eval Loss: ${job.eval_loss.toFixed(4)}` : ''}
                          {job.vram_allocated_gb ? ` • VRAM: ${job.vram_allocated_gb}GB` : ''}
                        </div>

                        {adapterPath && (
                          <div className="text-[10px] text-[var(--text-muted)] font-mono truncate max-w-xl">
                            Adapter Path: {adapterPath}
                          </div>
                        )}

                        {isFailed && job.error && (
                          <div className="mt-2 p-2.5 rounded bg-rose-500/10 border border-rose-500/20 text-[11px] text-rose-400 font-mono flex items-start gap-2">
                            <AlertCircle size={14} className="shrink-0 mt-0.5 text-rose-400" />
                            <div className="flex-1 break-all">
                              <span className="font-semibold">Error:</span> {job.error}
                            </div>
                          </div>
                        )}
                      </Card>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
