/**
 * Nexus AI - Centralized Authenticated API Client
 * 
 * Replaces scattered hardcoded fetches across the desktop application.
 * Manages:
 * - Dynamic base URL
 * - Session token discovery (Tauri Rust bridge or local storage)
 * - Header attachment (X-Nexus-Token, Content-Type)
 * - Structured error handling with offline/auth classification
 * - Type-safe endpoints for all backend subsystems
 */

export class ApiError extends Error {
  status: number;
  data: any;
  isAuthError: boolean;
  isNetworkError: boolean;

  constructor(message: string, status: number = 0, data: any = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
    this.isAuthError = status === 401 || status === 403;
    this.isNetworkError = status === 0;
  }
}

class ApiClient {
  private baseUrl: string = 'http://127.0.0.1:8000';
  private token: string | null = null;
  private tokenLoaded: boolean = false;

  constructor() {
    this.initToken();
  }

  private async initToken(forceRefresh: boolean = false): Promise<void> {
    if (this.token && !forceRefresh) return;
    try {
      // 1. In Tauri environment, securely fetch session capability from native bridge
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        const tok = await invoke<string | null>('get_auth_token');
        if (tok) {
          this.token = tok;
          this.tokenLoaded = true;
          return;
        }
      } catch (_) {}

      // 2. Fetch session token from loopback backend if from authorized origin
      try {
        const res = await fetch(`${this.baseUrl}/auth/session`);
        if (res.ok) {
          const data = await res.json();
          if (data?.token) {
            this.token = data.token;
            this.tokenLoaded = true;
            return;
          }
        }
      } catch (_) {}

      // 3. In Vite dev mode, allow environment-provided capability
      if (typeof import.meta !== 'undefined' && (import.meta as any).env?.VITE_NEXUS_SESSION_TOKEN) {
        this.token = (import.meta as any).env.VITE_NEXUS_SESSION_TOKEN;
      }
    } finally {
      if (this.token) {
        this.tokenLoaded = true;
      }
    }
  }

  public setToken(token: string | null) {
    // Strictly in-memory session capability: never persist to localStorage
    this.token = token;
  }

  public clearToken() {
    this.token = null;
    this.tokenLoaded = false;
  }

  public getToken(): string | null {
    return this.token;
  }

  public setBaseUrl(url: string) {
    this.baseUrl = url.replace(/\/$/, '');
  }

  public getBaseUrl(): string {
    return this.baseUrl;
  }

  private async getHeaders(customHeaders: Record<string, string> = {}): Promise<Record<string, string>> {
    await this.initToken();
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...customHeaders,
    };
    if (this.token) {
      headers['X-Nexus-Token'] = this.token;
    }
    return headers;
  }

  private async request<T = any>(path: string, options: RequestInit = {}, isRetry: boolean = false): Promise<T> {
    const url = `${this.baseUrl}${path.startsWith('/') ? path : '/' + path}`;
    const customHeaders = (options.headers as Record<string, string>) || {};
    const headers = await this.getHeaders(customHeaders);

    try {
      const response = await fetch(url, {
        ...options,
        headers,
      });

      if (!response.ok) {
        // Backend restart / token rotation recovery: attempt one re-auth sync
        if (response.status === 401 && !isRetry) {
          await this.initToken(true);
          return this.request<T>(path, options, true);
        }

        let errData = null;
        try {
          errData = await response.json();
        } catch (_) {
          errData = await response.text();
        }
        const errMsg = (errData && errData.detail) || response.statusText || `HTTP Error ${response.status}`;
        throw new ApiError(errMsg, response.status, errData);
      }

      if (response.status === 204) {
        return null as unknown as T;
      }

      return await response.json();
    } catch (err: any) {
      if (err?.name === 'AbortError') throw err;
      if (err instanceof ApiError) throw err;
      throw new ApiError(err.message || 'Network connection failed', 0, err);
    }
  }

  /**
   * Authenticated streaming request for LLM generation or agent events
   */
  public async stream(
    path: string,
    body: any,
    onChunk: (chunk: string) => void,
    signal?: AbortSignal
  ): Promise<void> {
    const url = `${this.baseUrl}${path.startsWith('/') ? path : '/' + path}`;
    const headers = await this.getHeaders();

    const response = await fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal,
    });

    if (!response.ok) {
      if (response.status === 401) {
        await this.initToken(true);
        const retryHeaders = await this.getHeaders();
        const retryResponse = await fetch(url, {
          method: 'POST',
          headers: retryHeaders,
          body: JSON.stringify(body),
          signal,
        });
        if (retryResponse.ok && retryResponse.body) {
          const reader = retryResponse.body.getReader();
          const decoder = new TextDecoder();
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            const text = decoder.decode(value, { stream: true });
            onChunk(text);
          }
          return;
        }
      }
      throw new ApiError(`Stream failed: ${response.statusText}`, response.status);
    }

    if (!response.body) return;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const text = decoder.decode(value, { stream: true });
      onChunk(text);
    }
  }

  // Generic HTTP verbs
  public async get<T = any>(path: string, options?: RequestInit): Promise<T> {
    return this.request<T>(path, { ...options, method: 'GET' });
  }

  public async post<T = any>(path: string, body?: any, options?: RequestInit): Promise<T> {
    return this.request<T>(path, {
      ...options,
      method: 'POST',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  }

  public async put<T = any>(path: string, body?: any, options?: RequestInit): Promise<T> {
    return this.request<T>(path, {
      ...options,
      method: 'PUT',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  }

  public async delete<T = any>(path: string, options?: RequestInit): Promise<T> {
    return this.request<T>(path, { ...options, method: 'DELETE' });
  }

  private telemetry: any = null;

  // System & Health
  public async checkHealth(): Promise<boolean> {
    try {
      const res = await fetch(`${this.baseUrl}/health`, { signal: AbortSignal.timeout(2500) });
      if (res.ok) {
        try {
          this.telemetry = await res.json();
        } catch (_) {
          this.telemetry = { status: 'healthy', version: '0.1.0' };
        }
        return true;
      }
      this.telemetry = null;
      return false;
    } catch (_) {
      this.telemetry = null;
      return false;
    }
  }

  public getTelemetry(): any {
    return this.telemetry;
  }

  public async getSystemHardware(): Promise<any> {
    return this.get('/system/hardware');
  }

  // Config & Credentials (Protected, strictly returns masked hints)
  public async getConfig(): Promise<any> {
    return this.get('/config');
  }

  public async saveConfig(data: Record<string, any>): Promise<any> {
    return this.post('/config', data);
  }

  // MCP
  public async getMcpServers(): Promise<any> {
    return this.get('/mcp/servers');
  }

  public async connectMcp(
    server_id: string,
    command: string = '',
    args: string[] = [],
    options?: { url?: string; headers?: Record<string, string> }
  ): Promise<any> {
    return this.post('/mcp/connect', {
      server_id,
      command: command || undefined,
      args,
      url: options?.url || undefined,
      headers: options?.headers || undefined,
    });
  }

  public async disconnectMcp(server_id: string): Promise<any> {
    return this.post('/mcp/disconnect', { server_id });
  }

  // Agent Missions & Tasks
  public async getTasks(): Promise<any> {
    return this.get('/agent/tasks');
  }

  public async createTask(title: string, prompt?: string, policy: string = 'SUPERVISED', options: { model?: string; workspace_root?: string; agent_engine?: string; file_outcome_contract?: { expected_outputs: Record<string, string>; protected_inputs: string[]; reject_extra_files: boolean } } = {}): Promise<any> {
    const obj = prompt || title;
    return this.post('/agent/tasks/create', {
      objective: obj,
      title,
      prompt: obj,
      mode: policy,
      policy,
      ...options
    });
  }

  public async getOpenCodeStatus(workspace?: string): Promise<any> {
    return this.get(workspace ? `/agent/engine/opencode/status?workspace=${encodeURIComponent(workspace)}` : '/agent/engine/opencode/status');
  }

  public async getDynamicModels(): Promise<any> {
    return this.get('/agent/models/dynamic');
  }

  public async getTask(taskId: string): Promise<any> {
    return this.get(`/agent/tasks/${taskId}`);
  }

  public async runTask(taskId: string): Promise<any> {
    return this.post(`/agent/tasks/${taskId}/run`);
  }

  public async pauseTask(taskId: string): Promise<any> {
    return this.post(`/agent/tasks/${taskId}/pause`);
  }

  public async resumeTask(taskId: string): Promise<any> {
    return this.post(`/agent/tasks/${taskId}/resume`);
  }

  public async cancelTask(taskId: string): Promise<any> {
    return this.post(`/agent/tasks/${taskId}/cancel`);
  }

  public async respondApproval(taskId: string, approvalId: string, approved: boolean): Promise<any> {
    return this.post(`/agent/tasks/${taskId}/approvals/${approvalId}/respond`, { approved });
  }

  /**
   * Subscribe to live SSE events for an active agent task
   */
  public async streamTaskEvents(
    taskId: string,
    onEvent: (event: any) => void,
    signal?: AbortSignal,
    sinceSeq: number = 0
  ): Promise<void> {
    const url = `${this.baseUrl}/agent/tasks/${encodeURIComponent(taskId)}/events?since_seq=${sinceSeq}`;
    const headers = await this.getHeaders({ Accept: 'text/event-stream' });

    try {
      const response = await fetch(url, {
        headers,
        signal
      });

      if (!response.ok) {
        throw new ApiError(`Event stream failed: ${response.statusText}`, response.status);
      }

      if (!response.body) return;
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          const trimmed = line.trim();
          if (trimmed.startsWith('data: ')) {
            try {
              const data = JSON.parse(trimmed.slice(6));
              onEvent(data);
            } catch (err) {
              console.warn('[streamTaskEvents] JSON parse error:', err);
            }
          }
        }
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        console.warn(`[streamTaskEvents] Stream connection closed: ${err.message}`);
      }
    }
  }

  // Memory
  public async getMemories(query?: string): Promise<any> {
    const path = query ? `/memory/search?query=${encodeURIComponent(query)}` : '/memory/list';
    return this.get(path);
  }

  public async addMemory(
    content: string,
    scope: string = 'personal',
    context?: string,
    source: string = 'user'
  ): Promise<any> {
    return this.post('/memory/add', { content, scope, context, source });
  }

  public async deleteMemory(id: string): Promise<any> {
    return this.delete(`/memory/${id}`);
  }

  // RAG / Workspace
  public async indexDirectory(directoryPath: string): Promise<any> {
    return this.post('/rag/index', { directory_path: directoryPath });
  }

  public async searchRag(query: string, limit: number = 5): Promise<any> {
    return this.post('/rag/search', { query, limit });
  }

  // The Forge (Autonomous Learning & Distillation)
  public async getForgeStats(): Promise<any> {
    return this.get('/forge/stats');
  }

  public async getAutoTrainStatus(): Promise<any> {
    return this.get('/forge/auto-train/status');
  }

  public async runAutoTrainCycle(force: boolean = false, dryRun: boolean = false): Promise<any> {
    return this.post('/forge/auto-train/run', { force, dry_run: dryRun });
  }

  public async getSelfPlayStatus(): Promise<any> {
    return this.get('/forge/self-play/status');
  }

  public async runSelfPlaySession(payload: {
    domain?: string;
    topic?: string;
    doc_urls?: string[];
    max_challenges?: number;
    rollouts_per_challenge?: number;
    model?: string;
    compile_skills?: boolean;
  }): Promise<any> {
    return this.post('/forge/self-play/run', payload);
  }

  public async stopSelfPlaySession(): Promise<any> {
    return this.post('/forge/self-play/stop', {});
  }

  public async getForgeTrajectories(): Promise<any> {
    return this.get('/forge/trajectories');
  }

  public async reviewForgeTrajectory(id: string, review: { status: string; training_approved: boolean; consent_eligible: boolean; outcome_evidence: string }): Promise<any> {
    return this.post(`/forge/trajectories/${encodeURIComponent(id)}/review`, review);
  }

  public async importForgeTrajectory(payload: {
    objective: string;
    model_identity?: string;
    provenance?: string;
    steps: Array<Record<string, unknown>>;
    verification_passed?: boolean;
    consent_eligible?: boolean;
    training_approved?: boolean;
    outcome_evidence?: string;
    compile_skill?: boolean;
    skill_domain?: string;
  }): Promise<any> {
    return this.post('/forge/trajectories/import', payload);
  }

  public async submitResponseFeedback(payload: {
    prompt: string;
    model_response: string;
    model_id?: string;
    verdict: 'correct' | 'wrong';
    corrected_response?: string;
    ask_teacher?: boolean;
    execute_with_teacher?: boolean;
    auto_train?: boolean;
    teacher_model?: string;
    feedback_note?: string;
    workspace_root?: string;
  }): Promise<any> {
    return this.post('/forge/feedback', payload);
  }

  public async getForgeSkills(): Promise<any> {
    return this.get('/forge/skills');
  }

  public async getAgentTools(): Promise<any> {
    return this.get('/agent/tools');
  }

  public async previewSkill(content: string, filename: string): Promise<any> {
    return this.post('/forge/skills/import/preview', {content, filename});
  }

  public async installSkill(content: string, filename: string, sha256: string): Promise<any> {
    return this.post('/forge/skills/import/install', {content, filename, sha256});
  }

  public async setSkillEnabled(id: string, enabled: boolean): Promise<any> {
    return this.post(`/forge/skills/${encodeURIComponent(id)}/enabled`, {enabled});
  }

  public async executeSkill(id: string, args: Record<string, unknown>, workspace_root: string): Promise<any> {
    return this.post(`/forge/skills/${encodeURIComponent(id)}/execute`, {arguments: args, workspace_root});
  }

  public async getForgeJobs(): Promise<any> {
    return this.get('/forge/train/jobs');
  }

  public async getDatasetPreview(): Promise<any> {
    return this.get('/forge/dataset/preview');
  }

  public async curateDataset(): Promise<any> {
    return this.post('/forge/dataset/curate', { train_split_ratio: 0.8 });
  }

  public async submitTraining(config: any): Promise<any> {
    return this.post('/forge/train/submit', config);
  }

  public async cancelTrainingJob(jobId: string): Promise<any> {
    return this.post(`/forge/train/jobs/${jobId}/cancel`, {});
  }

  public async promoteModel(adapter_path: string, candidate_model_id: string, baseline_model_id: string = 'nullpk'): Promise<any> {
    return this.post('/forge/promote', { adapter_path, candidate_model_id, baseline_model_id });
  }

  public async rollbackModel(): Promise<any> {
    return this.post('/forge/rollback', {});
  }

  public async evaluateModels(candidate_model_id: string, baseline_model_id: string = 'nullpk', candidate_adapter_path?: string): Promise<any> {
    return this.post('/forge/evaluate', { candidate_model_id, baseline_model_id, candidate_adapter_path });
  }

  // Conversations & Chat
  public async getConversations(): Promise<any> {
    return this.get('/conversations');
  }

  public async getConversation(id: string): Promise<any> {
    return this.get(`/conversations/${id}`);
  }

  public async createConversation(data: any): Promise<any> {
    return this.post('/conversations', data);
  }

  public async updateConversation(id: string, data: any): Promise<any> {
    return this.put(`/conversations/${id}`, data);
  }

  public async deleteConversation(id: string): Promise<any> {
    return this.delete(`/conversations/${id}`);
  }

  public async agentChat(payload: any, signal?: AbortSignal): Promise<any> {
    return this.request('/agent/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    });
  }

  // Research Laboratory
  public async getResearchModels(): Promise<any> {
    return this.get('/research/models');
  }

  public async getResearchHypotheses(): Promise<any> {
    return this.get('/research/hypotheses');
  }

  public async createResearchHypothesis(payload: any): Promise<any> {
    return this.post('/research/hypotheses', payload);
  }

  public async getResearchBenchmarks(): Promise<any> {
    return this.get('/research/benchmarks');
  }

  public async runResearchBenchmark(payload: any): Promise<any> {
    return this.post('/research/benchmark/run', payload);
  }

  public async getResearchExperiments(): Promise<any> {
    return this.get('/research/experiments');
  }

  public async getResearchReport(): Promise<any> {
    return this.get('/research/reports');
  }

  public async getResearchHardwareProfile(modelId: string = 'nullpk-3b'): Promise<any> {
    return this.get(`/research/hardware/profile?model_id=${encodeURIComponent(modelId)}`);
  }

  // Nexus Browser (V6.1)
  public async getBrowserStatus(): Promise<any> {
    return this.get('/browser/status');
  }

  public async launchBrowser(url?: string): Promise<any> {
    return this.post('/browser/session/launch', url ? { url } : {});
  }

  public async closeBrowser(): Promise<any> {
    return this.post('/browser/session/close', {});
  }

  public async browserNavigate(url: string): Promise<any> {
    return this.post('/browser/navigate', { url });
  }

  public async getBrowserScreenshot(quality: number = 75, fullPage: boolean = false): Promise<any> {
    return this.get(`/browser/screenshot?quality=${quality}&full_page=${fullPage}`);
  }

  public async getBrowserTabs(): Promise<any> {
    return this.get('/browser/tabs');
  }

  public async newBrowserTab(url?: string): Promise<any> {
    return this.post('/browser/tabs/new', url ? { url } : {});
  }

  public async switchBrowserTab(tabId: string): Promise<any> {
    return this.post('/browser/tabs/switch', { tab_id: tabId });
  }

  public async closeBrowserTab(tabId: string): Promise<any> {
    return this.post('/browser/tabs/close', { tab_id: tabId });
  }

  public async setBrowserControlMode(mode: 'AGENT_CONTROL' | 'USER_CONTROL'): Promise<any> {
    return this.post('/browser/control/mode', { mode });
  }

  public async resolveBrowserApproval(approvalId: string, approved: boolean): Promise<any> {
    return this.post('/browser/approval/resolve', { approval_id: approvalId, approved });
  }

  public async executeBrowserAction(payload: {
    action: string;
    selector?: string;
    value?: string;
    text?: string;
    key?: string;
    x?: number;
    y?: number;
    direction?: string;
    amount?: number;
    press_enter?: boolean;
  }): Promise<any> {
    return this.post('/browser/action', payload);
  }

  public async getBrowserObservation(): Promise<any> {
    return this.get('/browser/observation');
  }

  public async getBrowserDom(selector: string = 'body'): Promise<any> {
    return this.get(`/browser/dom?selector=${encodeURIComponent(selector)}`);
  }

  public async getBrowserActivity(): Promise<any> {
    return this.get('/browser/activity');
  }

  // Offline Voice Transcription (Local Whisper STT)
  public async transcribeVoice(audioBlob: Blob, filename: string = 'recording.webm'): Promise<{ text: string; engine?: string }> {
    await this.initToken();
    const form = new FormData();
    form.append('file', audioBlob, filename);
    const headers: Record<string, string> = {};
    if (this.token) {
      headers['X-Nexus-Token'] = this.token;
    }
    const resp = await fetch(`${this.baseUrl}/voice/transcribe`, {
      method: 'POST',
      headers,
      body: form,
    });
    if (!resp.ok) {
      const errText = await resp.text().catch(() => resp.statusText);
      throw new Error(`Voice transcription failed (${resp.status}): ${errText}`);
    }
    return resp.json();
  }
}

export const api = new ApiClient();
