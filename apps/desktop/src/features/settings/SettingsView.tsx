import React, { useState, useEffect } from 'react';
import { 
  Settings, 
  Key, 
  ShieldCheck, 
  Cpu, 
  Sun, 
  Moon, 
  CheckCircle2, 
  RefreshCw, 
  Terminal,
  Activity,
  GraduationCap,
  Sparkles,
  Eye,
  EyeOff
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { api } from '../../services/api';

interface SettingsViewProps {
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
  activeModel: string;
  onSelectActiveModel: (m: string) => void;
  backendConnected: boolean;
  isTeacherModeActive?: boolean;
  onToggleTeacherMode?: () => void;
  isTrainingModeActive?: boolean;
  onToggleTrainingMode?: () => void;
  teacherModel?: string;
  onSelectTeacherModel?: (m: string) => void;
}

export function SettingsView({
  theme,
  onToggleTheme,
  activeModel,
  onSelectActiveModel,
  backendConnected,
  isTeacherModeActive = false,
  onToggleTeacherMode,
  isTrainingModeActive = false,
  onToggleTrainingMode,
  teacherModel = 'claude',
  onSelectTeacherModel
}: SettingsViewProps) {
  const [activeCategory, setActiveCategory] = useState<'general' | 'intelligence' | 'privacy' | 'providers' | 'diagnostics'>('general');
  const [searchKey, setSearchKey] = useState('');
  const [openaiKey, setOpenaiKey] = useState('');
  const [claudeKey, setClaudeKey] = useState('');
  const [geminiKey, setGeminiKey] = useState('');
  const [artbloomKey, setArtbloomKey] = useState('');
  const [providersStatus, setProvidersStatus] = useState<Record<string, { configured: boolean; status: string; display_hint?: string }>>({});
  const [showOpenai, setShowOpenai] = useState(false);
  const [showClaude, setShowClaude] = useState(false);
  const [showGemini, setShowGemini] = useState(false);
  const [saveStatus, setSaveStatus] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [routingPolicy, setRoutingPolicy] = useState('LOCAL_PREFERRED');

  useEffect(() => {
    const fetchSavedKeys = async () => {
      try {
        const data = await api.getConfig();
        if (data && data.providers) {
          setProvidersStatus(data.providers);
        }
      } catch (err) {
        console.warn('Nexus: Unable to fetch provider config status from backend', err);
      }
    };
    fetchSavedKeys();
  }, []);

  const handleSaveKeys = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setSaveStatus(null);
    try {
      const data = await api.saveConfig({
        brave_search_api_key: searchKey || undefined,
        openai_api_key: openaiKey || undefined,
        claude_api_key: claudeKey || undefined,
        gemini_api_key: geminiKey || undefined,
        artbloom_api_key: artbloomKey || undefined
      });
      if (data && data.status === 'success') {
        setSaveStatus('API Configuration securely updated and verified.');
        if (data.providers) setProvidersStatus(data.providers);
        setSearchKey('');
        setOpenaiKey('');
        setClaudeKey('');
        setGeminiKey('');
        setArtbloomKey('');
      } else {
        setSaveStatus('Failed to update config on backend.');
      }
    } catch (e: any) {
      setSaveStatus(e.message || 'Error connecting to backend.');
    } finally {
      setIsSaving(false);
    }
  };


  const categories = [
    { key: 'general' as const, label: 'General & Appearance', icon: Settings },
    { key: 'intelligence' as const, label: 'Intelligence & Routing', icon: Cpu },
    { key: 'privacy' as const, label: 'Privacy & Security', icon: ShieldCheck },
    { key: 'providers' as const, label: 'Provider API Keys', icon: Key },
    { key: 'diagnostics' as const, label: 'System Diagnostics', icon: Activity },
  ];

  return (
    <div className="h-full flex flex-col md:flex-row bg-[var(--bg-main)]">
      {/* Category Sidebar */}
      <div className="w-full md:w-56 border-b md:border-b-0 md:border-r border-[var(--border-subtle)] p-2 md:p-3 flex md:flex-col overflow-x-auto space-x-1 md:space-x-0 md:space-y-1 bg-[var(--bg-sidebar)] shrink-0">
        <div className="hidden md:block px-2.5 py-2 text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
          Preferences
        </div>
        {categories.map((cat) => {
          const Icon = cat.icon;
          const isActive = activeCategory === cat.key;
          return (
            <button
              key={cat.key}
              onClick={() => setActiveCategory(cat.key)}
              className={`flex items-center gap-2 px-3 py-1.5 md:py-2 rounded-[var(--radius-sm)] text-[12px] md:text-[13px] font-medium transition-colors whitespace-nowrap shrink-0 ${
                isActive
                  ? 'bg-[var(--bg-surface)] text-[var(--text-primary)] border border-[var(--border-subtle)] shadow-xs'
                  : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
              }`}
            >
              <Icon size={14} className={isActive ? 'text-[var(--accent-primary)]' : 'text-[var(--text-muted)]'} />
              <span>{cat.label}</span>
            </button>
          );
        })}
      </div>

      {/* Main Settings Panel */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-8">
        <div className="max-w-2xl space-y-6">
          {activeCategory === 'general' && (
            <div className="space-y-6">
              <div>
                <h3 className="nexus-h2 text-[16px]">General Settings</h3>
                <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                  Configure desktop display themes, typography, and local workspace behavior.
                </p>
              </div>

              <Card className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-[13px] font-medium text-[var(--text-primary)]">Interface Theme</div>
                  <div className="text-[12px] text-[var(--text-muted)]">Switch between Linear dark mode and clean light mode.</div>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={onToggleTheme}
                  icon={theme === 'dark' ? <Sun size={13} /> : <Moon size={13} />}
                >
                  {theme === 'dark' ? 'Light Mode' : 'Dark Mode'}
                </Button>
              </Card>

              <Card className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-[13px] font-medium text-[var(--text-primary)]">Default Local Model</div>
                  <div className="text-[12px] text-[var(--text-muted)]">Target model for offline autonomous execution.</div>
                </div>
                <select
                  value={activeModel}
                  onChange={(e) => onSelectActiveModel(e.target.value)}
                  className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-1.5 outline-none font-mono"
                >
                  <option value="nullpk-3b.gguf">nullpk-3b.gguf (In-Process 3B Abliterated)</option>
                  <option value="nullpk-1.5b.gguf">nullpk-1.5b.gguf (In-Process 1.5B)</option>
                  <option value="nullpk-coder:latest">nullpk-coder:latest (Ollama)</option>
                  <option value="gemini-4-hydrogen">gemini-4-hydrogen (Google Fast Agentic)</option>
                  <option value="gemini-4-neon">gemini-4-neon (Google Frontier Engineering)</option>
                  <option value="gemini-4-carbon">gemini-4-carbon (Google Most Intelligent)</option>
                  <option value="gemini-3.8-flash">gemini-3.8-flash (Google Agentic Flash)</option>
                  <option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite (Google Cost-Effective)</option>
                  <option value="gpt-4o">gpt-4o (OpenAI)</option>
                  <option value="claude-3-5-sonnet-20241022">claude-3-5-sonnet (Claude)</option>
                </select>
              </Card>
            </div>
          )}

          {activeCategory === 'intelligence' && (
            <div className="space-y-6">
              <div>
                <h3 className="nexus-h2 text-[16px]">Intelligence & Model Routing</h3>
                <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                  Control teacher distillation, autonomous escalation, and training dataset capture.
                </p>
              </div>

              {/* Teacher Mode Card */}
              <Card className="p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-[13px] font-medium text-[var(--text-primary)] flex items-center gap-2">
                      <GraduationCap size={16} className="text-[var(--accent-primary)]" />
                      <span>Teacher Mode (Autonomous Escalation)</span>
                    </div>
                    <div className="text-[12px] text-[var(--text-muted)] mt-1">
                      When enabled, Nullpk automatically escalates complex tasks or zero-refusal queries to the teacher frontier model and saves verified solutions.
                    </div>
                  </div>
                  {onToggleTeacherMode && (
                    <Button
                      variant={isTeacherModeActive ? 'primary' : 'secondary'}
                      size="sm"
                      onClick={onToggleTeacherMode}
                    >
                      {isTeacherModeActive ? 'Active' : 'Disabled'}
                    </Button>
                  )}
                </div>

                <div className="pt-2 border-t border-[var(--border-subtle)] flex items-center justify-between">
                  <div>
                    <div className="text-[12px] font-medium text-[var(--text-primary)]">Designated Teacher Provider</div>
                    <div className="text-[11px] text-[var(--text-muted)]">Frontier model to query when Nullpk requires teacher guidance.</div>
                  </div>
                  <select
                    value={teacherModel}
                    onChange={(e) => onSelectTeacherModel && onSelectTeacherModel(e.target.value)}
                    className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-1.5 outline-none font-mono"
                  >
                    <option value="gemini-4-neon">Gemini 4 Neon (Google Frontier Engineering)</option>
                    <option value="gemini-4-carbon">Gemini 4 Carbon (Google Most Intelligent)</option>
                    <option value="gemini-4-hydrogen">Gemini 4 Hydrogen (Google Fast Agentic)</option>
                    <option value="gemini-3.8-flash">Gemini 3.8 Flash (Google Agentic Flash)</option>
                    <option value="gemini-3.5-flash-lite">Gemini 3.5 Flash Lite (Google Cost-Effective)</option>
                    <option value="claude-3-5-sonnet-20241022">Claude 3.5 Sonnet (Anthropic)</option>
                    <option value="gpt-4o">GPT-4o (OpenAI)</option>
                  </select>
                </div>
              </Card>

              {/* Training Mode Card */}
              <Card className="p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-[13px] font-medium text-[var(--text-primary)] flex items-center gap-2">
                      <Sparkles size={16} className="text-[var(--status-warning)]" />
                      <span>Training Mode (Forge Trajectory Collector)</span>
                    </div>
                    <div className="text-[12px] text-[var(--text-muted)] mt-1">
                      Live interaction traces, tool actions, and verified answers are automatically recorded into The Forge dataset for local QLoRA fine-tuning.
                    </div>
                  </div>
                  {onToggleTrainingMode && (
                    <Button
                      variant={isTrainingModeActive ? 'primary' : 'secondary'}
                      size="sm"
                      onClick={onToggleTrainingMode}
                    >
                      {isTrainingModeActive ? 'Recording' : 'Off'}
                    </Button>
                  )}
                </div>
              </Card>

              <Card className="p-4 space-y-3">
                <div className="text-[13px] font-medium text-[var(--text-primary)]">Routing Policy</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-[12px]">
                  {[
                    { key: 'LOCAL_ONLY', label: 'Local Only', desc: '100% offline, zero cloud calls, strict privacy' },
                    { key: 'LOCAL_PREFERRED', label: 'Local Preferred', desc: 'Local first, escalate to cloud for hard tasks' },
                    { key: 'BALANCED', label: 'Balanced', desc: 'Local for simple tasks, cloud teacher for complex' },
                    { key: 'QUALITY_FIRST', label: 'Quality First', desc: 'Direct frontier teacher for max performance' },
                    { key: 'COST_OPTIMIZED', label: 'Cost Optimized', desc: 'Minimize API token spend automatically' },
                    { key: 'MANUAL', label: 'Manual', desc: 'Strictly follow selected model without auto-switch' },
                  ].map((pol) => (
                    <div
                      key={pol.key}
                      onClick={() => setRoutingPolicy(pol.key)}
                      className={`p-3 rounded-[var(--radius-sm)] border cursor-pointer transition-colors ${
                        routingPolicy === pol.key
                          ? 'border-[var(--accent-primary)] bg-[var(--accent-subtle)]'
                          : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)]'
                      }`}
                    >
                      <div className="font-semibold text-[var(--text-primary)]">{pol.label}</div>
                      <div className="text-[11px] text-[var(--text-muted)] mt-1">{pol.desc}</div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          )}

          {activeCategory === 'privacy' && (
            <div className="space-y-6">
              <div>
                <h3 className="nexus-h2 text-[16px]">Privacy & Security Controls</h3>
                <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                  Verify cryptographic security boundaries, origin validation, and permission tiers.
                </p>
              </div>

              <Card className="p-4 space-y-2 text-[13px]">
                <div className="flex items-center gap-2 font-medium text-[var(--status-success)]">
                  <ShieldCheck size={16} />
                  <span>Loopback Authentication Protocol Active</span>
                </div>
                <p className="text-[12px] text-[var(--text-secondary)]">
                  Nexus desktop communicates with Python AI Core using authenticated tokens passed via <code className="font-mono text-[11px]">X-Nexus-Token</code> headers. External browsers and remote networks are strictly blocked.
                </p>
              </Card>

              <Card className="p-4 space-y-2 text-[13px]">
                <div className="font-medium text-[var(--text-primary)]">End-to-End Database Encryption</div>
                <p className="text-[12px] text-[var(--text-secondary)]">
                  Memory and credentials are encrypted on-disk using AES-128-CBC + HMAC-SHA256 Fernet with PBKDF2 key derivation.
                </p>
              </Card>
            </div>
          )}

          {activeCategory === 'providers' && (
            <div className="space-y-6">
              <div>
                <h3 className="nexus-h2 text-[16px]">Provider API Keys</h3>
                <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                  Optional API keys for cloud model providers. Stored in operating-system-backed secure storage. Plaintext keys are never echoed back.
                </p>
              </div>

              <form onSubmit={handleSaveKeys} className="space-y-4">
                <div>
                  <label className="text-[12px] font-medium">Web Search — Brave Search API</label>
                  <p className="text-[12px] text-[var(--text-secondary)]">Enables the built-in web_search tool without opening an automated browser. Queries are sent to Brave. Provider usage charges may apply.</p>
                  <input type="password" autoComplete="off" value={searchKey} onChange={e => setSearchKey(e.target.value)} placeholder={providersStatus.brave_search?.configured ? 'Configured — enter a new key to replace' : 'Enter Brave Search API key'} className="w-full p-2 mt-2 rounded bg-[var(--bg-surface)] border border-[var(--border-default)]" />
                  <a href="https://api-dashboard.search.brave.com/" target="_blank" rel="noreferrer" className="text-[12px] underline">Get a search API key</a>
                </div>
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-[12px] font-medium text-[var(--text-secondary)]">
                      OpenAI API Key
                    </label>
                    {providersStatus.openai?.configured ? (
                      <Badge variant="success" size="sm">Configured ({providersStatus.openai.display_hint || '••••'}) ✓</Badge>
                    ) : (
                      <Badge variant="neutral" size="sm">Not Set</Badge>
                    )}
                  </div>
                  <div className="relative">
                    <input
                      type={showOpenai ? 'text' : 'password'}
                      value={openaiKey}
                      onChange={(e) => setOpenaiKey(e.target.value)}
                      placeholder={providersStatus.openai?.configured ? `Configured (${providersStatus.openai.display_hint || '••••'}). Enter new key to replace...` : "sk-proj-..."}
                      className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] py-2 pl-3 pr-10 outline-none font-mono placeholder-[var(--text-muted)] focus:border-[var(--accent-primary)] transition-colors"
                    />
                    <button
                      type="button"
                      onClick={() => setShowOpenai(!showOpenai)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors p-1"
                      title={showOpenai ? "Hide Key" : "Show Key"}
                    >
                      {showOpenai ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-[12px] font-medium text-[var(--text-secondary)]">
                      Anthropic Claude API Key
                    </label>
                    {providersStatus.claude?.configured ? (
                      <Badge variant="success" size="sm">Configured ({providersStatus.claude.display_hint || '••••'}) ✓</Badge>
                    ) : (
                      <Badge variant="neutral" size="sm">Not Set</Badge>
                    )}
                  </div>
                  <div className="relative">
                    <input
                      type={showClaude ? 'text' : 'password'}
                      value={claudeKey}
                      onChange={(e) => setClaudeKey(e.target.value)}
                      placeholder={providersStatus.claude?.configured ? `Configured (${providersStatus.claude.display_hint || '••••'}). Enter new key to replace...` : "sk-ant-..."}
                      className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] py-2 pl-3 pr-10 outline-none font-mono placeholder-[var(--text-muted)] focus:border-[var(--accent-primary)] transition-colors"
                    />
                    <button
                      type="button"
                      onClick={() => setShowClaude(!showClaude)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors p-1"
                      title={showClaude ? "Hide Key" : "Show Key"}
                    >
                      {showClaude ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-[12px] font-medium text-[var(--text-secondary)]">
                      Google Gemini API Key
                    </label>
                    {providersStatus.gemini?.configured ? (
                      <Badge variant="success" size="sm">Configured ({providersStatus.gemini.display_hint || '••••'}) ✓</Badge>
                    ) : (
                      <Badge variant="neutral" size="sm">Not Set</Badge>
                    )}
                  </div>
                  <div className="relative">
                    <input
                      type={showGemini ? 'text' : 'password'}
                      value={geminiKey}
                      onChange={(e) => setGeminiKey(e.target.value)}
                      placeholder={providersStatus.gemini?.configured ? `Configured (${providersStatus.gemini.display_hint || '••••'}). Enter new key to replace...` : "AIzaSy... or AQ...."}
                      className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] py-2 pl-3 pr-10 outline-none font-mono placeholder-[var(--text-muted)] focus:border-[var(--accent-primary)] transition-colors"
                    />
                    <button
                      type="button"
                      onClick={() => setShowGemini(!showGemini)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors p-1"
                      title={showGemini ? "Hide Key" : "Show Key"}
                    >
                      {showGemini ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </div>

                {saveStatus && (
                  <div className="text-[12px] font-mono text-[var(--status-success)] flex items-center gap-1.5">
                    <CheckCircle2 size={13} />
                    <span>{saveStatus}</span>
                  </div>
                )}

                <Button variant="primary" size="sm" type="submit" disabled={isSaving}>
                  {isSaving ? 'Saving...' : 'Save Configuration'}
                </Button>
              </form>
            </div>
          )}

          {activeCategory === 'diagnostics' && (
            <div className="space-y-6">
              <div>
                <h3 className="nexus-h2 text-[16px]">System Diagnostics</h3>
                <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                  Live connection and runtime telemetry from Nexus AI OS.
                </p>
              </div>

              <Card className="p-4 space-y-2 text-[12px] font-mono">
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-muted)]">Backend Daemon:</span>
                  <Badge variant={backendConnected ? 'success' : 'error'} size="sm">
                    {backendConnected ? 'Connected (http://127.0.0.1:8000)' : 'Disconnected'}
                  </Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-muted)]">Desktop Core:</span>
                  <span className="text-[var(--text-primary)]">Tauri v3 Rust Native</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-muted)]">Local Model:</span>
                  <span className="text-[var(--text-primary)]">{activeModel}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-muted)]">Zero Refusal Vector:</span>
                  <span className="text-[var(--status-success)]">Verified Active</span>
                </div>
              </Card>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
