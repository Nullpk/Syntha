import React, { useState, useEffect, useRef } from 'react';
import { Sidebar, type NavItemKey } from './components/layout/Sidebar';
import { TopBar } from './components/layout/TopBar';
import { StatusBar } from './components/layout/StatusBar';
import { CommandPalette } from './components/layout/CommandPalette';
import { ChatView, type ChatMessage } from './features/chat/ChatView';
import { MissionControlView } from './features/missions/MissionControlView';
import { ForgeView } from './features/forge/ForgeView';
import { ModelsView } from './features/models/ModelsView';
import { MemoryView } from './features/memory/MemoryView';
import { McpView } from './features/mcp/McpView';
import { WorkspaceView } from './features/workspace/WorkspaceView';
import { SettingsView } from './features/settings/SettingsView';
import { invoke } from '@tauri-apps/api/core';

export default function App() {
  const [activeView, setActiveView] = useState<NavItemKey>('chat');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [activeModel, setActiveModel] = useState<string>('nullpk-1.5b.gguf');
  const [backendConnected, setBackendConnected] = useState(false);
  const [isOmniVoiceActive, setIsOmniVoiceActive] = useState(false);
  const [isVisionActive, setIsVisionActive] = useState(false);
  const [activeTasksCount, setActiveTasksCount] = useState(0);
  const [isTrainingActive, setIsTrainingActive] = useState(false);

  // Theme Management (Defaults to Dark - Linear style)
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    return (localStorage.getItem('nexus_theme') as 'dark' | 'light') || 'dark';
  });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    if (theme === 'dark') {
      document.body.classList.add('dark');
    } else {
      document.body.classList.remove('dark');
    }
    localStorage.setItem('nexus_theme', theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  // Chat State
  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    const saved = localStorage.getItem('nexus_chat_history');
    if (saved) {
      try {
        return JSON.parse(saved);
      } catch (e) {
        return [];
      }
    }
    return [
      {
        id: 'welcome-1',
        role: 'assistant',
        content:
          'Welcome to Nexus AI OS.\n\nAll intelligence models, agent memory, and trajectories are running in-process locally with zero third-party telemetry. You can ask questions, run autonomous tasks in Mission Control, or inspect self-distillation metrics in The Forge.',
        model: 'nullpk-1.5b.gguf',
        timestamp: Date.now()
      }
    ];
  });
  const [isChatLoading, setIsChatLoading] = useState(false);
  const abortControllerRef = React.useRef<AbortController | null>(null);

  useEffect(() => {
    localStorage.setItem('nexus_chat_history', JSON.stringify(messages.slice(-50)));
  }, [messages]);

  // Backend Health Polling
  const checkHealth = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8000/health', { signal: AbortSignal.timeout(3000) });
      if (res.ok) {
        setBackendConnected(true);
      } else {
        setBackendConnected(false);
      }
    } catch (e) {
      setBackendConnected(false);
    }
  };

  const fetchActiveStats = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8000/agent/tasks');
      if (res.ok) {
        const data = await res.json();
        const running = (data.tasks || []).filter((t: any) => t.status === 'RUNNING').length;
        setActiveTasksCount(running);
      }
    } catch (e) {}

    try {
      const res = await fetch('http://127.0.0.1:8000/forge/stats');
      if (res.ok) {
        const data = await res.json();
        setIsTrainingActive(data.latest_job_status === 'TRAINING');
      }
    } catch (e) {}
  };

  useEffect(() => {
    checkHealth();
    fetchActiveStats();
    const interval = setInterval(() => {
      checkHealth();
      fetchActiveStats();
    }, 4000);
    return () => clearInterval(interval);
  }, []);

  // Keyboard Shortcuts (Cmd/Ctrl + K, Cmd/Ctrl + 1..7)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setCommandPaletteOpen((prev) => !prev);
      } else if ((e.metaKey || e.ctrlKey) && e.key === '\\') {
        e.preventDefault();
        setSidebarOpen((prev) => !prev);
      } else if ((e.metaKey || e.ctrlKey) && e.key === '1') {
        e.preventDefault();
        setActiveView('chat');
      } else if ((e.metaKey || e.ctrlKey) && e.key === '2') {
        e.preventDefault();
        setActiveView('agents');
      } else if ((e.metaKey || e.ctrlKey) && e.key === '3') {
        e.preventDefault();
        setActiveView('forge');
      } else if ((e.metaKey || e.ctrlKey) && e.key === '4') {
        e.preventDefault();
        setActiveView('models');
      } else if ((e.metaKey || e.ctrlKey) && e.key === '5') {
        e.preventDefault();
        setActiveView('memory');
      } else if ((e.metaKey || e.ctrlKey) && e.key === '6') {
        e.preventDefault();
        setActiveView('mcp');
      } else if ((e.metaKey || e.ctrlKey) && e.key === '7') {
        e.preventDefault();
        setActiveView('projects');
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // Handle Chat Message
  const handleSendMessage = async (content: string, model: string, mode: string) => {
    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content,
      timestamp: Date.now()
    };

    setMessages((prev) => [...prev, userMsg]);
    setIsChatLoading(true);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      // Direct call to Nexus AI Core
      const res = await fetch('http://127.0.0.1:8000/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: content,
          model,
          mode
        }),
        signal: controller.signal
      });

      if (res.ok) {
        const data = await res.json();
        const assistantMsg: ChatMessage = {
          id: `asst-${Date.now()}`,
          role: 'assistant',
          content: data.response || data.content || 'Response completed with verified status.',
          model,
          timestamp: Date.now(),
          toolsUsed: data.tools_used
        };
        setMessages((prev) => [...prev, assistantMsg]);
      } else {
        const errorText = await res.text();
        const assistantMsg: ChatMessage = {
          id: `asst-${Date.now()}`,
          role: 'assistant',
          content: `Backend reported error: ${res.status} - ${errorText || res.statusText}`,
          model,
          timestamp: Date.now()
        };
        setMessages((prev) => [...prev, assistantMsg]);
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        setMessages((prev) => [
          ...prev,
          {
            id: `asst-${Date.now()}`,
            role: 'assistant',
            content: `Communication error: Could not reach Nexus AI Core at http://127.0.0.1:8000. Ensure 'npm run backend:dev' is running.`,
            model,
            timestamp: Date.now()
          }
        ]);
      }
    } finally {
      setIsChatLoading(false);
      abortControllerRef.current = null;
    }
  };

  const handleStopGeneration = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsChatLoading(false);
    }
  };

  const handleClearChat = () => {
    setMessages([]);
    localStorage.removeItem('nexus_chat_history');
  };

  // Toggle Omni Voice
  const handleToggleVoice = async () => {
    setIsOmniVoiceActive((prev) => !prev);
  };

  // Toggle Vision
  const handleToggleVision = async () => {
    try {
      await invoke('toggle_vision');
      setIsVisionActive((prev) => !prev);
    } catch (e) {
      // In web browser dev preview, toggle state gracefully
      setIsVisionActive((prev) => !prev);
    }
  };

  const getViewTitle = () => {
    switch (activeView) {
      case 'chat':
        return 'Nexus Chat';
      case 'agents':
        return 'Agent Mission Control';
      case 'forge':
        return 'The Forge (ML Laboratory)';
      case 'models':
        return 'Model Registry';
      case 'memory':
        return 'Multi-Tier Memory & Knowledge';
      case 'mcp':
        return 'Skills & MCP Integrations';
      case 'projects':
        return 'Projects & RAG Indexer';
      case 'settings':
        return 'System Preferences';
      default:
        return 'Nexus AI OS';
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[var(--bg-main)] text-[var(--text-primary)]">
      {/* Collapsible Linear-style Sidebar */}
      <Sidebar
        activeView={activeView}
        onSelectView={(v) => setActiveView(v)}
        isOpen={sidebarOpen}
        onToggleOpen={() => setSidebarOpen((prev) => !prev)}
        activeModel={activeModel}
        theme={theme}
        onToggleTheme={toggleTheme}
        backendConnected={backendConnected}
      />

      {/* Main Content Column */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Top Bar with Command Palette trigger & window controls */}
        <TopBar
          title={getViewTitle()}
          onOpenCommandPalette={() => setCommandPaletteOpen(true)}
          activeModel={activeModel}
          isOmniVoiceActive={isOmniVoiceActive}
          onToggleOmniVoice={handleToggleVoice}
          isVisionActive={isVisionActive}
          onToggleVision={handleToggleVision}
        />

        {/* Dynamic Feature Screen */}
        <main className="flex-1 overflow-hidden relative">
          {activeView === 'chat' && (
            <ChatView
              messages={messages}
              onSendMessage={handleSendMessage}
              isLoading={isChatLoading}
              onStopGeneration={handleStopGeneration}
              onClearHistory={handleClearChat}
              activeModel={activeModel}
              onSelectModel={(m) => setActiveModel(m)}
              isVoiceActive={isOmniVoiceActive}
              onToggleVoice={handleToggleVoice}
              availableModels={[
                'nullpk-1.5b.gguf',
                'nullpk-coder:latest',
                'gpt-4o',
                'claude-3-5-sonnet-20241022',
                'gemini-1.5-pro'
              ]}
            />
          )}

          {activeView === 'agents' && <MissionControlView activeModel={activeModel} />}

          {activeView === 'forge' && <ForgeView />}

          {activeView === 'models' && (
            <ModelsView
              activeModel={activeModel}
              onSelectActiveModel={(m) => setActiveModel(m)}
            />
          )}

          {activeView === 'memory' && <MemoryView />}

          {activeView === 'mcp' && <McpView />}

          {activeView === 'projects' && <WorkspaceView />}

          {activeView === 'settings' && (
            <SettingsView
              theme={theme}
              onToggleTheme={toggleTheme}
              activeModel={activeModel}
              onSelectActiveModel={(m) => setActiveModel(m)}
              backendConnected={backendConnected}
            />
          )}
        </main>

        {/* Minimal Bottom Status Bar */}
        <StatusBar
          backendConnected={backendConnected}
          activeModel={activeModel}
          activeTasksCount={activeTasksCount}
          isTrainingActive={isTrainingActive}
          isVisionActive={isVisionActive}
          isVoiceActive={isOmniVoiceActive}
        />
      </div>

      {/* Raycast-style Command Palette Overlay */}
      <CommandPalette
        isOpen={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
        onSelectView={(v) => setActiveView(v)}
        onToggleTheme={toggleTheme}
        onToggleVoice={handleToggleVoice}
        onToggleVision={handleToggleVision}
        onClearChat={handleClearChat}
      />
    </div>
  );
}
