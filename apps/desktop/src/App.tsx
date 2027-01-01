import React, { useState, useEffect, useRef, Suspense, lazy } from 'react';
import { Sidebar, type NavItemKey } from './components/layout/Sidebar';
import { TopBar } from './components/layout/TopBar';
import { StatusBar } from './components/layout/StatusBar';
import { CommandPalette } from './components/layout/CommandPalette';
import { ChatView } from './features/chat/ChatView';
import type { ChatMessage, ChatConversation } from './types/chat';
import { invoke } from '@tauri-apps/api/core';
import { api } from './services/api';

const MissionControlView = lazy(() =>
  import('./features/missions/MissionControlView').then((m) => ({ default: m.MissionControlView }))
);
const ForgeView = lazy(() =>
  import('./features/forge/ForgeView').then((m) => ({ default: m.ForgeView }))
);
const ModelsView = lazy(() =>
  import('./features/models/ModelsView').then((m) => ({ default: m.ModelsView }))
);
const MemoryView = lazy(() =>
  import('./features/memory/MemoryView').then((m) => ({ default: m.MemoryView }))
);
const McpView = lazy(() =>
  import('./features/mcp/McpView').then((m) => ({ default: m.McpView }))
);
const WorkspaceView = lazy(() =>
  import('./features/workspace/WorkspaceView').then((m) => ({ default: m.WorkspaceView }))
);
const NexusBrowserView = lazy(() =>
  import('./features/browser/NexusBrowserView').then((m) => ({ default: m.NexusBrowserView }))
);
const SettingsView = lazy(() =>
  import('./features/settings/SettingsView').then((m) => ({ default: m.SettingsView }))
);

export default function App() {

  const [activeView, setActiveView] = useState<NavItemKey>('chat');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [activeModel, setActiveModel] = useState<string>('nullpk-7b.gguf');
  const [backendConnected, setBackendConnected] = useState(false);
  const [isOmniVoiceActive, setIsOmniVoiceActive] = useState(false);
  const [isVoiceTranscribing, setIsVoiceTranscribing] = useState(false);
  const [voiceDraft, setVoiceDraft] = useState<{ text: string; seq: number } | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const voiceStreamRef = useRef<MediaStream | null>(null);
  const voiceChunksRef = useRef<Blob[]>([]);
  const vadTimerRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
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
    if (
      !saved ||
      ['claude', 'gemini', 'openai', 'gemini-4-argon', 'gemini-2.5-flash', 'gemini-2.5-pro'].includes(saved)
    ) {
      return 'gemini-4-hydrogen';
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
          'Welcome to Syntha.\n\nAll intelligence models, agent memory, and trajectories are running in-process locally with zero third-party telemetry. You can ask questions, run autonomous tasks in Mission Control, or inspect self-distillation metrics in The Forge.',
        model: 'nullpk-7b.gguf',
        timestamp: Date.now()
      }
    ];
    let initialTitle = 'Welcome to Syntha';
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
        model: 'nullpk-7b.gguf'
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
        const data = await api.getConversations();
        const serverList = (data && (data.conversations || (Array.isArray(data) ? data : []))) || [];
        if (serverList.length > 0) {
          const loaded = await Promise.all(
            serverList.map(async (c: any) => {
              try {
                const single = await api.getConversation(c.id);
                if (single) return single;
              } catch (e) {}
              return { ...c, messages: [] };
            })
          );
          if (loaded.length > 0) {
            setConversations(loaded);
            return;
          }
        }

        // If backend is empty, seed it with current local conversations
        for (const conv of conversations) {
          await api.createConversation({
            id: conv.id,
            title: conv.title,
            model: conv.model || activeModel,
            messages: conv.messages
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

  const [hardwareInfo, setHardwareInfo] = useState<{ gpu_name?: string; gpu_short_name?: string; gpu_available?: boolean }>({});

  // Backend Health Polling
  const checkHealth = async () => {
    const isOk = await api.checkHealth();
    setBackendConnected(isOk);
    if (isOk) {
      const telemetry = api.getTelemetry();
      if (telemetry) {
        setHardwareInfo({
          gpu_name: telemetry.gpu_name || telemetry.device,
          gpu_short_name: telemetry.gpu_short_name,
          gpu_available: telemetry.gpu_accelerated
        });
      }
    }
  };

  const fetchActiveStats = async () => {
    try {
      const data = await api.getTasks();
      if (data) {
        const taskList = (data as any).tasks || (Array.isArray(data) ? data : []);
        const running = taskList.filter((t: any) => t.status === 'RUNNING').length;
        setActiveTasksCount(running);
      }
    } catch (e) {}

    try {
      const data = await api.getForgeStats();
      if (data) {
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
      await api.createConversation({
        id: newConv.id,
        title: newConv.title,
        model: newConv.model,
        messages: []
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
      await api.deleteConversation(id);
    } catch (e) {}
  };

  const handleRenameConversation = async (id: string, title: string) => {
    setConversations((prev) =>
      prev.map((c) => (c.id === id ? { ...c, title, updatedAt: Date.now() } : c))
    );

    try {
      await api.updateConversation(id, { title });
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
          const isDefaultTitle = conv.title === 'New Conversation' || conv.title === 'Welcome to Syntha' || conv.title === 'Welcome to Nexus';
          const newTitle = isDefaultTitle
            ? content.slice(0, 32).trim() + (content.length > 32 ? '...' : '')
            : conv.title;

          if (isDefaultTitle) {
            api.updateConversation(targetConvId, { title: newTitle }).catch(() => {});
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
      const data = await api.agentChat({
        user_message: content,
        conversation_id: targetConvId,
        provider_id: providerId,
        model: model,
        mode: mode || 'AUTO',
        teacher_id: teacherModel,
        training_mode: isTeacherModeActive || isTrainingModeActive,
        session_history: messages
          .filter((m) => {
            const c = m.content || '';
            return (
              !c.includes('⚠️ **[Nullpk') &&
              !c.includes('Requested tokens') &&
              !c.includes('Standalone GGUF error') &&
              !c.includes('Communication error:')
            );
          })
          .slice(-10)
          .map((m) => ({
            role: m.role,
            content: m.content
          }))
      }, controller.signal);

      const assistantMsg: ChatMessage = {
        id: `asst-${Date.now()}`,
        role: 'assistant',
        content: data?.content || data?.response || 'Response completed with verified status.',
        model: data?.model || model,
        timestamp: Date.now(),
        toolsUsed: data?.tools_used || data?.toolsUsed,
        taskId: data?.task_id || data?.taskId,
        taskStatus: data?.task_status || data?.taskStatus || (data?.task_id ? 'COMPLETED' : undefined)
      };
      setConversations((prev) =>
        prev.map((conv) =>
          conv.id === targetConvId
            ? { ...conv, updatedAt: Date.now(), messages: [...conv.messages, assistantMsg] }
            : conv
        )
      );
      fetchActiveStats();
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        const errorMsg = err.message || 'Communication error: Could not reach Syntha AI Core.';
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
                      content: `Syntha Core notice: ${errorMsg}`,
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
      await api.delete(`/conversations/${currentConversation.id}/messages`);
    } catch (e) {}
  };

  const handlePauseTask = async (taskId: string) => {
    try {
      await api.pauseTask(taskId);
      setConversations((prev) =>
        prev.map((c) => ({
          ...c,
          messages: c.messages.map((m) =>
            m.taskId === taskId ? { ...m, taskStatus: 'PAUSED' } : m
          )
        }))
      );
      fetchActiveStats();
    } catch (e) {
      console.error('Failed to pause task', e);
    }
  };

  const handleResumeTask = async (taskId: string) => {
    try {
      await api.resumeTask(taskId);
      setConversations((prev) =>
        prev.map((c) => ({
          ...c,
          messages: c.messages.map((m) =>
            m.taskId === taskId ? { ...m, taskStatus: 'RUNNING' } : m
          )
        }))
      );
      fetchActiveStats();
    } catch (e) {
      console.error('Failed to resume task', e);
    }
  };

  const handleCancelTask = async (taskId: string) => {
    try {
      await api.cancelTask(taskId);
      setConversations((prev) =>
        prev.map((c) => ({
          ...c,
          messages: c.messages.map((m) =>
            m.taskId === taskId ? { ...m, taskStatus: 'CANCELLED' } : m
          )
        }))
      );
      fetchActiveStats();
    } catch (e) {
      console.error('Failed to cancel task', e);
    }
  };

  const updateConversationWithTask = (taskId: string, updatedTask: any) => {
    setConversations((prev) =>
      prev.map((c) => ({
        ...c,
        messages: c.messages.map((m) => {
          const effectiveTaskId = m.taskId || m.content.match(/task_[a-f0-9]{12}/)?.[0];
          if (effectiveTaskId === taskId) {
            const newStatus = updatedTask?.status || m.taskStatus;
            const newSteps = updatedTask?.steps?.map((s: any) => ({
              id: s.id,
              name: s.name,
              description: s.description,
              status: s.status,
              tools_used: s.tool_results?.map((tr: any) => tr.tool_name)
            }));
            let newContent = m.content;
            if (updatedTask?.status === 'COMPLETED') {
              newContent = newContent.replace(
                '### ⚠️ **Task Suspended - User Approval Required**',
                '### ✅ **Task Verified & Completed**'
              );
              if (updatedTask.final_result && !newContent.includes(updatedTask.final_result)) {
                newContent += `\n\n${updatedTask.final_result}`;
              }
            } else if (updatedTask?.status === 'FAILED') {
              newContent = newContent.replace(
                '### ⚠️ **Task Suspended - User Approval Required**',
                '### ❌ **Task Execution Failed**'
              );
              if (updatedTask.error && !newContent.includes(updatedTask.error)) {
                newContent += `\n\n**Error Details:**\n\`\`\`\n${updatedTask.error}\n\`\`\``;
              }
            }
            return {
              ...m,
              taskStatus: newStatus,
              steps: newSteps || m.steps,
              pendingApprovals: (newStatus === 'COMPLETED' || newStatus === 'FAILED') ? [] : (updatedTask?.pending_approvals || []),
              content: newContent
            };
          }
          return m;
        })
      }))
    );
  };

  const handleRespondApproval = async (taskId: string, approvalId: string, approved: boolean) => {
    try {
      let resolvedApprovalId = approvalId;
      if (!resolvedApprovalId || resolvedApprovalId === 'pending_initial') {
        const taskInfo = await api.getTask(taskId);
        if (taskInfo?.pending_approvals?.[0]?.id) {
          resolvedApprovalId = taskInfo.pending_approvals[0].id;
        } else if (taskInfo?.status === 'COMPLETED' || taskInfo?.status === 'FAILED') {
          updateConversationWithTask(taskId, taskInfo);
          fetchActiveStats();
          return;
        }
      }

      let updatedTask;
      try {
        updatedTask = await api.respondApproval(taskId, resolvedApprovalId || 'latest', approved);
      } catch (err) {
        console.warn('respondApproval error, retrieving current task state:', err);
        updatedTask = await api.getTask(taskId);
      }

      if (updatedTask) {
        updateConversationWithTask(taskId, updatedTask);
      }
      fetchActiveStats();
    } catch (e) {
      console.error('Failed to respond to approval', e);
    }
  };

  // Toggle Omni Voice (Click once to record, click again to transcribe via local Whisper & send)
  const handleToggleVoice = async () => {
    // If currently recording, stop and transcribe
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
      mediaRecorderRef.current.stop();
      setIsOmniVoiceActive(false);
      return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      alert('Microphone capture is not available in this WebView.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      voiceStreamRef.current = stream;
      voiceChunksRef.current = [];

      const preferredMime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';

      const recorder = preferredMime
        ? new MediaRecorder(stream, { mimeType: preferredMime })
        : new MediaRecorder(stream);

      recorder.ondataavailable = (ev: BlobEvent) => {
        if (ev.data && ev.data.size > 0) {
          voiceChunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = async () => {
        try {
          if (vadTimerRef.current !== null) {
            window.clearInterval(vadTimerRef.current);
            vadTimerRef.current = null;
          }
          if (audioCtxRef.current) {
            audioCtxRef.current.close().catch(() => {});
            audioCtxRef.current = null;
          }
          voiceStreamRef.current?.getTracks().forEach((t) => t.stop());
          voiceStreamRef.current = null;
          mediaRecorderRef.current = null;
          setIsOmniVoiceActive(false);

          const blob = new Blob(voiceChunksRef.current, { type: recorder.mimeType || 'audio/webm' });
          voiceChunksRef.current = [];
          if (blob.size < 256) return;

          setIsVoiceTranscribing(true);
          try {
            const res = await api.transcribeVoice(blob, 'voice_command.webm');
            const transcript = (res?.text || '').trim();
            if (transcript) {
              setActiveView('chat');
              setVoiceDraft({ text: transcript, seq: Date.now() });
            }
          } finally {
            setIsVoiceTranscribing(false);
          }
        } catch (err: any) {
          console.error('Syntha voice transcription failed:', err);
          alert(`Voice transcription error: ${err?.message || err}`);
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setIsOmniVoiceActive(true);

      // Hands-free Voice Activity Detection (auto-stop ~1.5s after user finishes speaking)
      try {
        const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
        const audioCtx = new AudioCtx();
        audioCtxRef.current = audioCtx;
        const source = audioCtx.createMediaStreamSource(stream);
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 512;
        source.connect(analyser);
        const data = new Uint8Array(analyser.fftSize);
        let heardSpeech = false;
        let silenceMs = 0;
        let elapsedMs = 0;
        let noiseFloor = 0.01;
        const intervalMs = 120;

        vadTimerRef.current = window.setInterval(() => {
          if (!mediaRecorderRef.current || mediaRecorderRef.current.state !== 'recording') {
            if (vadTimerRef.current !== null) {
              window.clearInterval(vadTimerRef.current);
              vadTimerRef.current = null;
            }
            return;
          }
          elapsedMs += intervalMs;
          analyser.getByteTimeDomainData(data);
          let sumSq = 0;
          for (let i = 0; i < data.length; i++) {
            const v = (data[i] - 128) / 128;
            sumSq += v * v;
          }
          const rms = Math.sqrt(sumSq / data.length);
          if (elapsedMs <= 360) {
            noiseFloor = Math.max(noiseFloor, rms);
          }
          const speechThreshold = Math.max(0.025, noiseFloor * 2.2);
          if (rms > speechThreshold) {
            heardSpeech = true;
            silenceMs = 0;
          } else if (heardSpeech) {
            silenceMs += intervalMs;
          }
          // Auto-stop and turn off mic after 1.3s of silence following speech, 8s initial silence, or 25s max
          if ((heardSpeech && silenceMs >= 1300) || (!heardSpeech && elapsedMs >= 8000) || elapsedMs >= 25000) {
            setIsOmniVoiceActive(false);
            mediaRecorderRef.current.stop();
          }
        }, intervalMs);
      } catch (vadErr) {
        console.warn('VAD init fallback (manual stop still works):', vadErr);
      }
    } catch (err: any) {
      console.error('Syntha microphone access error:', err);
      setIsOmniVoiceActive(false);
      alert(`Microphone access failed: ${err?.message || err}`);
    }
  };

  // Toggle Vision
  const handleToggleVision = async () => {
    const nextEnabled = !isVisionActive;
    try {
      await invoke('toggle_vision', { enabled: nextEnabled });
      setIsVisionActive(nextEnabled);
    } catch (e) {
      // In web browser dev preview, toggle state gracefully
      setIsVisionActive(nextEnabled);
    }
  };

  const getViewTitle = () => {
    switch (activeView) {
      case 'chat':
        return 'Syntha Chat';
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
        return 'Syntha';
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[var(--bg-main)] text-[var(--text-primary)] relative">
      {/* Mobile Drawer Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 backdrop-blur-sm z-30 md:hidden animate-in fade-in duration-150"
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
        conversations={conversations}
        activeConversationId={currentConversation?.id}
        onSelectConversation={(id) => {
          handleSelectConversation(id);
          setActiveView('chat');
        }}
        onNewConversation={() => {
          handleNewConversation();
          setActiveView('chat');
        }}
        onDeleteConversation={handleDeleteConversation}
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
              isVoiceTranscribing={isVoiceTranscribing}
              onToggleVoice={handleToggleVoice}
              voiceDraft={voiceDraft}
              isTeacherModeActive={isTeacherModeActive}
              onToggleTeacherMode={toggleTeacherMode}
              isTrainingModeActive={isTrainingModeActive}
              onToggleTrainingMode={toggleTrainingMode}
              teacherModel={teacherModel}
              onSelectTeacherModel={handleSelectTeacherModel}
              onPauseTask={handlePauseTask}
              onResumeTask={handleResumeTask}
              onCancelTask={handleCancelTask}
              onRespondApproval={handleRespondApproval}
              onTaskUpdate={updateConversationWithTask}
              onOpenBrowserFullView={() => setActiveView('browser')}
              availableModels={[
                'nullpk-7b.gguf',
                'nullpk-3b.gguf',
                'nullpk-1.5b.gguf',
                'nullpk-coder:latest',
                'gemini-4-hydrogen',
                'gemini-4-neon',
                'gemini-4-carbon',
                'gemini-3.8-flash',
                'gemini-3.5-flash-lite',
                'gpt-4o',
                'gpt-4.1',
                'claude-sonnet-4-20250514',
                'claude-3-7-sonnet-20250219'
              ]}
            />
          )}

          <Suspense fallback={<div className="flex-1 flex items-center justify-center text-xs font-mono text-[var(--text-muted)]">Loading module...</div>}>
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

            {activeView === 'browser' && <NexusBrowserView />}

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
          </Suspense>
        </main>

        {/* Minimal Bottom Status Bar */}
        <StatusBar
          backendConnected={backendConnected}
          activeModel={activeModel}
          activeTasksCount={activeTasksCount}
          isTrainingActive={isTrainingActive}
          isVisionActive={isVisionActive}
          isVoiceActive={isOmniVoiceActive}
          gpuName={hardwareInfo.gpu_short_name || hardwareInfo.gpu_name}
          gpuAvailable={hardwareInfo.gpu_available}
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
