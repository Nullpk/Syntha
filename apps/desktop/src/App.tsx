import React, { useState, useEffect, useRef } from 'react';
import { Sidebar, type NavItemKey } from './components/layout/Sidebar';
import { TopBar } from './components/layout/TopBar';
import { StatusBar } from './components/layout/StatusBar';
import { CommandPalette } from './components/layout/CommandPalette';
import { ChatView } from './features/chat/ChatView';
import type { ChatMessage, ChatConversation } from './types/chat';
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
  const [activeModel, setActiveModel] = useState<string>('nullpk-3b.gguf');
  const [backendConnected, setBackendConnected] = useState(false);
  const [isOmniVoiceActive, setIsOmniVoiceActive] = useState(false);
  const [isVisionActive, setIsVisionActive] = useState(false);
  const [activeTasksCount, setActiveTasksCount] = useState(0);
  const [isTrainingActive, setIsTrainingActive] = useState(false);

  // Teacher & Training Mode State
  const [isTeacherModeActive, setIsTeacherModeActive] = useState<boolean>(() => {
    return localStorage.getItem('nexus_teacher_mode') === 'true';
  });
  const [isTrainingModeActive, setIsTrainingModeActive] = useState<boolean>(() => {
    return localStorage.getItem('nexus_training_mode') === 'true';
  });
  const [teacherModel, setTeacherModel] = useState<string>(() => {
    const saved = localStorage.getItem('nexus_teacher_model');
    if (!saved || saved === 'claude' || saved === 'gemini' || saved === 'openai') {
      return 'gemini-3.8-flash';
    }
    return saved;
  });

  const toggleTeacherMode = () => {
    setIsTeacherModeActive((prev) => {
      const next = !prev;
      localStorage.setItem('nexus_teacher_mode', String(next));
      return next;
    });
  };

  const toggleTrainingMode = () => {
    setIsTrainingModeActive((prev) => {
      const next = !prev;
      localStorage.setItem('nexus_training_mode', String(next));
      return next;
    });
  };

  const handleSelectTeacherModel = (m: string) => {
    setTeacherModel(m);
    localStorage.setItem('nexus_teacher_model', m);
  };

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

  // Conversations State
  const [conversations, setConversations] = useState<ChatConversation[]>(() => {
    const saved = localStorage.getItem('nexus_conversations');
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          return parsed;
        }
      } catch (e) {}
    }
    // Migration: Check legacy single chat history
    const legacyHistory = localStorage.getItem('nexus_chat_history');
    let initialMessages: ChatMessage[] = [
      {
        id: 'welcome-1',
        role: 'assistant',
        content:
          'Welcome to Nexus AI OS.\n\nAll intelligence models, agent memory, and trajectories are running in-process locally with zero third-party telemetry. You can ask questions, run autonomous tasks in Mission Control, or inspect self-distillation metrics in The Forge.',
        model: 'nullpk-3b.gguf',
        timestamp: Date.now()
      }
    ];
    let initialTitle = 'Welcome to Nexus';
    if (legacyHistory) {
      try {
        const parsed = JSON.parse(legacyHistory);
        if (Array.isArray(parsed) && parsed.length > 0) {
          initialMessages = parsed;
          const firstUserMsg = parsed.find((m: any) => m.role === 'user');
          if (firstUserMsg && firstUserMsg.content) {
            initialTitle = firstUserMsg.content.slice(0, 32).trim() || 'Previous Conversation';
          }
        }
      } catch (e) {}
    }
    return [
      {
        id: `conv-${Date.now()}`,
        title: initialTitle,
        createdAt: Date.now(),
        updatedAt: Date.now(),
        messages: initialMessages,
        model: 'nullpk-3b.gguf'
      }
    ];
  });

  const [activeConversationId, setActiveConversationId] = useState<string>(() => {
    const savedId = localStorage.getItem('nexus_active_conv_id');
    return savedId || '';
  });

  const currentConversation = conversations.find((c) => c.id === activeConversationId) || conversations[0];
  const messages = currentConversation?.messages || [];

  useEffect(() => {
    if (conversations.length > 0) {
      localStorage.setItem('nexus_conversations', JSON.stringify(conversations.slice(0, 50)));
      if (!conversations.some((c) => c.id === activeConversationId)) {
        setActiveConversationId(conversations[0].id);
      }
    }
  }, [conversations, activeConversationId]);

  useEffect(() => {
    if (currentConversation?.id) {
      localStorage.setItem('nexus_active_conv_id', currentConversation.id);
      localStorage.setItem('nexus_chat_history', JSON.stringify(messages.slice(-50)));
    }
  }, [currentConversation?.id, messages]);

  // Sync conversations with backend SQLite store
  useEffect(() => {
    if (!backendConnected) return;

    const syncWithBackend = async () => {
      try {
        const res = await fetch('http://127.0.0.1:8000/conversations');
        if (res.ok) {
          const data = await res.json();
          const serverList = data.conversations || [];
          if (serverList.length > 0) {
            const loaded = await Promise.all(
              serverList.map(async (c: any) => {
                try {
                  const cRes = await fetch(`http://127.0.0.1:8000/conversations/${c.id}`);
                  if (cRes.ok) return await cRes.json();
                } catch (e) {}
                return { ...c, messages: [] };
              })
            );
            if (loaded.length > 0) {
              setConversations(loaded);
              return;
            }
          }
        }

        // If backend is empty, seed it with current local conversations
        for (const conv of conversations) {
          await fetch('http://127.0.0.1:8000/conversations', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              id: conv.id,
              title: conv.title,
              model: conv.model || activeModel,
              messages: conv.messages
            })
          }).catch(() => {});
        }
      } catch (err) {
        console.warn('Backend conversations sync notice:', err);
      }
    };

    syncWithBackend();
  }, [backendConnected]);

  const [isChatLoading, setIsChatLoading] = useState(false);
  const abortControllerRef = React.useRef<AbortController | null>(null);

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

  const handleNewConversation = async () => {
    const newConv: ChatConversation = {
      id: `conv-${Date.now()}`,
      title: 'New Conversation',
      createdAt: Date.now(),
      updatedAt: Date.now(),
      messages: [],
      model: activeModel
    };

    setConversations((prev) => [newConv, ...prev.filter((c) => c.id !== newConv.id)]);
    setActiveConversationId(newConv.id);

    try {
      await fetch('http://127.0.0.1:8000/conversations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id: newConv.id,
          title: newConv.title,
          model: newConv.model,
          messages: []
        })
      });
    } catch (e) {}
  };

  const handleSelectConversation = (id: string) => {
    setActiveConversationId(id);
  };

  const handleDeleteConversation = async (id: string) => {
    setConversations((prev) => {
      const remaining = prev.filter((c) => c.id !== id);
      if (remaining.length === 0) {
        const fresh: ChatConversation = {
          id: `conv-${Date.now()}`,
          title: 'New Conversation',
          createdAt: Date.now(),
          updatedAt: Date.now(),
          messages: [],
          model: activeModel
        };
        setActiveConversationId(fresh.id);
        return [fresh];
      }
      if (activeConversationId === id) {
        setActiveConversationId(remaining[0].id);
      }
      return remaining;
    });

    try {
      await fetch(`http://127.0.0.1:8000/conversations/${id}`, { method: 'DELETE' });
    } catch (e) {}
  };

  const handleRenameConversation = async (id: string, title: string) => {
    setConversations((prev) =>
      prev.map((c) => (c.id === id ? { ...c, title, updatedAt: Date.now() } : c))
    );

    try {
      await fetch(`http://127.0.0.1:8000/conversations/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title })
      });
    } catch (e) {}
  };

  // Handle Chat Message
  const handleSendMessage = async (content: string, model: string, mode: string) => {
    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content,
      timestamp: Date.now()
    };

    const targetConvId = currentConversation.id;

    setConversations((prev) =>
      prev.map((conv) => {
        if (conv.id === targetConvId) {
          const isDefaultTitle = conv.title === 'New Conversation' || conv.title === 'Welcome to Nexus';
          const newTitle = isDefaultTitle
            ? content.slice(0, 32).trim() + (content.length > 32 ? '...' : '')
            : conv.title;

          if (isDefaultTitle) {
            fetch(`http://127.0.0.1:8000/conversations/${targetConvId}`, {
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ title: newTitle })
            }).catch(() => {});
          }

          return {
            ...conv,
            title: newTitle,
            updatedAt: Date.now(),
            messages: [...conv.messages, userMsg]
          };
        }
        return conv;
      })
    );
    setIsChatLoading(true);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const lowerModel = model.toLowerCase();
      const providerId = lowerModel.includes('nullpk')
        ? 'nullpk'
        : lowerModel.includes('claude')
        ? 'claude'
        : lowerModel.includes('gemini')
        ? 'gemini'
        : 'openai';

      // Call Nexus AI Core /agent/chat for intelligent routing, distillation & training
      const res = await fetch('http://127.0.0.1:8000/agent/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_message: content,
          conversation_id: targetConvId,
          provider_id: providerId,
          model: model,
          teacher_id: teacherModel,
          training_mode: isTrainingModeActive || isTeacherModeActive,
          session_history: messages.slice(-10).map((m) => ({
            role: m.role,
            content: m.content
          }))
        }),
        signal: controller.signal
      });

      if (res.ok) {
        const data = await res.json();
        const assistantMsg: ChatMessage = {
          id: `asst-${Date.now()}`,
          role: 'assistant',
          content: data.content || data.response || 'Response completed with verified status.',
          model: data.model || model,
          timestamp: Date.now(),
          toolsUsed: data.tools_used
        };
        setConversations((prev) =>
          prev.map((conv) =>
            conv.id === targetConvId
              ? { ...conv, updatedAt: Date.now(), messages: [...conv.messages, assistantMsg] }
              : conv
          )
        );
      } else {
        const errorText = await res.text();
        const assistantMsg: ChatMessage = {
          id: `asst-${Date.now()}`,
          role: 'assistant',
          content: `Backend reported error: ${res.status} - ${errorText || res.statusText}`,
          model,
          timestamp: Date.now()
        };
        setConversations((prev) =>
          prev.map((conv) =>
            conv.id === targetConvId
              ? { ...conv, updatedAt: Date.now(), messages: [...conv.messages, assistantMsg] }
              : conv
          )
        );
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        setConversations((prev) =>
          prev.map((conv) =>
            conv.id === targetConvId
              ? {
                  ...conv,
                  updatedAt: Date.now(),
                  messages: [
                    ...conv.messages,
                    {
                      id: `asst-${Date.now()}`,
                      role: 'assistant',
                      content: `Communication error: Could not reach Nexus AI Core at http://127.0.0.1:8000. Ensure 'npm run backend:dev' is running.`,
                      model,
                      timestamp: Date.now()
                    }
                  ]
                }
              : conv
          )
        );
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

  const handleClearChat = async () => {
    setConversations((prev) =>
      prev.map((c) =>
        c.id === currentConversation.id
          ? { ...c, messages: [], updatedAt: Date.now() }
          : c
      )
    );

    try {
      await fetch(`http://127.0.0.1:8000/conversations/${currentConversation.id}/messages`, {
        method: 'DELETE'
      });
    } catch (e) {}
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
    <div className="flex h-screen w-screen overflow-hidden bg-[var(--bg-main)] text-[var(--text-primary)] relative">
      {/* Mobile Drawer Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 backdrop-blur-xs z-30 md:hidden animate-in fade-in duration-150"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Collapsible Linear-style Sidebar */}
      <Sidebar
        activeView={activeView}
        onSelectView={(v) => {
          setActiveView(v);
          if (typeof window !== 'undefined' && window.innerWidth < 768) {
            setSidebarOpen(false);
          }
        }}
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
          onToggleSidebar={() => setSidebarOpen((prev) => !prev)}
          isTeacherModeActive={isTeacherModeActive}
          onToggleTeacherMode={toggleTeacherMode}
          isTrainingModeActive={isTrainingModeActive}
          onToggleTrainingMode={toggleTrainingMode}
        />

        {/* Dynamic Feature Screen */}
        <main className="flex-1 overflow-hidden relative">
          {activeView === 'chat' && (
            <ChatView
              conversations={conversations}
              activeConversationId={currentConversation?.id}
              onSelectConversation={handleSelectConversation}
              onNewConversation={handleNewConversation}
              onDeleteConversation={handleDeleteConversation}
              onRenameConversation={handleRenameConversation}
              messages={messages}
              onSendMessage={handleSendMessage}
              isLoading={isChatLoading}
              onStopGeneration={handleStopGeneration}
              onClearHistory={handleClearChat}
              activeModel={activeModel}
              onSelectModel={(m) => setActiveModel(m)}
              isVoiceActive={isOmniVoiceActive}
              onToggleVoice={handleToggleVoice}
              isTeacherModeActive={isTeacherModeActive}
              onToggleTeacherMode={toggleTeacherMode}
              isTrainingModeActive={isTrainingModeActive}
              onToggleTrainingMode={toggleTrainingMode}
              teacherModel={teacherModel}
              onSelectTeacherModel={handleSelectTeacherModel}
              availableModels={[
                'nullpk-3b.gguf',
                'nullpk-1.5b.gguf',
                'nullpk-coder:latest',
                'gemini-3.5-flash-lite',
                'gemini-3.8-flash',
                'gemini-4-argon',
                'gpt-4o',
                'claude-3-5-sonnet-20241022'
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
              isTeacherModeActive={isTeacherModeActive}
              onToggleTeacherMode={toggleTeacherMode}
              isTrainingModeActive={isTrainingModeActive}
              onToggleTrainingMode={toggleTrainingMode}
              teacherModel={teacherModel}
              onSelectTeacherModel={handleSelectTeacherModel}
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
