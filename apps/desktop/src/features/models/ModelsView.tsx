import React, { useState, useEffect } from 'react';
import { 
  Layers, 
  Cpu, 
  Cloud, 
  CheckCircle2, 
  DownloadCloud, 
  Play, 
  Square, 
  RefreshCw, 
  Search, 
  ShieldCheck,
  HardDrive
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { api } from '../../services/api';

interface ModelItem {
  id: string;
  name: string;
  provider: 'nullpk' | 'ollama' | 'openai' | 'claude' | 'gemini' | 'artbloom' | 'opencode';
  type: 'local' | 'cloud';
  size?: string;
  ramRequired?: string;
  isLoaded: boolean;
  isDefault: boolean;
  description: string;
}

export function ModelsView({
  activeModel,
  onSelectActiveModel
}: {
  activeModel: string;
  onSelectActiveModel: (model: string) => void;
}) {
  const [filterType, setFilterType] = useState<'all' | 'local' | 'cloud'>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [loadingModel, setLoadingModel] = useState<string | null>(null);
  const [hardware, setHardware] = useState<any>(null);
  const [activeDeployment, setActiveDeployment] = useState<any | null>(null);

  useEffect(() => {
    api.getSystemHardware().then((hw) => {
      if (hw) setHardware(hw);
    }).catch(() => {});

    api.getForgeStats().then((st) => {
      if (st?.active_deployment) {
        setActiveDeployment(st.active_deployment);
      }
    }).catch(() => {});
  }, []);

  const defaultModels: ModelItem[] = [
    {
      id: 'nullpk-7b.gguf',
      name: 'Nullpk 7B (Qwen 2.5 Coder 7B Abliterated — 0-Refusal)',
      provider: 'nullpk',
      type: 'local',
      size: '4.36 GB',
      ramRequired: '6.0 GB VRAM',
      isLoaded: true,
      isDefault: true,
      description: 'High-intelligence standalone local 7B Abliterated LLM (Qwen 2.5 Coder 7B Instruct Abliterated Q4_K_M) with zero refusal vectors, running 100% on RTX 4060 GPU.'
    },
    {
      id: 'nullpk-3b.gguf',
      name: 'Nullpk 3B (Abliterated 0-Refusal)',
      provider: 'nullpk',
      type: 'local',
      size: '1.93 GB',
      ramRequired: '3.0 GB RAM',
      isLoaded: false,
      isDefault: false,
      description: 'Embedded standalone local LLM (Qwen 2.5 3B Abliterated) in Syntha with zero refusal vectors.'
    },
    {
      id: 'nullpk-1.5b.gguf',
      name: 'Nullpk 1.5B (Lightweight 0-Refusal)',
      provider: 'nullpk',
      type: 'local',
      size: '986 MB',
      ramRequired: '2.5 GB RAM',
      isLoaded: false,
      isDefault: false,
      description: 'Compact standalone local LLM via embedded llama.cpp with zero refusal vectors.'
    },
    {
      id: 'nullpk-coder:latest',
      name: 'Nullpk Coder (Ollama Bridge)',
      provider: 'ollama',
      type: 'local',
      size: '4.7 GB',
      ramRequired: '6.0 GB RAM',
      isLoaded: false,
      isDefault: false,
      description: 'High-parameter code execution engine via local Ollama instance.'
    },
    {
      id: 'gpt-4o',
      name: 'OpenAI GPT-4o',
      provider: 'openai',
      type: 'cloud',
      size: 'Cloud Hosted',
      ramRequired: '0 GB Local',
      isLoaded: false,
      isDefault: false,
      description: 'Multimodal foundation model for high-complexity planning.'
    },
    {
      id: 'claude-3-5-sonnet-20241022',
      name: 'Claude 3.5 Sonnet',
      provider: 'claude',
      type: 'cloud',
      size: 'Cloud Hosted',
      ramRequired: '0 GB Local',
      isLoaded: false,
      isDefault: false,
      description: 'Default teacher model for trajectory distillation and dataset curation.'
    },
    {
      id: 'gemini-4-hydrogen',
      name: 'Gemini 4 Hydrogen',
      provider: 'gemini',
      type: 'cloud',
      size: 'Cloud Hosted',
      ramRequired: '0 GB Local',
      isLoaded: true,
      isDefault: false,
      description: 'Efficient cutting-edge Gemini 4 model for fast coding, agentic workflows, and multimodal work.'
    },
    {
      id: 'gemini-4-neon',
      name: 'Gemini 4 Neon',
      provider: 'gemini',
      type: 'cloud',
      size: 'Cloud Hosted',
      ramRequired: '0 GB Local',
      isLoaded: false,
      isDefault: false,
      description: 'Frontier-level intelligence with fast end-to-end completion across complex engineering and analytical workflows.'
    },
    {
      id: 'gemini-4-carbon',
      name: 'Gemini 4 Carbon',
      provider: 'gemini',
      type: 'cloud',
      size: 'Cloud Hosted',
      ramRequired: '0 GB Local',
      isLoaded: false,
      isDefault: false,
      description: 'Most intelligent frontier Gemini model for sustained long-horizon agentic tasks and teacher distillation.'
    },
    {
      id: 'gemini-3.8-flash',
      name: 'Gemini 3.8 Flash',
      provider: 'gemini',
      type: 'cloud',
      size: 'Cloud Hosted',
      ramRequired: '0 GB Local',
      isLoaded: false,
      isDefault: false,
      description: 'Most intelligent Flash model engineered for autonomous agents and fast software workflows.'
    },
    {
      id: 'gemini-3.5-flash-lite',
      name: 'Gemini 3.5 Flash Lite',
      provider: 'gemini',
      type: 'cloud',
      size: 'Cloud Hosted',
      ramRequired: '0 GB Local',
      isLoaded: false,
      isDefault: false,
      description: 'Fastest, most cost-effective Flash Lite model for high-throughput execution.'
    },
    {
      id: 'qwen2.5-coder:latest',
      name: 'Qwen 2.5 Coder (via Ollama / OpenCode Engine)',
      provider: 'ollama',
      type: 'local',
      size: '4.7 GB',
      ramRequired: '6.0 GB RAM',
      isLoaded: false,
      isDefault: false,
      description: 'Native code LLM paired with OpenCode and Syntha autonomous coding execution engines.'
    }
  ];

  const filtered = defaultModels.filter((m) => {
    if (filterType !== 'all' && m.type !== filterType) return false;
    if (searchQuery && !m.name.toLowerCase().includes(searchQuery.toLowerCase()) && !m.provider.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top Header */}
      <div className="h-auto min-h-12 py-2 px-3 sm:px-6 border-b border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2 bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-2 sm:gap-3">
          <h2 className="nexus-h2 text-[14px] sm:text-[15px]">Model Registry</h2>
          <Badge variant="neutral" size="sm">
            {defaultModels.length} Models Registered
          </Badge>
        </div>

        <div className="flex items-center gap-2">
          {/* Type Filter */}
          <div className="flex items-center gap-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-0.5 text-[11px]">
            {(['all', 'local', 'cloud'] as const).map((type) => (
              <button
                key={type}
                onClick={() => setFilterType(type)}
                className={`px-2.5 py-0.5 rounded-[var(--radius-xs)] font-medium capitalize transition-colors cursor-pointer ${
                  filterType === type
                    ? 'bg-[var(--accent-primary)] text-[var(--text-inverse)]'
                    : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                }`}
              >
                {type}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6">
        <div className="max-w-5xl mx-auto space-y-4 sm:space-y-6">
          {/* Active Model Callout */}
          <Card className="p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 sm:gap-0 bg-[var(--bg-surface-elevated)] border-[var(--accent-border)]">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-[var(--radius-sm)] bg-[var(--accent-subtle)] flex items-center justify-center text-[var(--accent-primary)] shrink-0">
                <Cpu size={18} />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] font-semibold text-[var(--accent-primary)] uppercase tracking-wider">
                    Currently Active Model
                  </span>
                  <Badge variant={activeDeployment?.load_status === 'ACTIVE' ? 'accent' : 'success'} size="sm">
                    {activeDeployment?.load_status === 'ACTIVE' ? 'Fine-Tuned Offloaded' : 'Loaded In-Process'}
                  </Badge>
                </div>
                <h3 className="nexus-h2 text-[15px] font-mono mt-0.5">
                  {activeDeployment?.adapter_id ? `${activeModel} + Adapter: ${activeDeployment.adapter_id}` : activeModel}
                </h3>
              </div>
            </div>
            <div className="sm:text-right text-[12px] text-[var(--text-muted)]">
              <div className="text-[var(--status-success)] font-medium flex items-center sm:justify-end gap-1.5">
                <span className={`w-2 h-2 rounded-full ${hardware?.gpu_available !== false ? 'bg-[var(--status-success)] animate-pulse' : 'bg-[var(--text-muted)]'}`} />
                {hardware?.gpu_name || 'Detecting GPU Hardware...'}
              </div>
              <div className="font-mono text-[11px]">
                {hardware?.vram_mb ? `${hardware.vram_mb.toLocaleString()} MiB VRAM (${hardware.offload_layers || 'All'} Layers Offloaded)` : 'Execution Mode: Dynamic Hardware'}
              </div>
            </div>
          </Card>

          {/* Search bar */}
          <div className="relative">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search registered models by name or provider..."
              className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] py-2 px-3 pl-9 outline-none focus:border-[var(--accent-primary)]"
            />
            <Search size={14} className="absolute left-3 top-3 text-[var(--text-muted)]" />
          </div>

          {/* Table Rows */}
          <div className="border border-[var(--border-subtle)] rounded-[var(--radius-md)] overflow-x-auto bg-[var(--bg-surface)]">
            <div className="min-w-[620px]">
              <div className="grid grid-cols-12 px-4 py-2.5 bg-[var(--bg-surface-elevated)] border-b border-[var(--border-subtle)] text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
                <div className="col-span-5">Model Name & Details</div>
                <div className="col-span-2">Provider</div>
                <div className="col-span-2">Footprint</div>
                <div className="col-span-3 text-right">Status & Action</div>
              </div>

              <div className="divide-y divide-[var(--border-subtle)]">
              {filtered.map((model) => {
                const isActive = activeModel === model.id;
                return (
                  <div key={model.id} className="grid grid-cols-12 px-4 py-3 items-center text-[13px] hover:bg-[var(--bg-hover)] transition-colors">
                    <div className="col-span-5">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-[var(--text-primary)]">{model.name}</span>
                        {model.type === 'local' ? (
                          <Badge variant="accent" size="sm">Local</Badge>
                        ) : (
                          <Badge variant="neutral" size="sm">Cloud</Badge>
                        )}
                      </div>
                      <p className="text-[11px] text-[var(--text-secondary)] mt-0.5 line-clamp-1">
                        {model.description}
                      </p>
                    </div>

                    <div className="col-span-2 font-mono text-[12px] text-[var(--text-secondary)] uppercase">
                      {model.provider}
                    </div>

                    <div className="col-span-2 text-[12px] font-mono text-[var(--text-muted)]">
                      <div>{model.size}</div>
                      <div className="text-[10px]">{model.ramRequired}</div>
                    </div>

                    <div className="col-span-3 flex items-center justify-end gap-2">
                      {isActive ? (
                        <Badge variant="success" size="md">
                          <CheckCircle2 size={11} /> Active
                        </Badge>
                      ) : (
                        <Button
                          variant="secondary"
                          size="xs"
                          onClick={() => onSelectActiveModel(model.id)}
                        >
                          Select Model
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
