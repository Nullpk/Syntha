import React, { useState, useRef, useEffect } from 'react';
import { 
  Send, 
  Square, 
  Mic, 
  MicOff, 
  Paperclip, 
  Copy, 
  Check, 
  Bot, 
  User, 
  ChevronDown, 
  ChevronRight, 
  Terminal, 
  RefreshCw, 
  Trash2,
  Sparkles,
  ShieldCheck,
  AlertCircle,
  GraduationCap,
  Plus,
  MessageSquare,
  Search,
  X,
  Pencil,
  PanelLeft,
  PanelLeftClose,
  PanelRight,
  PanelRightClose,
  Globe,
  Maximize2,
  Clock,
  Play,
  Pause,
  ShieldAlert,
  Activity,
  CheckCircle2,
  XCircle,
  Folder,
  Settings,
  Zap,
  Wrench,
  ThumbsUp,
  ThumbsDown
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { MarkdownMessage } from '../../components/ui/MarkdownMessage';
import { api } from '../../services/api';
import { NexusBrowserView } from '../browser/NexusBrowserView';
import type { ChatMessage, ChatConversation } from '../../types/chat';

export type { ChatMessage, ChatConversation };

interface ChatViewProps {
  conversations?: ChatConversation[];
  activeConversationId?: string;
  onSelectConversation?: (id: string) => void;
  onNewConversation?: () => void;
  onDeleteConversation?: (id: string) => void;
  onRenameConversation?: (id: string, title: string) => void;
  messages: ChatMessage[];
  onSendMessage: (content: string, model: string, mode: string) => Promise<void>;
  isLoading: boolean;
  onStopGeneration?: () => void;
  onClearHistory: () => void;
  activeModel: string;
  onSelectModel: (model: string) => void;
  isVoiceActive: boolean;
  isVoiceTranscribing?: boolean;
  onToggleVoice: () => void;
  voiceDraft?: { text: string; seq: number } | null;
  availableModels: string[];
  isTeacherModeActive?: boolean;
  onToggleTeacherMode?: () => void;
  isTrainingModeActive?: boolean;
  onToggleTrainingMode?: () => void;
  teacherModel?: string;
  onSelectTeacherModel?: (model: string) => void;
  onPauseTask?: (taskId: string) => void;
  onResumeTask?: (taskId: string) => void;
  onCancelTask?: (taskId: string) => void;
  onRespondApproval?: (taskId: string, approvalId: string, approved: boolean) => Promise<void> | void;
  onTaskUpdate?: (taskId: string, task: any) => void;
  onOpenBrowserFullView?: () => void;
}

function formatRelativeTime(timestamp?: number): string {
  if (!timestamp) return '';
  const now = Date.now();
  const diffSec = Math.floor((now - timestamp) / 1000);
  if (diffSec < 60) return 'Just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays === 1) return 'Yesterday';
  if (diffDays < 7) return `${diffDays}d ago`;
  return new Date(timestamp).toLocaleDateString([], { month: 'short', day: 'numeric' });
}

export function ChatView({
  conversations = [],
  activeConversationId = '',
  onSelectConversation,
  onNewConversation,
  onDeleteConversation,
  onRenameConversation,
  messages,
  onSendMessage,
  isLoading,
  onStopGeneration,
  onClearHistory,
  activeModel,
  onSelectModel,
  isVoiceActive,
  isVoiceTranscribing = false,
  onToggleVoice,
  voiceDraft,
  availableModels,
  isTeacherModeActive = false,
  onToggleTeacherMode,
  isTrainingModeActive = false,
  onToggleTrainingMode,
  teacherModel = 'gemini-4-hydrogen',
  onSelectTeacherModel,
  onPauseTask,
  onResumeTask,
  onCancelTask,
  onRespondApproval,
  onTaskUpdate,
  onOpenBrowserFullView
}: ChatViewProps) {
  const [input, setInput] = useState('');
  const [selectedMode, setSelectedMode] = useState<'AUTO' | 'CHAT' | 'AGENT'>('AUTO');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});
  const [searchQuery, setSearchQuery] = useState('');
  const [isDrawerOpen, setIsDrawerOpen] = useState<boolean>(false);
  const [isBrowserOpen, setIsBrowserOpen] = useState<boolean>(() => {
    return localStorage.getItem('nexus_chat_browser_open') === 'true';
  });
  const [browserPanelWidth, setBrowserPanelWidth] = useState<number>(() => {
    const saved = localStorage.getItem('nexus_chat_browser_width');
    return saved ? Math.max(340, Math.min(parseInt(saved, 10), 950)) : 520;
  });
  const [isResizingBrowser, setIsResizingBrowser] = useState(false);
  const [browserRunning, setBrowserRunning] = useState(false);
  const [thinkingSeconds, setThinkingSeconds] = useState(0);
  const [liveTaskActivity, setLiveTaskActivity] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [taskApprovals, setTaskApprovals] = useState<Record<string, Array<any>>>({});
  const [actionLoading, setActionLoading] = useState<Record<string, boolean>>({});

  // Quick menu for Skills & Plugins (+ or /)
  const [showQuickMenu, setShowQuickMenu] = useState(false);
  const [quickMenuFilter, setQuickMenuFilter] = useState<'all' | 'skills' | 'tools'>('all');
  const [quickMenuSearch, setQuickMenuSearch] = useState('');
  const [availableSkills, setAvailableSkills] = useState<any[]>([]);
  const [availableTools, setAvailableTools] = useState<any[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const quickMenuRef = useRef<HTMLDivElement>(null);
  
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const editInputRef = useRef<HTMLInputElement>(null);

  const fetchSkillsAndTools = async () => {
    try {
      const [skillsRes, toolsRes] = await Promise.all([
        api.getForgeSkills().catch(() => ({ skills: [] })),
        api.getAgentTools().catch(() => ({ tools: [] }))
      ]);
      setAvailableSkills(skillsRes?.skills || []);
      setAvailableTools(toolsRes?.tools || []);
    } catch (err) {
      console.error('Failed to load skills/tools:', err);
    }
  };

  useEffect(() => {
    fetchSkillsAndTools();
  }, []);

  useEffect(() => {
    if (showQuickMenu) {
      fetchSkillsAndTools();
    }
  }, [showQuickMenu]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (quickMenuRef.current && !quickMenuRef.current.contains(e.target as Node)) {
        setShowQuickMenu(false);
      }
    };
    if (showQuickMenu) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [showQuickMenu]);

  useEffect(() => {
    if (voiceDraft?.text) {
      setInput((prev) => (prev ? `${prev} ${voiceDraft.text}` : voiceDraft.text));
      setTimeout(() => textareaRef.current?.focus(), 0);
    }
  }, [voiceDraft]);

  // Auto-open the built-in Syntha Browser panel whenever the latest assistant reply uses a browser tool
  const lastAutoOpenedMsgIdRef = useRef<string | null>(null);
  useEffect(() => {
    const last = messages[messages.length - 1];
    if (!last || last.role === 'user' || last.id === lastAutoOpenedMsgIdRef.current) return;
    const usedBrowserTool = (last.toolsUsed || []).some((t) =>
      ['open_browser', 'browser_navigate', 'browser_search', 'browser_launch', 'browse_page'].includes(t.name)
    );
    if (usedBrowserTool) {
      lastAutoOpenedMsgIdRef.current = last.id;
      setIsBrowserOpen(true);
    }
  }, [messages]);

  useEffect(() => {
    localStorage.setItem('nexus_chat_browser_open', String(isBrowserOpen));
  }, [isBrowserOpen]);

  useEffect(() => {
    localStorage.setItem('nexus_chat_browser_width', String(browserPanelWidth));
  }, [browserPanelWidth]);

  // Live elapsed timer + active task step readout while generating so user always knows Syntha isn't stuck
  useEffect(() => {
    if (!isLoading) {
      setThinkingSeconds(0);
      setLiveTaskActivity(null);
      return;
    }
    const start = Date.now();
    const tick = window.setInterval(() => {
      setThinkingSeconds(Math.floor((Date.now() - start) / 1000));
    }, 1000);

    let active = true;
    const pollActivity = async () => {
      try {
        const res = await api.getTasks();
        const tasks = res?.tasks || [];
        const running = tasks.find((t: any) =>
          ['RUNNING', 'PLANNING', 'EXECUTING_TOOL', 'REPLANNING', 'VERIFYING'].includes(t?.status)
        );
        if (!active) return;
        if (running) {
          const activeStep = (running.steps || []).find((s: any) => s.status === 'RUNNING' || s.status === 'PENDING');
          const stepLabel = activeStep ? `${activeStep.name}` : running.status;
          setLiveTaskActivity(`${running.status.toLowerCase()} · ${stepLabel}`);
        } else {
          setLiveTaskActivity(null);
        }
      } catch {
        // silent
      }
    };
    pollActivity();
    const poller = window.setInterval(pollActivity, 2000);
    return () => {
      active = false;
      window.clearInterval(tick);
      window.clearInterval(poller);
    };
  }, [isLoading]);

  // Periodic poll for browser engine status indicator
  useEffect(() => {
    let mounted = true;
    const checkBrowser = async () => {
      try {
        const st = await api.getBrowserStatus();
        if (mounted) setBrowserRunning(Boolean(st?.running));
      } catch {
        // silent
      }
    };
    checkBrowser();
    const interval = setInterval(checkBrowser, 6000);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  // Keyboard shortcut Ctrl+B or Cmd+B to toggle browser side panel
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'b' || e.key === 'B')) {
        if (document.activeElement === textareaRef.current && textareaRef.current?.selectionStart !== textareaRef.current?.selectionEnd) {
          return;
        }
        e.preventDefault();
        setIsBrowserOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const handleStartResizeBrowser = (e: React.MouseEvent) => {
    e.preventDefault();
    setIsResizingBrowser(true);
  };

  useEffect(() => {
    if (!isResizingBrowser) return;

    const handleMouseMove = (e: MouseEvent) => {
      const newWidth = window.innerWidth - e.clientX;
      if (newWidth >= 340 && newWidth <= Math.min(950, window.innerWidth - 380)) {
        setBrowserPanelWidth(newWidth);
      }
    };

    const handleMouseUp = () => {
      setIsResizingBrowser(false);
    };

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isResizingBrowser]);

  const handleNavigateBrowser = async (url: string) => {
    setIsBrowserOpen(true);
    try {
      await api.browserNavigate(url);
    } catch (err) {
      console.warn('Browser navigation note:', err);
    }
  };

  const onTaskUpdateRef = useRef(onTaskUpdate);
  onTaskUpdateRef.current = onTaskUpdate;

  useEffect(() => {
    messages.forEach((msg) => {
      const effectiveTaskId = msg.taskId || msg.content.match(/task_[a-f0-9]{12}/)?.[0];
      if (effectiveTaskId && msg.taskStatus !== 'COMPLETED' && msg.taskStatus !== 'FAILED') {
        api.getTask(effectiveTaskId)
          .then((taskData) => {
            if (taskData) {
              if (taskData.status === 'COMPLETED' || taskData.status === 'FAILED') {
                if (msg.taskStatus !== taskData.status) {
                  onTaskUpdateRef.current?.(effectiveTaskId, taskData);
                }
              } else if (taskData.pending_approvals && taskData.pending_approvals.length > 0) {
                setTaskApprovals((prev) => ({
                  ...prev,
                  [effectiveTaskId]: taskData.pending_approvals
                }));
              }
            }
          })
          .catch(() => {});
      }
    });
  }, [messages]);

  useEffect(() => {
    localStorage.setItem('nexus_chat_drawer_open', String(isDrawerOpen));
  }, [isDrawerOpen]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 180)}px`;
    }
  }, [input]);

  useEffect(() => {
    if (editingId && editInputRef.current) {
      editInputRef.current.focus();
      editInputRef.current.select();
    }
  }, [editingId]);

  // Global Ctrl+N shortcut for New Chat
  useEffect(() => {
    const handleGlobalKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'n') {
        e.preventDefault();
        onNewConversation?.();
      }
    };
    window.addEventListener('keydown', handleGlobalKey);
    return () => window.removeEventListener('keydown', handleGlobalKey);
  }, [onNewConversation]);

  const filteredSkills = availableSkills.filter((s) => {
    if (!quickMenuSearch.trim()) return true;
    const q = quickMenuSearch.toLowerCase();
    return s.name?.toLowerCase().includes(q) || s.description?.toLowerCase().includes(q);
  });

  const filteredTools = availableTools.filter((t) => {
    if (!quickMenuSearch.trim()) return true;
    const q = quickMenuSearch.toLowerCase();
    return t.name?.toLowerCase().includes(q) || t.description?.toLowerCase().includes(q);
  });

  const combinedItems = [
    ...(quickMenuFilter === 'all' || quickMenuFilter === 'skills'
      ? filteredSkills.map((s) => ({
          type: 'skill' as const,
          id: s.id,
          name: s.name,
          description: s.description,
          status: s.status,
          skill_type: s.skill_type
        }))
      : []),
    ...(quickMenuFilter === 'all' || quickMenuFilter === 'tools'
      ? filteredTools.map((t) => ({
          type: 'tool' as const,
          id: t.name,
          name: t.name,
          description: t.description,
          status: 'TOOL',
          skill_type: 'tool'
        }))
      : [])
  ];

  const handleSelectItem = async (item: any) => {
    if (item.type === 'skill') {
      if (item.status !== 'ACTIVE') {
        try {
          await api.setSkillEnabled(item.id, true);
          setAvailableSkills((prev) =>
            prev.map((s) => (s.id === item.id ? { ...s, status: 'ACTIVE' } : s))
          );
        } catch (_) {}
      }
      setInput(`Use skill: ${item.name} - `);
    } else {
      setInput(`Use tool: ${item.name} `);
    }
    setShowQuickMenu(false);
    setQuickMenuSearch('');
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 50);
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const val = e.target.value;
    setInput(val);
    if (val.startsWith('/')) {
      setShowQuickMenu(true);
      setQuickMenuSearch(val.slice(1).trim());
      setSelectedIndex(0);
    } else if (showQuickMenu && !val.includes('/')) {
      setShowQuickMenu(false);
    }
  };

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!input.trim() || isLoading) return;
    const content = input;
    setInput('');
    setShowQuickMenu(false);
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
    onSendMessage(content, activeModel, selectedMode);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (showQuickMenu) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedIndex((i) => Math.min(i + 1, Math.max(0, combinedItems.length - 1)));
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedIndex((i) => Math.max(i - 1, 0));
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        if (combinedItems[selectedIndex]) {
          e.preventDefault();
          handleSelectItem(combinedItems[selectedIndex]);
          return;
        }
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        setShowQuickMenu(false);
        return;
      }
    }

    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const copyToClipboard = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  type FeedbackEntry = {
    verdict?: 'correct' | 'wrong';
    openCorrection?: boolean;
    note?: string;
    loading?: boolean;
    correctedResponse?: string;
    teacherModel?: string;
    dpoRecorded?: boolean;
    compiledSkillId?: string;
    trainingStatus?: string;
    trainingJobId?: string;
    toolsUsedCount?: number;
    error?: string;
  };
  const [feedbackMap, setFeedbackMap] = useState<Record<string, FeedbackEntry>>({});

  const getPrecedingPrompt = (msgId: string): string => {
    const idx = messages.findIndex((m) => m.id === msgId);
    for (let i = idx - 1; i >= 0; i--) {
      if (messages[i].role === 'user') return messages[i].content;
    }
    return '';
  };

  const handleMarkCorrect = async (msg: ChatMessage) => {
    setFeedbackMap((prev) => ({ ...prev, [msg.id]: { ...prev[msg.id], loading: true, error: undefined } }));
    try {
      await api.submitResponseFeedback({
        prompt: getPrecedingPrompt(msg.id) || 'User query',
        model_response: msg.content,
        model_id: msg.model || activeModel,
        verdict: 'correct',
      });
      setFeedbackMap((prev) => ({
        ...prev,
        [msg.id]: { verdict: 'correct', loading: false, openCorrection: false },
      }));
    } catch (err: any) {
      setFeedbackMap((prev) => ({
        ...prev,
        [msg.id]: { ...prev[msg.id], loading: false, error: err?.message || 'Failed to save feedback.' },
      }));
    }
  };

  const handleSubmitWrongCorrection = async (msg: ChatMessage, askTeacher: boolean) => {
    const entry = feedbackMap[msg.id] || {};
    const userNote = (entry.note || '').trim();
    if (!askTeacher && !userNote) {
      setFeedbackMap((prev) => ({
        ...prev,
        [msg.id]: { ...entry, error: 'Enter the correct answer or click "Ask Teacher to Fix".' },
      }));
      return;
    }
    setFeedbackMap((prev) => ({ ...prev, [msg.id]: { ...entry, loading: true, error: undefined } }));
    try {
      const res = await api.submitResponseFeedback({
        prompt: getPrecedingPrompt(msg.id) || 'User query',
        model_response: msg.content,
        model_id: msg.model || activeModel,
        verdict: 'wrong',
        corrected_response: askTeacher ? undefined : userNote,
        ask_teacher: askTeacher,
        execute_with_teacher: askTeacher,
        auto_train: true,
        teacher_model: teacherModel,
        feedback_note: askTeacher ? (userNote || undefined) : 'User provided corrected answer',
      });
      setFeedbackMap((prev) => ({
        ...prev,
        [msg.id]: {
          ...prev[msg.id],
          verdict: 'wrong',
          loading: false,
          openCorrection: false,
          correctedResponse: res?.corrected_response || undefined,
          teacherModel: res?.teacher_model || (askTeacher ? teacherModel : 'User Correction'),
          dpoRecorded: Boolean(res?.dpo_recorded),
          compiledSkillId: res?.compiled_skill_id || undefined,
          trainingStatus: res?.training_status || undefined,
          trainingJobId: res?.training_job_id || undefined,
          toolsUsedCount: Array.isArray(res?.tools_used) ? res.tools_used.length : 0,
          error: res?.teacher_error || undefined,
        },
      }));
    } catch (err: any) {
      setFeedbackMap((prev) => ({
        ...prev,
        [msg.id]: { ...prev[msg.id], loading: false, error: err?.message || 'Correction failed.' },
      }));
    }
  };

  const toggleToolExpanded = (toolKey: string) => {
    setExpandedTools((prev) => ({ ...prev, [toolKey]: !prev[toolKey] }));
  };

  const startRename = (conv: ChatConversation, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    setEditingId(conv.id);
    setEditTitle(conv.title);
  };

  const saveRename = (convId: string) => {
    if (editTitle.trim() && onRenameConversation) {
      onRenameConversation(convId, editTitle.trim());
    }
    setEditingId(null);
  };

  const activeConv = conversations.find((c) => c.id === activeConversationId);

  const filteredConversations = conversations.filter((c) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    if (c.title.toLowerCase().includes(q)) return true;
    return c.messages.some((m) => m.content.toLowerCase().includes(q));
  });

  const handleApproveAction = async (taskId: string, approvalId: string) => {
    setActionLoading((prev) => ({ ...prev, [taskId]: true }));
    try {
      let targetApprId = approvalId;
      if (!targetApprId || targetApprId === 'pending_initial') {
        const taskData = await api.getTask(taskId);
        if (taskData?.pending_approvals?.[0]?.id) {
          targetApprId = taskData.pending_approvals[0].id;
        } else if (taskData?.status === 'COMPLETED' || taskData?.status === 'FAILED') {
          onTaskUpdate?.(taskId, taskData);
          return;
        }
      }
      if (onRespondApproval) {
        await onRespondApproval(taskId, targetApprId, true);
      }
      const refreshed = await api.getTask(taskId);
      if (refreshed) {
        onTaskUpdate?.(taskId, refreshed);
      }
    } catch (err) {
      console.error('Approval failed:', err);
      try {
        const fallback = await api.getTask(taskId);
        if (fallback) onTaskUpdate?.(taskId, fallback);
      } catch (_) {}
    } finally {
      setActionLoading((prev) => ({ ...prev, [taskId]: false }));
    }
  };

  const handleRejectAction = async (taskId: string, approvalId: string) => {
    setActionLoading((prev) => ({ ...prev, [taskId]: true }));
    try {
      let targetApprId = approvalId;
      if (!targetApprId || targetApprId === 'pending_initial') {
        const taskData = await api.getTask(taskId);
        if (taskData?.pending_approvals?.[0]?.id) {
          targetApprId = taskData.pending_approvals[0].id;
        } else if (taskData?.status === 'COMPLETED' || taskData?.status === 'FAILED') {
          onTaskUpdate?.(taskId, taskData);
          return;
        }
      }
      if (onRespondApproval) {
        await onRespondApproval(taskId, targetApprId, false);
      }
      const refreshed = await api.getTask(taskId);
      if (refreshed) {
        onTaskUpdate?.(taskId, refreshed);
      }
    } catch (err) {
      console.error('Rejection failed:', err);
    } finally {
      setActionLoading((prev) => ({ ...prev, [taskId]: false }));
    }
  };

  // Find all active pending approvals across all conversation messages
  const allActiveApprovals: Array<{
    taskId: string;
    approvalId: string;
    description: string;
    toolName: string;
    command?: string;
    tier?: string;
  }> = [];

  messages.forEach((msg) => {
    const effectiveTaskId = msg.taskId || msg.content.match(/task_[a-f0-9]{12}/)?.[0];
    const isCompletedOrFailed = msg.taskStatus === 'COMPLETED' || msg.taskStatus === 'FAILED';
    if (!effectiveTaskId || isCompletedOrFailed) return;

    const isWaiting =
      msg.taskStatus === 'WAITING_FOR_APPROVAL' ||
      msg.content.includes('Task Suspended - User Approval Required') ||
      msg.content.includes('Action requiring authorization:');

    if (isWaiting) {
      const approvals =
        msg.pendingApprovals && msg.pendingApprovals.length > 0
          ? msg.pendingApprovals
          : taskApprovals[effectiveTaskId];

      if (approvals && approvals.length > 0) {
        approvals.forEach((a: any) => {
          const toolName =
            a.tool_invocation?.tool_name ||
            a.tool_name ||
            a.description?.match(/Action '([^']+)'/)?.[1] ||
            'System Action';
          const command =
            a.tool_invocation?.arguments?.command ||
            a.arguments?.command ||
            a.description?.match(/'command':\s*'([^']+)'/)?.[1];
          allActiveApprovals.push({
            taskId: effectiveTaskId,
            approvalId: a.id,
            description: a.description || `Execute ${toolName}`,
            toolName,
            command,
            tier: a.permission_tier || 'SENSITIVE'
          });
        });
      } else if (msg.taskStatus === 'WAITING_FOR_APPROVAL') {
        const cmdMatch = msg.content.match(/'command':\s*'([^']+)'/)?.[1];
        allActiveApprovals.push({
          taskId: effectiveTaskId,
          approvalId: 'pending_initial',
          description: `Action requires authorization: ${cmdMatch || 'External tool command'}`,
          toolName: 'run_command',
          command: cmdMatch,
          tier: 'SENSITIVE'
        });
      }
    }
  });

  return (
    <div className="h-full flex overflow-hidden bg-[var(--bg-main)] relative">
      {/* Mobile Backdrop for Conversation History */}
      {isDrawerOpen && (
        <div
          className="fixed inset-0 bg-black/50 backdrop-blur-sm z-30 md:hidden animate-in fade-in duration-150"
          onClick={() => setIsDrawerOpen(false)}
        />
      )}

      {/* Collapsible Conversation History Drawer */}
      {isDrawerOpen && (
        <aside className="w-64 fixed md:relative inset-y-0 left-0 z-40 md:z-auto border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] flex flex-col shrink-0 select-none shadow-xl md:shadow-none animate-in slide-in-from-left duration-200">
          {/* Top Header: New Chat Button */}
          <div className="p-3 border-b border-[var(--border-subtle)] space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Conversations
              </span>
              <button
                onClick={() => setIsDrawerOpen(false)}
                className="text-[var(--text-muted)] hover:text-[var(--text-primary)] p-1 rounded-[var(--radius-xs)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
                title="Collapse history"
              >
                <PanelLeftClose size={14} />
              </button>
            </div>

            <Button
              variant="primary"
              size="sm"
              className="w-full justify-center gap-1.5 font-medium text-[12px] shadow-xs"
              icon={<Plus size={14} />}
              onClick={() => {
                onNewConversation?.();
                if (typeof window !== 'undefined' && window.innerWidth < 768) {
                  setIsDrawerOpen(false);
                }
              }}
            >
              New Chat
            </Button>
          </div>

          {/* Search bar */}
          <div className="px-3 pt-2.5 pb-2">
            <div className="relative">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search chats..."
                className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] py-1.5 px-2.5 pl-7 pr-7 text-[11px] text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none focus:border-[var(--accent-primary)] transition-colors"
              />
              <Search size={12} className="absolute left-2.5 top-2.5 text-[var(--text-muted)]" />
              {searchQuery && (
                <button
                  onClick={() => setSearchQuery('')}
                  className="absolute right-2 top-2 text-[var(--text-muted)] hover:text-[var(--text-primary)] p-0.5"
                >
                  <X size={11} />
                </button>
              )}
            </div>
          </div>

          {/* Conversations List */}
          <div className="flex-1 overflow-y-auto px-2 py-1 space-y-1">
            {filteredConversations.length === 0 ? (
              <div className="py-8 text-center text-[12px] text-[var(--text-muted)]">
                {searchQuery ? 'No matching chats found' : 'No saved conversations'}
              </div>
            ) : (
              filteredConversations.map((conv) => {
                const isActive = conv.id === activeConversationId;
                const isEditing = editingId === conv.id;

                return (
                  <div
                    key={conv.id}
                    onClick={() => {
                      onSelectConversation?.(conv.id);
                      if (typeof window !== 'undefined' && window.innerWidth < 768) {
                        setIsDrawerOpen(false);
                      }
                    }}
                    className={`group relative rounded-lg px-2.5 py-2 text-[12px] cursor-pointer transition-all border ${
                      isActive
                        ? 'bg-[var(--bg-active)] border-[var(--border-subtle)] text-[var(--text-on-active)] shadow-xs font-medium'
                        : 'border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
                    }`}
                  >
                    {isEditing ? (
                      <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                        <input
                          ref={editInputRef}
                          type="text"
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') saveRename(conv.id);
                            if (e.key === 'Escape') setEditingId(null);
                          }}
                          className="flex-1 bg-[var(--bg-main)] border border-[var(--accent-primary)] rounded-[var(--radius-xs)] px-1.5 py-0.5 text-[11px] text-[var(--text-primary)] outline-none font-medium"
                        />
                        <button
                          onClick={() => saveRename(conv.id)}
                          className="p-1 rounded-[var(--radius-xs)] text-[var(--status-success)] hover:bg-[var(--bg-hover)]"
                          title="Save title"
                        >
                          <Check size={12} />
                        </button>
                        <button
                          onClick={() => setEditingId(null)}
                          className="p-1 rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:bg-[var(--bg-hover)]"
                          title="Cancel"
                        >
                          <X size={12} />
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-start gap-2 min-w-0 flex-1">
                          <MessageSquare
                            size={13}
                            className={`shrink-0 mt-0.5 ${
                              isActive ? 'text-[var(--accent-primary)]' : 'text-[var(--text-muted)]'
                            }`}
                          />
                          <div className="min-w-0 flex-1">
                            <div className="font-medium truncate text-[12px] leading-snug">
                              {conv.title}
                            </div>
                            <div className="flex items-center gap-1.5 text-[10px] text-[var(--text-muted)] mt-0.5 font-mono">
                              <span>{conv.messages.length} msgs</span>
                              <span>•</span>
                              <span>{formatRelativeTime(conv.updatedAt)}</span>
                            </div>
                          </div>
                        </div>

                        {/* Action Buttons on Hover */}
                        <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
                          <button
                            onClick={(e) => startRename(conv, e)}
                            className="p-1 rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
                            title="Rename chat"
                          >
                            <Pencil size={11} />
                          </button>
                          {conversations.length > 1 && (
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                onDeleteConversation?.(conv.id);
                              }}
                              className="p-1 rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:text-[var(--status-error)] hover:bg-[var(--bg-hover)]"
                              title="Delete chat"
                            >
                              <Trash2 size={11} />
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </aside>
      )}

      {/* Main Chat Conversation Screen */}
      <div className="flex-1 flex flex-col min-w-0 bg-[var(--bg-main)]">
        {/* Top Action Header */}
        <div className="h-10 px-4 sm:px-6 border-b border-[var(--border-subtle)] flex items-center justify-between text-[12px] bg-[var(--bg-main)] shrink-0">
          <div className="flex items-center gap-2 text-[var(--text-secondary)] min-w-0">
            {!isDrawerOpen && (
              <button
                onClick={() => setIsDrawerOpen(true)}
                className="text-[var(--text-muted)] hover:text-[var(--text-primary)] p-1 rounded-[var(--radius-xs)] hover:bg-[var(--bg-hover)] transition-colors mr-1"
                title="Open chat history (Ctrl+N)"
              >
                <PanelLeft size={14} />
              </button>
            )}

            <span className="font-medium text-[var(--text-primary)] truncate max-w-[240px] sm:max-w-md">
              {activeConv?.title || 'Syntha Conversation'}
            </span>
            <span>•</span>
            <span className="text-[var(--text-muted)] shrink-0">{messages.length} messages</span>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {/* Toggle Syntha Browser Panel Button */}
            <Button
              variant={isBrowserOpen ? "secondary" : "ghost"}
              size="xs"
              icon={
                <Globe 
                  size={12} 
                  className={browserRunning ? "text-emerald-400" : isBrowserOpen ? "text-[var(--accent-primary)]" : ""} 
                />
              }
              onClick={() => setIsBrowserOpen(!isBrowserOpen)}
              title={isBrowserOpen ? "Collapse Syntha Browser Panel (Ctrl+B)" : "Open Syntha Browser Panel (Ctrl+B)"}
              className="relative"
            >
              <span className="hidden xs:inline">Browser</span>
              {browserRunning && (
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse ml-0.5" />
              )}
            </Button>

            {onNewConversation && (
              <Button
                variant="ghost"
                size="xs"
                icon={<Plus size={12} />}
                onClick={onNewConversation}
                title="Start a new chat (Ctrl+N)"
              >
                New
              </Button>
            )}

            <Button
              variant="ghost"
              size="xs"
              icon={<Trash2 size={12} />}
              onClick={onClearHistory}
              title="Clear Current Chat History"
            >
              Clear
            </Button>
          </div>
        </div>

        {/* Messages Scroll Area */}
        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="max-w-[1160px] mx-auto space-y-6">
            {messages.length === 0 ? (
              <div className="py-24 text-center space-y-4">
                <div className="w-12 h-12 rounded-2xl bg-[var(--bg-surface)] border border-[var(--border-subtle)] mx-auto flex items-center justify-center text-[var(--text-muted)] shadow-xs">
                  <Terminal size={22} strokeWidth={1.5} />
                </div>
                <h2 className="text-[22px] font-medium text-[var(--text-primary)] tracking-tight">
                  What should we build in <span className="underline decoration-[var(--border-strong)] decoration-2 underline-offset-8 font-semibold">{activeConv?.title && activeConv.title !== 'New Conversation' ? activeConv.title : 'Syntha'}</span>?
                </h2>
                <div className="flex flex-wrap items-center justify-center gap-2 pt-3 max-w-lg mx-auto">
                  <button
                    onClick={() => setInput('Check current hardware and model routing strategy')}
                    className="px-3 py-1.5 rounded-full bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-all cursor-pointer"
                  >
                    Check hardware capabilities
                  </button>
                  <button
                    onClick={() => setInput('Explain Nullpk 0-refusal local model architecture')}
                    className="px-3 py-1.5 rounded-full bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-all cursor-pointer"
                  >
                    Explain Nullpk architecture
                  </button>
                  <button
                    onClick={() => setInput('Inspect active agent tools and permissions')}
                    className="px-3 py-1.5 rounded-full bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] text-[12px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-all cursor-pointer"
                  >
                    Inspect agent tools
                  </button>
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex text-[14.5px] ${
                    msg.role === 'user' ? 'justify-end' : 'justify-start'
                  }`}
                >
                  <div
                    className={`group relative transition-all ${
                      msg.role === 'user'
                        ? 'max-w-[78%] rounded-2xl bg-[var(--bg-surface-elevated)] px-4 py-2.5 text-[var(--text-primary)]'
                        : 'w-full text-[var(--text-primary)] py-1'
                    }`}
                  >
                    {/* Live Agent Task Execution & Control Card */}
                    {msg.role !== 'user' && (msg.taskId || (msg.steps && msg.steps.length > 0)) && (
                      <div className="mb-3 border border-[var(--border-subtle)] rounded-[var(--radius-md)] bg-[var(--bg-surface)] overflow-hidden shadow-xs">
                        <div className="px-3 py-2 bg-[var(--bg-main)] border-b border-[var(--border-subtle)] flex items-center justify-between text-[11px]">
                          <div className="flex items-center gap-2">
                            <Activity size={13} className="text-[var(--accent-primary)] animate-pulse" />
                            <span className="font-mono font-semibold text-[var(--text-primary)]">
                              Autonomous Agent Task
                            </span>
                            {msg.taskId && (
                              <span className="font-mono text-[10px] text-[var(--text-muted)] bg-[var(--bg-surface)] px-1.5 py-0.5 rounded border border-[var(--border-subtle)]">
                                {msg.taskId}
                              </span>
                            )}
                          </div>

                          <div className="flex items-center gap-2">
                            {msg.taskStatus && (
                              <Badge
                                variant={
                                  msg.taskStatus === 'COMPLETED' ? 'success' :
                                  msg.taskStatus === 'RUNNING' || msg.taskStatus === 'EXECUTING_TOOL' ? 'accent' :
                                  msg.taskStatus === 'WAITING_FOR_APPROVAL' ? 'warning' :
                                  msg.taskStatus === 'PAUSED' ? 'warning' : 'error'
                                }
                                size="sm"
                              >
                                {msg.taskStatus}
                              </Badge>
                            )}

                            {/* Task Lifecycle Action Controls */}
                            {msg.taskId && (
                              <div className="flex items-center gap-1 ml-1">
                                {msg.taskStatus === 'RUNNING' && onPauseTask && (
                                  <button
                                    onClick={() => onPauseTask(msg.taskId!)}
                                    className="p-1 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
                                    title="Pause agent task"
                                  >
                                    <Pause size={12} />
                                  </button>
                                )}
                                {msg.taskStatus === 'PAUSED' && onResumeTask && (
                                  <button
                                    onClick={() => onResumeTask(msg.taskId!)}
                                    className="p-1 rounded text-[var(--status-success)] hover:bg-[var(--bg-hover)]"
                                    title="Resume agent task"
                                  >
                                    <Play size={12} />
                                  </button>
                                )}
                                {(msg.taskStatus === 'RUNNING' || msg.taskStatus === 'PAUSED') && onCancelTask && (
                                  <button
                                    onClick={() => onCancelTask(msg.taskId!)}
                                    className="p-1 rounded text-[var(--status-error)] hover:bg-[var(--bg-hover)]"
                                    title="Cancel agent task"
                                  >
                                    <XCircle size={12} />
                                  </button>
                                )}
                              </div>
                            )}
                          </div>
                        </div>

                        {/* Task Execution Steps */}
                        {msg.steps && msg.steps.length > 0 && (
                          <div className="p-2 space-y-1 bg-[var(--bg-surface)] text-[11px] font-mono">
                            {msg.steps.map((st, sIdx) => {
                              const isCompleted = st.status === 'COMPLETED';
                              const isRunning = st.status === 'RUNNING';
                              const isWaiting = st.status === 'WAITING_APPROVAL';
                              const isFailed = st.status === 'FAILED';
                              return (
                                <div
                                  key={st.id || sIdx}
                                  className="flex items-center justify-between px-2 py-1 rounded bg-[var(--bg-main)] border border-[var(--border-subtle)]"
                                >
                                  <div className="flex items-center gap-2 truncate">
                                    {isCompleted ? (
                                      <CheckCircle2 size={13} className="text-[var(--status-success)] shrink-0" />
                                    ) : isRunning ? (
                                      <RefreshCw size={13} className="animate-spin text-[var(--accent-primary)] shrink-0" />
                                    ) : isWaiting ? (
                                      <ShieldAlert size={13} className="text-[var(--status-warning)] shrink-0" />
                                    ) : isFailed ? (
                                      <AlertCircle size={13} className="text-[var(--status-error)] shrink-0" />
                                    ) : (
                                      <span className="w-3 h-3 rounded-full border border-[var(--border-subtle)] shrink-0 inline-block" />
                                    )}
                                    <span className="font-medium text-[var(--text-primary)] truncate">
                                      {st.name}
                                    </span>
                                  </div>
                                  <span className="text-[10px] text-[var(--text-muted)] uppercase shrink-0 ml-2">
                                    {st.status}
                                  </span>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Modern Tool Execution Authorization Card (ChatGPT / Claude / Cursor style) */}
                    {(() => {
                      const effectiveTaskId = msg.taskId || msg.content.match(/task_[a-f0-9]{12}/)?.[0];
                      const isCompleted = msg.taskStatus === 'COMPLETED';
                      const isFailed = msg.taskStatus === 'FAILED';
                      const isRunning = msg.taskStatus === 'RUNNING';

                      if (isCompleted) {
                        return (
                          <div className="my-3 px-3.5 py-2.5 rounded-[var(--radius-md)] border border-emerald-500/40 bg-emerald-950/20 text-emerald-300 text-[12px] flex items-center justify-between shadow-sm animate-fadeIn">
                            <div className="flex items-center gap-2.5">
                              <div className="w-5 h-5 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center shrink-0">
                                <Check size={12} />
                              </div>
                              <span className="font-medium">Action Authorized & Task Successfully Completed</span>
                            </div>
                            <span className="text-[10px] font-mono text-emerald-400/80 uppercase">VERIFIED</span>
                          </div>
                        );
                      }

                      if (isRunning) {
                        return (
                          <div className="my-3 px-3.5 py-2.5 rounded-[var(--radius-md)] border border-blue-500/40 bg-blue-950/20 text-blue-300 text-[12px] flex items-center gap-2.5 shadow-sm animate-fadeIn">
                            <RefreshCw size={13} className="animate-spin text-blue-400 shrink-0" />
                            <span className="font-medium">Action Authorized — Autonomous Agent Executing Remaining Steps...</span>
                          </div>
                        );
                      }

                      if (isFailed) {
                        return (
                          <div className="my-3 px-3.5 py-2.5 rounded-[var(--radius-md)] border border-rose-500/40 bg-rose-950/20 text-rose-300 text-[12px] flex items-center justify-between shadow-sm animate-fadeIn">
                            <div className="flex items-center gap-2.5">
                              <div className="w-5 h-5 rounded-full bg-rose-500/20 text-rose-400 flex items-center justify-center shrink-0">
                                <AlertCircle size={12} />
                              </div>
                              <span className="font-medium">Action Authorization Processed — Step Failed</span>
                            </div>
                            <span className="text-[10px] font-mono text-rose-400/80 uppercase">FAILED</span>
                          </div>
                        );
                      }

                      const isSuspended =
                        !isCompleted &&
                        !isFailed &&
                        (msg.taskStatus === 'WAITING_FOR_APPROVAL' ||
                         msg.content.includes('Task Suspended - User Approval Required') ||
                         msg.content.includes('Action requiring authorization:'));

                      if (!effectiveTaskId || !isSuspended) return null;

                      const approvals =
                        msg.pendingApprovals && msg.pendingApprovals.length > 0
                          ? msg.pendingApprovals
                          : taskApprovals[effectiveTaskId];

                      const cmdMatch = msg.content.match(/'command':\s*'([^']+)'/)?.[1];
                      const toolName = approvals?.[0]?.tool_invocation?.tool_name || 'run_command';
                      const command = approvals?.[0]?.tool_invocation?.arguments?.command || cmdMatch;
                      const apprId = approvals?.[0]?.id || 'pending_initial';
                      const tier = approvals?.[0]?.permission_tier || 'SENSITIVE';
                      const isLoadingAction = !!actionLoading[effectiveTaskId];

                      return (
                        <div className="my-3 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4 animate-fadeIn">
                          {/* Card Header */}
                          <div className="flex items-center justify-between pb-3 border-b border-amber-500/20">
                            <div className="flex items-center gap-2.5">
                              <div className="w-7 h-7 rounded-md bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-400 shrink-0">
                                <ShieldAlert size={16} />
                              </div>
                              <div>
                                <div className="font-semibold text-[13px] text-amber-300">
                                  Action Authorization Required
                                </div>
                                <div className="text-[11px] text-[var(--text-muted)]">
                                  Autonomous task <span className="font-mono text-amber-200/90">{effectiveTaskId}</span> is paused awaiting your permission
                                </div>
                              </div>
                            </div>
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold uppercase bg-amber-500/25 text-amber-300 border border-amber-500/40">
                              {tier}
                            </span>
                          </div>

                          {/* Action Details */}
                          <div className="mt-3.5 space-y-2.5">
                            <div className="flex items-center gap-2 text-[12px] text-[var(--text-secondary)]">
                              <Terminal size={14} className="text-amber-400 shrink-0" />
                              <span>Syntha wants to run tool:</span>
                              <span className="font-mono font-semibold text-[var(--text-primary)] bg-[var(--bg-main)] px-2 py-0.5 rounded border border-[var(--border-subtle)] text-[11px]">
                                {toolName}
                              </span>
                            </div>

                            {command ? (
                              <div className="p-3 rounded-md bg-[var(--bg-main)] border border-[var(--border-subtle)] font-mono text-[12px] text-[var(--text-primary)] overflow-x-auto select-all leading-relaxed">
                                <code className="block">{command}</code>
                              </div>
                            ) : (
                              <div className="p-3 rounded-md bg-[var(--bg-main)] border border-[var(--border-subtle)] text-[12px] font-mono text-[var(--text-primary)]">
                                {approvals?.[0]?.description || 'Action requiring user authorization'}
                              </div>
                            )}
                          </div>

                          {/* Action Buttons */}
                          <div className="mt-4 flex items-center gap-3 pt-3 border-t border-amber-500/20">
                            <Button
                              variant="primary"
                              size="sm"
                              disabled={isLoadingAction}
                              onClick={() => handleApproveAction(effectiveTaskId, apprId)}
                              icon={isLoadingAction ? <RefreshCw size={14} className="animate-spin" /> : <Check size={14} />}
                              className="bg-emerald-600 hover:bg-emerald-500 text-white font-semibold px-4 py-2 shadow-sm transition-all text-[12px]"
                            >
                              {isLoadingAction ? 'Authorizing & Executing...' : 'Approve & Run'}
                            </Button>
                            <Button
                              variant="danger"
                              size="sm"
                              disabled={isLoadingAction}
                              onClick={() => handleRejectAction(effectiveTaskId, apprId)}
                              icon={<X size={14} />}
                              className="px-4 py-2 text-[12px]"
                            >
                              Deny Action
                            </Button>
                          </div>
                        </div>
                      );
                    })()}

                    {/* Compact, Quiet Collapsible Tool Rows (Antigravity style) */}
                    {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                      <div className="mb-3 space-y-1">
                        {msg.toolsUsed.map((tool, tIdx) => {
                          const key = `${msg.id}-tool-${tIdx}`;
                          const isExpanded = !!expandedTools[key];
                          const ok = tool.success !== false;
                          return (
                            <div
                              key={key}
                              className="rounded-lg text-[12px] overflow-hidden"
                            >
                              <button
                                type="button"
                                onClick={() => toggleToolExpanded(key)}
                                className="inline-flex items-center gap-2 px-2 py-1 rounded-md text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer select-none"
                              >
                                <span
                                  className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                                    ok ? 'bg-[var(--status-success)]' : 'bg-[var(--status-error)]'
                                  }`}
                                />
                                <span className="font-mono text-[12px]">{tool.name}</span>
                                {tool.duration_ms !== undefined && (
                                  <span className="text-[11px] text-[var(--text-muted)] font-mono">
                                    · {tool.duration_ms}ms
                                  </span>
                                )}
                                {isExpanded ? (
                                  <ChevronDown size={12} className="text-[var(--text-muted)]" />
                                ) : (
                                  <ChevronRight size={12} className="text-[var(--text-muted)]" />
                                )}
                              </button>

                              {isExpanded && (
                                <div className="mt-1 ml-2 p-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] space-y-2 font-mono text-[11px]">
                                  {tool.args && (
                                    <div>
                                      <div className="text-[var(--text-muted)] text-[10px] uppercase tracking-wider mb-1">
                                        Arguments
                                      </div>
                                      <pre className="p-2 rounded bg-[var(--bg-main)] overflow-x-auto text-[var(--text-primary)]">
                                        {JSON.stringify(tool.args, null, 2)}
                                      </pre>
                                    </div>
                                  )}
                                  {tool.output && (
                                    <div>
                                      <div className="text-[var(--text-muted)] text-[10px] uppercase tracking-wider mb-1">
                                        Output
                                      </div>
                                      <pre className="p-2 rounded bg-[var(--bg-main)] overflow-x-auto text-[var(--text-secondary)] whitespace-pre-wrap max-h-48">
                                        {tool.output}
                                      </pre>
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {/* Message Text Content */}
                    {msg.role === 'user' ? (
                      <div className="whitespace-pre-wrap leading-relaxed text-[13px] sm:text-[14px]">
                        {msg.content}
                      </div>
                    ) : (
                      <MarkdownMessage
                        content={msg.content}
                        onNavigateBrowser={handleNavigateBrowser}
                      />
                    )}

                    {/* Whisper-Quiet Metadata Footer (Antigravity style) */}
                    {msg.role !== 'user' && (
                      <div className="flex items-center justify-between gap-2 mt-2.5 text-[11px] text-[var(--text-muted)]">
                        <div className="flex items-center gap-2">
                          {msg.model && (
                            <span className="text-[11px] text-[var(--text-muted)]">
                              {msg.model.replace(' (Native GPU Engine)', '')}
                            </span>
                          )}
                          {msg.timestamp && (
                            <span>
                              · {new Date(msg.timestamp).toLocaleTimeString([], {
                                hour: '2-digit',
                                minute: '2-digit'
                              })}
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-1.5">

                        <button
                          onClick={() => copyToClipboard(msg.id, msg.content)}
                          className="opacity-0 group-hover:opacity-100 transition-opacity text-[var(--text-muted)] hover:text-[var(--text-primary)] p-0.5"
                          title="Copy text"
                        >
                          {copiedId === msg.id ? <Check size={11} className="text-[var(--status-success)]" /> : <Copy size={11} />}
                        </button>

                        {msg.role === 'assistant' && (
                          <div className="flex items-center gap-1 ml-0.5">
                            <button
                              onClick={() => handleMarkCorrect(msg)}
                              disabled={Boolean(feedbackMap[msg.id]?.loading)}
                              className={`p-0.5 rounded transition-colors cursor-pointer ${
                                feedbackMap[msg.id]?.verdict === 'correct'
                                  ? 'text-[var(--status-success)]'
                                  : 'opacity-0 group-hover:opacity-100 text-[var(--text-muted)] hover:text-[var(--status-success)]'
                              }`}
                              title="Mark answer as Right (save to Forge for Nullpk)"
                            >
                              <ThumbsUp size={11} />
                            </button>
                            <button
                              onClick={() =>
                                setFeedbackMap((prev) => ({
                                  ...prev,
                                  [msg.id]: {
                                    ...prev[msg.id],
                                    openCorrection: !prev[msg.id]?.openCorrection,
                                    error: undefined,
                                  },
                                }))
                              }
                              disabled={Boolean(feedbackMap[msg.id]?.loading)}
                              className={`p-0.5 rounded transition-colors cursor-pointer ${
                                feedbackMap[msg.id]?.verdict === 'wrong'
                                  ? 'text-[var(--status-error)]'
                                  : 'opacity-0 group-hover:opacity-100 text-[var(--text-muted)] hover:text-[var(--status-error)]'
                              }`}
                              title="Mark answer as Wrong (Ask Teacher or provide correction for Nullpk)"
                            >
                              <ThumbsDown size={11} />
                            </button>
                            {feedbackMap[msg.id]?.verdict === 'correct' && (
                              <span className="text-[10px] font-mono text-[var(--status-success)]">Verified</span>
                            )}
                            {feedbackMap[msg.id]?.dpoRecorded && (
                              <span className="text-[10px] font-mono text-[var(--accent-primary)]">Saved to Forge (DPO)</span>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                    )}

                    {msg.role === 'assistant' && feedbackMap[msg.id]?.openCorrection && (
                      <div className="mt-2 p-2.5 rounded-[var(--radius-md)] bg-[var(--bg-surface)] border border-[var(--border-strong)] space-y-2 text-[12px]">
                        <div className="flex items-center justify-between text-[11px] text-[var(--text-secondary)]">
                          <span className="font-medium flex items-center gap-1.5">
                            <GraduationCap size={13} className="text-[var(--accent-primary)]" />
                            Teach Nullpk: Flag Wrong Answer
                          </span>
                          <button
                            onClick={() =>
                              setFeedbackMap((prev) => ({
                                ...prev,
                                [msg.id]: { ...prev[msg.id], openCorrection: false },
                              }))
                            }
                            className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                          >
                            <X size={12} />
                          </button>
                        </div>
                        <textarea
                          rows={2}
                          value={feedbackMap[msg.id]?.note || ''}
                          onChange={(e) =>
                            setFeedbackMap((prev) => ({
                              ...prev,
                              [msg.id]: { ...prev[msg.id], note: e.target.value },
                            }))
                          }
                          placeholder="Optional note for Teacher (or paste the right answer directly to save without API cost)..."
                          className="w-full bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-2 text-[12px] text-[var(--text-primary)] outline-none focus:border-[var(--accent-primary)] resize-y"
                        />
                        {feedbackMap[msg.id]?.error && (
                          <div className="text-[11px] text-[var(--status-error)]">{feedbackMap[msg.id]?.error}</div>
                        )}
                        <div className="flex items-center gap-2 justify-end">
                          <Button
                            size="xs"
                            variant="secondary"
                            disabled={Boolean(feedbackMap[msg.id]?.loading)}
                            onClick={() => handleSubmitWrongCorrection(msg, false)}
                          >
                            Save My Correction
                          </Button>
                          <Button
                            size="xs"
                            variant="primary"
                            disabled={Boolean(feedbackMap[msg.id]?.loading)}
                            onClick={() => handleSubmitWrongCorrection(msg, true)}
                          >
                            {feedbackMap[msg.id]?.loading ? 'Teacher Executing & Training...' : `Ask Teacher to Perform & Train (${teacherModel})`}
                          </Button>
                        </div>
                      </div>
                    )}

                    {msg.role === 'assistant' && feedbackMap[msg.id]?.correctedResponse && (
                      <div className="mt-2 p-3 rounded-[var(--radius-md)] bg-[var(--accent-subtle)] border border-[var(--accent-border)] space-y-1.5 text-[12px]">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[var(--accent-primary)]">
                          <span className="flex items-center gap-1.5">
                            <GraduationCap size={13} />
                            Performed by {feedbackMap[msg.id]?.teacherModel}
                            {(feedbackMap[msg.id]?.toolsUsedCount || 0) > 0 && (
                              <span className="px-1.5 py-0.5 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[10px]">
                                {feedbackMap[msg.id]?.toolsUsedCount} tool(s) executed
                              </span>
                            )}
                          </span>
                          <span className="text-[10px] text-[var(--status-success)]">
                            {feedbackMap[msg.id]?.trainingStatus === 'queued'
                              ? `Memory + DPO + Training Queued (${feedbackMap[msg.id]?.trainingJobId})`
                              : feedbackMap[msg.id]?.compiledSkillId
                              ? `Memory + DPO + Skill Compiled (${feedbackMap[msg.id]?.compiledSkillId})`
                              : 'Memory + DPO + Trajectory Saved'}
                          </span>
                        </div>
                        <div className="text-[var(--text-primary)] whitespace-pre-wrap">
                          {feedbackMap[msg.id]?.correctedResponse}
                        </div>
                      </div>
                    )}

                    {msg.role === 'assistant' && !feedbackMap[msg.id]?.openCorrection && feedbackMap[msg.id]?.error && (
                      <div className="mt-1.5 text-[11px] text-[var(--status-error)]">
                        {feedbackMap[msg.id]?.error}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}

            {/* Minimalist Live Progress Indicator */}
            {isLoading && (
              <div className="flex items-center gap-2.5 text-[13px] text-[var(--text-muted)] py-2 animate-fadeIn">
                <RefreshCw size={13} className="animate-spin text-[var(--text-secondary)] shrink-0" />
                <span className="text-[var(--text-secondary)]">
                  {liveTaskActivity ? liveTaskActivity : 'Thinking...'}
                </span>
                <span className="text-[11px] font-mono text-[var(--text-muted)] tabular-nums">
                  {thinkingSeconds}s
                </span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Input Dock Area */}
        <div className="px-4 pb-4 pt-1 bg-[var(--bg-main)] shrink-0">
          {/* Pinned Action Authorization Bar (Claude / ChatGPT style) */}
          {allActiveApprovals.length > 0 && (
            <div className="max-w-[1160px] mx-auto mb-2.5 p-3.5 bg-[var(--bg-surface)] border border-[var(--border-strong)] rounded-[var(--radius-md)] flex items-center justify-between animate-fadeIn">
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 rounded-md bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-400 shrink-0">
                  <ShieldAlert size={18} className="animate-pulse" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-[12px] text-amber-200 font-semibold">
                      Tool Authorization Requested
                    </span>
                    <span className="text-[10px] font-mono uppercase bg-amber-500/30 text-amber-300 px-1.5 py-0.5 rounded border border-amber-500/40">
                      {allActiveApprovals[0].tier || 'SENSITIVE'}
                    </span>
                  </div>
                  <div className="text-[11px] font-mono text-emerald-300 truncate max-w-[420px] sm:max-w-[520px] mt-0.5">
                    {allActiveApprovals[0].command || allActiveApprovals[0].description}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <Button
                  variant="primary"
                  size="sm"
                  disabled={!!actionLoading[allActiveApprovals[0].taskId]}
                  onClick={() => handleApproveAction(allActiveApprovals[0].taskId, allActiveApprovals[0].approvalId)}
                  icon={actionLoading[allActiveApprovals[0].taskId] ? <RefreshCw size={13} className="animate-spin" /> : <Check size={13} />}
                  className="bg-emerald-600 hover:bg-emerald-500 text-white font-semibold shadow-sm text-[12px] px-3.5 py-1.5"
                >
                  {actionLoading[allActiveApprovals[0].taskId] ? 'Executing...' : 'Approve & Run'}
                </Button>
                <Button
                  variant="danger"
                  size="sm"
                  disabled={!!actionLoading[allActiveApprovals[0].taskId]}
                  onClick={() => handleRejectAction(allActiveApprovals[0].taskId, allActiveApprovals[0].approvalId)}
                  icon={<X size={13} />}
                  className="text-[12px] px-3 py-1.5"
                >
                  Deny
                </Button>
              </div>
            </div>
          )}

          <div
            className={`relative max-w-[1160px] mx-auto bg-[var(--bg-surface)] border rounded-xl p-3 transition-colors ${
              isVoiceActive
                ? 'border-red-500/60'
                : 'border-[var(--border-subtle)] focus-within:border-[var(--border-strong)]'
            }`}
          >
            {/* Quick Menu Popover for Skills & Plugins */}
            {showQuickMenu && (
              <div
                ref={quickMenuRef}
                className="absolute bottom-full mb-3 left-0 right-0 z-50 bg-[var(--bg-surface-elevated)] border border-[var(--border-strong)] rounded-2xl shadow-2xl p-3 max-h-80 flex flex-col gap-2.5 animate-in fade-in slide-in-from-bottom-2 duration-150 backdrop-blur-md"
              >
                <div className="flex items-center justify-between gap-2 pb-1 border-b border-[var(--border-subtle)]">
                  <div className="flex items-center gap-1.5 text-[12px] font-semibold text-[var(--text-primary)]">
                    <Sparkles size={14} className="text-[var(--accent-primary)]" />
                    <span>Skills & Plugins</span>
                    <span className="text-[10px] text-[var(--text-muted)] font-normal font-mono">(/ or +)</span>
                  </div>
                  <div className="flex items-center gap-1 bg-[var(--bg-surface)] p-0.5 rounded-lg border border-[var(--border-subtle)] text-[10px]">
                    {(['all', 'skills', 'tools'] as const).map((tab) => (
                      <button
                        key={tab}
                        type="button"
                        onClick={() => {
                          setQuickMenuFilter(tab);
                          setSelectedIndex(0);
                        }}
                        className={`px-2 py-0.5 rounded font-medium capitalize transition-colors cursor-pointer ${
                          quickMenuFilter === tab
                            ? 'bg-[var(--accent-primary)] text-[var(--text-inverse)]'
                            : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                        }`}
                      >
                        {tab === 'tools' ? 'Plugins' : tab}
                      </button>
                    ))}
                    <button
                      type="button"
                      onClick={() => setShowQuickMenu(false)}
                      className="p-1 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                      title="Close"
                    >
                      <X size={12} />
                    </button>
                  </div>
                </div>

                {/* Search filter input */}
                <div className="flex items-center gap-2 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-lg px-2.5 py-1 text-[11px]">
                  <Search size={12} className="text-[var(--text-muted)] shrink-0" />
                  <input
                    value={quickMenuSearch}
                    onChange={(e) => {
                      setQuickMenuSearch(e.target.value);
                      setSelectedIndex(0);
                    }}
                    placeholder="Search available skills or plugins..."
                    className="w-full bg-transparent outline-none text-[var(--text-primary)] placeholder-[var(--text-muted)]"
                    autoFocus
                  />
                  {quickMenuSearch && (
                    <button
                      type="button"
                      onClick={() => setQuickMenuSearch('')}
                      className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                    >
                      <X size={11} />
                    </button>
                  )}
                </div>

                {/* Items list */}
                <div className="overflow-y-auto max-h-52 space-y-1 pr-1 text-[12px] custom-scrollbar">
                  {combinedItems.length === 0 ? (
                    <div className="py-6 text-center text-[var(--text-muted)] text-[11px]">
                      No matching skills or plugins found.
                    </div>
                  ) : (
                    combinedItems.map((item, idx) => {
                      const isSelected = idx === selectedIndex;
                      return (
                        <div
                          key={`${item.type}-${item.id}`}
                          onClick={() => handleSelectItem(item)}
                          onMouseEnter={() => setSelectedIndex(idx)}
                          className={`p-2 rounded-lg cursor-pointer transition-all flex items-start justify-between gap-3 ${
                            isSelected
                              ? 'bg-[var(--accent-subtle)] border border-[var(--accent-border)] text-[var(--text-primary)]'
                              : 'hover:bg-[var(--bg-hover)] text-[var(--text-secondary)] border border-transparent'
                          }`}
                        >
                          <div className="flex items-start gap-2.5 min-w-0">
                            <div
                              className={`p-1.5 rounded-md mt-0.5 shrink-0 ${
                                item.type === 'skill'
                                  ? 'bg-amber-500/15 text-amber-400'
                                  : 'bg-cyan-500/15 text-cyan-400'
                              }`}
                            >
                              {item.type === 'skill' ? <Zap size={13} /> : <Wrench size={13} />}
                            </div>
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <span className="font-semibold text-[var(--text-primary)] truncate font-mono text-[12px]">
                                  {item.name}
                                </span>
                                <Badge
                                  variant={
                                    item.type === 'skill'
                                      ? item.status === 'ACTIVE'
                                        ? 'success'
                                        : 'neutral'
                                      : 'accent'
                                  }
                                  size="sm"
                                >
                                  {item.type === 'skill' ? item.status : 'PLUGIN'}
                                </Badge>
                              </div>
                              <p className="text-[11px] text-[var(--text-muted)] line-clamp-1 mt-0.5">
                                {item.description || 'No description provided.'}
                              </p>
                            </div>
                          </div>
                          <span className="text-[10px] text-[var(--text-muted)] shrink-0 font-mono mt-1">
                            {isSelected ? '↵ Select' : ''}
                          </span>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            )}

            {/* Top context badges row (matches screenshot top pills) */}
            <div className="flex items-center justify-between pb-2 px-1 text-[11px] text-[var(--text-secondary)]">
              <div className="flex items-center gap-2">
                <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[11px] font-medium text-[var(--text-primary)] shadow-xs">
                  <Folder size={12} className="text-[var(--text-muted)]" />
                  <span>Workspace</span>
                </div>
                <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[11px] font-medium text-[var(--text-primary)] shadow-xs">
                  <Terminal size={12} className="text-[var(--text-muted)]" />
                  <span>Local System</span>
                </div>
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  className="p-1 rounded-full text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
                  title="Context Settings"
                >
                  <Settings size={13} />
                </button>
              </div>
            </div>

            <textarea
              ref={textareaRef}
              value={input}
              onChange={handleInputChange}
              onKeyDown={handleKeyDown}
              placeholder={
                isVoiceActive
                  ? 'Listening... speak now (auto-finishes when you pause)'
                  : 'Do anything... (Type / or click + to choose skills or plugins)'
              }
              rows={2}
              className="w-full bg-transparent border-0 outline-none resize-none text-[14px] text-[var(--text-primary)] placeholder-[var(--text-muted)] px-1 py-1 max-h-48 leading-relaxed font-sans"
            />

            {/* Input Toolbar */}
            <div className="flex flex-wrap items-center justify-between pt-2.5 px-1 border-t border-[var(--border-subtle)] gap-2">
              <div className="flex flex-wrap items-center gap-2">
                {/* Plus / Attach */}
                <button
                  type="button"
                  onClick={() => {
                    setShowQuickMenu(!showQuickMenu);
                    setQuickMenuSearch('');
                    setSelectedIndex(0);
                  }}
                  className={`p-1.5 rounded-full transition-colors cursor-pointer ${
                    showQuickMenu
                      ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)]'
                      : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
                  }`}
                  title="Add skills or plugins (+ or /)"
                >
                  <Plus size={15} />
                </button>

                {/* Full access / Security pill (matches screenshot badge) */}
                <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[11px] text-[var(--text-muted)] font-medium">
                  <ShieldCheck size={12} className="text-emerald-500" />
                  <span>Full access</span>
                </div>

                {/* Mode Selector */}
                <div className="flex items-center gap-0.5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-full p-0.5 text-[10px]">
                  {(['AUTO', 'CHAT', 'AGENT'] as const).map((mode) => (
                    <button
                      key={mode}
                      onClick={() => setSelectedMode(mode)}
                      className={`px-2 py-0.5 rounded-full font-medium transition-all uppercase select-none cursor-pointer ${
                        selectedMode === mode
                          ? 'bg-[var(--bg-active)] text-[var(--text-on-active)] shadow-xs font-semibold'
                          : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                      }`}
                      title={
                        mode === 'AUTO'
                          ? 'Auto Mode: Automatically detects intent and launches continuous agent when actions are needed'
                          : mode === 'CHAT'
                          ? 'Chat Mode: Pure conversational replies with zero background tool execution'
                          : 'Agent Mode: Full continuous multi-step autonomous agent execution'
                      }
                    >
                      {mode}
                    </button>
                  ))}
                </div>

                {/* Teacher Mode Group */}
                {onToggleTeacherMode && (
                  <div className="flex items-center">
                    <button
                      type="button"
                      onClick={onToggleTeacherMode}
                      className={`flex items-center gap-1 px-2 py-1 ${isTeacherModeActive && onSelectTeacherModel ? 'rounded-l-full border-r-0' : 'rounded-full'} text-[11px] font-medium transition-colors border ${
                        isTeacherModeActive
                          ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)] border-[var(--accent-border)]'
                          : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-[var(--border-subtle)] hover:bg-[var(--bg-hover)]'
                      }`}
                      title="Teacher Distillation Mode"
                    >
                      <GraduationCap size={12} />
                      <span className="hidden xs:inline">Teacher</span>
                    </button>
                    {isTeacherModeActive && onSelectTeacherModel && (
                      <select
                        value={teacherModel}
                        onChange={(e) => onSelectTeacherModel(e.target.value)}
                        className="bg-[var(--accent-subtle)] border border-[var(--accent-border)] text-[10px] text-[var(--accent-primary)] font-mono rounded-r-full px-1.5 py-1 outline-none cursor-pointer"
                        title="Select Designated Teacher Model"
                      >
                        <option value="gemini-4-hydrogen">Gemini 4 Hydrogen</option>
                        <option value="gemini-4-neon">Gemini 4 Neon</option>
                        <option value="gemini-4-carbon">Gemini 4 Carbon</option>
                        <option value="gemini-3.8-flash">Gemini 3.8 Flash</option>
                        <option value="gemini-3.5-flash-lite">Gemini 3.5 Lite</option>
                        <option value="claude-sonnet-4-20250514">Claude Sonnet 4</option>
                        <option value="gpt-4o">GPT-4o</option>
                      </select>
                    )}
                  </div>
                )}
              </div>

              <div className="flex items-center gap-2 ml-auto">
                {/* Model Selector dropdown pill */}
                <div className="flex items-center gap-1 text-[11px] text-[var(--text-secondary)] bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-full px-2.5 py-1 hover:border-[var(--border-strong)] transition-colors">
                  <select
                    value={activeModel}
                    onChange={(e) => onSelectModel(e.target.value)}
                    className="bg-transparent text-[var(--text-primary)] font-medium outline-none cursor-pointer text-[11px] max-w-[130px] sm:max-w-none truncate"
                  >
                    {availableModels.map((m) => (
                      <option key={m} value={m} className="bg-[var(--bg-surface)] text-[var(--text-primary)]">
                        {m}
                      </option>
                    ))}
                  </select>
                  <ChevronDown size={11} className="text-[var(--text-muted)] pointer-events-none" />
                </div>

                {/* Live Voice Status Indicator (visible even when input has text) */}
                {isVoiceActive && (
                  <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-red-500/15 border border-red-500/35 text-[11px] font-medium text-red-400">
                    <span className="w-1.5 h-1.5 rounded-full bg-red-500 animate-ping" />
                    Listening
                  </span>
                )}
                {!isVoiceActive && isVoiceTranscribing && (
                  <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-[var(--bg-hover)] border border-[var(--border-subtle)] text-[11px] font-medium text-[var(--text-secondary)]">
                    <span className="w-1.5 h-1.5 rounded-full bg-[var(--text-primary)] animate-pulse" />
                    Transcribing...
                  </span>
                )}

                {/* Voice mic toggle */}
                <button
                  onClick={onToggleVoice}
                  className={`p-1.5 rounded-full text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer ${
                    isVoiceActive ? 'text-[var(--status-error)] bg-[var(--status-error-bg)]' : ''
                  }`}
                  title="Voice dictation"
                >
                  {isVoiceActive ? <Mic size={15} /> : <MicOff size={15} />}
                </button>

                {/* Action Button: Circular modern blue button as seen in screenshot */}
                {isLoading && onStopGeneration ? (
                  <button
                    onClick={onStopGeneration}
                    className="w-8 h-8 rounded-full bg-[var(--status-error)] hover:bg-red-600 text-white flex items-center justify-center shadow-md active:scale-95 transition-all cursor-pointer"
                    title="Stop generation"
                  >
                    <Square size={12} fill="currentColor" />
                  </button>
                ) : (
                  <button
                    onClick={() => handleSubmit()}
                    disabled={!input.trim()}
                    className="w-8 h-8 rounded-full bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--text-inverse)] disabled:opacity-40 disabled:pointer-events-none flex items-center justify-center active:scale-95 transition-all cursor-pointer"
                    title="Send message"
                  >
                    <Send size={13} className="ml-0.5" />
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="max-w-[1160px] mx-auto flex flex-col sm:flex-row items-start sm:items-center justify-between text-[10px] sm:text-[11px] text-[var(--text-muted)] pt-2 px-1 gap-1 sm:gap-0">
            <span className="truncate">Syntha • Zero-refusal local runtime</span>
            <span className="hidden sm:inline">Shift+Enter for newline • Ctrl+N for new chat</span>
          </div>
        </div>
      </div>

      {/* Right Side Panel: Syntha Browser (Collapsible & Resizable) */}
      {isBrowserOpen && (
        <aside
          style={{
            width: typeof window !== 'undefined' && window.innerWidth < 1024 ? '100%' : `${browserPanelWidth}px`
          }}
          className={`h-full border-l border-[var(--border-subtle)] bg-[var(--bg-app)] flex flex-col fixed inset-0 z-40 lg:relative lg:inset-auto lg:z-10 shadow-2xl lg:shadow-none shrink-0 ${
            isResizingBrowser ? 'select-none pointer-events-auto' : ''
          }`}
        >
          {/* Resize Handle on the left border of the panel (Desktop only) */}
          <div
            onMouseDown={handleStartResizeBrowser}
            className="hidden lg:flex absolute left-0 top-0 bottom-0 w-2 -ml-1 cursor-col-resize hover:bg-[var(--accent-primary)]/40 active:bg-[var(--accent-primary)] transition-colors z-30 group items-center justify-center"
            title="Drag to resize browser panel"
          >
            <div className="w-[2px] h-8 bg-[var(--border-subtle)] group-hover:bg-[var(--accent-primary)] rounded-full transition-colors" />
          </div>

          {/* Side Panel Header */}
          <div className="h-10 px-3 border-b border-[var(--border-subtle)] flex items-center justify-between text-[12px] bg-[var(--bg-card)] shrink-0 select-none">
            <div className="flex items-center gap-2 min-w-0">
              <span className={`w-2 h-2 rounded-full shrink-0 ${browserRunning ? 'bg-emerald-500 animate-pulse' : 'bg-[var(--text-muted)]'}`} />
              <span className="font-semibold text-[var(--text-primary)] truncate">Syntha Browser</span>
              <span className="text-[10px] font-medium text-[var(--text-muted)] bg-[var(--bg-subtle)] px-1.5 py-0.5 rounded border border-[var(--border-subtle)] shrink-0">
                {browserRunning ? 'Online' : 'Standby'}
              </span>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              {onOpenBrowserFullView && (
                <button
                  onClick={onOpenBrowserFullView}
                  className="p-1 rounded-[var(--radius-xs)] hover:bg-[var(--bg-hover)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors"
                  title="Expand to Fullscreen Browser View"
                >
                  <Maximize2 size={13} />
                </button>
              )}
              <button
                onClick={() => setIsBrowserOpen(false)}
                className="p-1 rounded-[var(--radius-xs)] hover:bg-[var(--bg-hover)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors"
                title="Collapse Browser Panel (Ctrl+B)"
              >
                <PanelRightClose size={14} />
              </button>
            </div>
          </div>

          {/* Embedded Syntha Browser Component */}
          <div className="flex-1 overflow-hidden flex flex-col min-h-0 bg-[var(--bg-app)]">
            <NexusBrowserView
              compact={browserPanelWidth < 680}
              onOpenFullView={onOpenBrowserFullView}
              onClosePanel={() => setIsBrowserOpen(false)}
            />
          </div>
        </aside>
      )}
    </div>
  );
}
