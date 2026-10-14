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
  Clock
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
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
  onToggleVoice: () => void;
  availableModels: string[];
  isTeacherModeActive?: boolean;
  onToggleTeacherMode?: () => void;
  isTrainingModeActive?: boolean;
  onToggleTrainingMode?: () => void;
  teacherModel?: string;
  onSelectTeacherModel?: (model: string) => void;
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
  onToggleVoice,
  availableModels,
  isTeacherModeActive = false,
  onToggleTeacherMode,
  isTrainingModeActive = false,
  onToggleTrainingMode,
  teacherModel = 'gemini-3.8-flash',
  onSelectTeacherModel
}: ChatViewProps) {
  const [input, setInput] = useState('');
  const [selectedMode, setSelectedMode] = useState<'standard' | 'agent' | 'omni'>('standard');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});
  const [searchQuery, setSearchQuery] = useState('');
  const [isDrawerOpen, setIsDrawerOpen] = useState<boolean>(() => {
    return localStorage.getItem('nexus_chat_drawer_open') !== 'false';
  });
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const editInputRef = useRef<HTMLInputElement>(null);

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

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!input.trim() || isLoading) return;
    const content = input;
    setInput('');
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
    onSendMessage(content, activeModel, selectedMode);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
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

  return (
    <div className="h-full flex overflow-hidden bg-[var(--bg-main)]">
      {/* Collapsible Conversation History Drawer */}
      {isDrawerOpen && (
        <aside className="w-64 border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] flex flex-col shrink-0 select-none animate-fadeIn">
          {/* Top Header: New Chat Button */}
          <div className="p-3 border-b border-[var(--border-subtle)] space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                Conversations
              </span>
              <button
                onClick={() => setIsDrawerOpen(false)}
                className="text-[var(--text-muted)] hover:text-[var(--text-primary)] p-1 rounded-[var(--radius-xs)] hover:bg-[var(--bg-hover)] transition-colors"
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
              onClick={onNewConversation}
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
                    onClick={() => onSelectConversation?.(conv.id)}
                    className={`group relative rounded-[var(--radius-sm)] px-2.5 py-2 text-[12px] cursor-pointer transition-all border ${
                      isActive
                        ? 'bg-[var(--bg-surface-elevated)] border-[var(--accent-border)] text-[var(--text-primary)] shadow-xs'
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
              {activeConv?.title || 'Nexus Conversation'}
            </span>
            <span>•</span>
            <span className="text-[var(--text-muted)] shrink-0">{messages.length} messages</span>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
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
          <div className="max-w-[860px] mx-auto space-y-6">
            {messages.length === 0 ? (
              <div className="py-20 text-center space-y-3">
                <div className="w-10 h-10 rounded-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] mx-auto flex items-center justify-center text-[var(--accent-primary)] shadow-xs">
                  <Sparkles size={20} />
                </div>
                <h2 className="nexus-h2 text-[18px]">Nexus AI Workspace</h2>
                <p className="nexus-caption text-[13px] max-w-md mx-auto">
                  Local-first autonomous intelligence engine. Execute tasks, write code, inspect files, or query knowledge with complete data privacy.
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2 pt-4">
                  <Button
                    variant="secondary"
                    size="xs"
                    onClick={() => setInput('Check current hardware and model routing strategy')}
                  >
                    "Check hardware capabilities"
                  </Button>
                  <Button
                    variant="secondary"
                    size="xs"
                    onClick={() => setInput('Explain Nullpk 0-refusal local model architecture')}
                  >
                    "Explain Nullpk architecture"
                  </Button>
                  <Button
                    variant="secondary"
                    size="xs"
                    onClick={() => setInput('Inspect active agent tools and permissions')}
                  >
                    "Inspect agent tools"
                  </Button>
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex gap-3 text-[14px] ${
                    msg.role === 'user' ? 'justify-end' : 'justify-start'
                  }`}
                >
                  {msg.role !== 'user' && (
                    <div className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--bg-surface)] border border-[var(--border-subtle)] flex items-center justify-center text-[var(--accent-primary)] shrink-0 mt-0.5 shadow-xs">
                      <Bot size={15} />
                    </div>
                  )}

                  <div
                    className={`group relative max-w-[85%] rounded-[var(--radius-md)] transition-all ${
                      msg.role === 'user'
                        ? 'bg-[var(--bg-surface)] border border-[var(--border-subtle)] px-4 py-2.5 text-[var(--text-primary)] shadow-xs'
                        : 'text-[var(--text-primary)] px-1 py-1 w-full'
                    }`}
                  >
                    {/* Tool Invocations if any */}
                    {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                      <div className="mb-3 space-y-1.5">
                        {msg.toolsUsed.map((tool, tIdx) => {
                          const key = `${msg.id}-tool-${tIdx}`;
                          const isExpanded = !!expandedTools[key];
                          return (
                            <div
                              key={key}
                              className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] text-[12px] overflow-hidden"
                            >
                              <div
                                onClick={() => toggleToolExpanded(key)}
                                className="px-3 py-1.5 flex items-center justify-between cursor-pointer hover:bg-[var(--bg-hover)] select-none text-[var(--text-secondary)]"
                              >
                                <div className="flex items-center gap-2">
                                  <Terminal size={12} className="text-[var(--accent-primary)]" />
                                  <span className="font-mono font-medium text-[var(--text-primary)]">
                                    {tool.name}
                                  </span>
                                  {tool.duration_ms && (
                                    <span className="text-[10px] text-[var(--text-muted)] font-mono">
                                      {tool.duration_ms}ms
                                    </span>
                                  )}
                                </div>
                                <div className="flex items-center gap-1.5">
                                  {tool.success !== undefined && (
                                    <Badge
                                      variant={tool.success ? 'success' : 'error'}
                                      size="sm"
                                    >
                                      {tool.success ? 'success' : 'failed'}
                                    </Badge>
                                  )}
                                  {isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                                </div>
                              </div>

                              {isExpanded && (
                                <div className="p-3 border-t border-[var(--border-subtle)] bg-[var(--bg-main)] space-y-2 font-mono text-[11px]">
                                  <div>
                                    <div className="text-[var(--text-muted)] text-[10px] uppercase tracking-wider mb-1">
                                      Arguments
                                    </div>
                                    <pre className="p-2 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)] overflow-x-auto text-[var(--text-primary)]">
                                      {JSON.stringify(tool.args, null, 2)}
                                    </pre>
                                  </div>
                                  {tool.output && (
                                    <div>
                                      <div className="text-[var(--text-muted)] text-[10px] uppercase tracking-wider mb-1">
                                        Output
                                      </div>
                                      <pre className="p-2 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)] overflow-x-auto text-[var(--text-secondary)] whitespace-pre-wrap max-h-48">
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
                    <div className="whitespace-pre-wrap leading-relaxed text-[13px] sm:text-[14px]">
                      {msg.content}
                    </div>

                    {/* Meta Bar */}
                    <div
                      className={`flex items-center gap-2 mt-1.5 text-[10px] font-mono text-[var(--text-muted)] ${
                        msg.role === 'user' ? 'justify-end' : 'justify-between'
                      }`}
                    >
                      {msg.role !== 'user' && msg.model && (
                        <span
                          className={`px-1.5 py-0.5 rounded-[var(--radius-xs)] text-[10px] flex items-center gap-1 ${
                            msg.model.toLowerCase().includes('gpu')
                              ? 'bg-[var(--status-success)]/10 text-[var(--status-success)] border border-[var(--status-success)]/30 font-medium'
                              : 'bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[var(--text-muted)]'
                          }`}
                        >
                          {msg.model.toLowerCase().includes('gpu') && (
                            <span className="w-1.5 h-1.5 rounded-full bg-[var(--status-success)] inline-block" />
                          )}
                          {msg.model}
                        </span>
                      )}

                      <div className="flex items-center gap-2">
                        {msg.timestamp && (
                          <span>
                            {new Date(msg.timestamp).toLocaleTimeString([], {
                              hour: '2-digit',
                              minute: '2-digit'
                            })}
                          </span>
                        )}

                        <button
                          onClick={() => copyToClipboard(msg.id, msg.content)}
                          className="opacity-0 group-hover:opacity-100 transition-opacity text-[var(--text-muted)] hover:text-[var(--text-primary)] p-0.5"
                          title="Copy text"
                        >
                          {copiedId === msg.id ? <Check size={11} className="text-[var(--status-success)]" /> : <Copy size={11} />}
                        </button>
                      </div>
                    </div>
                  </div>

                  {msg.role === 'user' && (
                    <div className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--accent-subtle)] border border-[var(--accent-border)] flex items-center justify-center text-[var(--accent-primary)] shrink-0 mt-0.5 shadow-xs">
                      <User size={15} />
                    </div>
                  )}
                </div>
              ))
            )}

            {/* Loading Indicator */}
            {isLoading && (
              <div className="flex gap-3 text-[14px] items-center text-[var(--text-muted)] animate-fadeIn">
                <div className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--bg-surface)] border border-[var(--border-subtle)] flex items-center justify-center text-[var(--accent-primary)] shrink-0 shadow-xs">
                  <Bot size={15} />
                </div>
                <div className="flex items-center gap-2 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-md)] px-3 py-2 text-[12px]">
                  <RefreshCw size={13} className="animate-spin text-[var(--accent-primary)]" />
                  <span>Nullpk intelligence is generating...</span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Input Dock Area */}
        <div className="px-4 pb-4 pt-1 bg-[var(--bg-main)] shrink-0">
          <div className="max-w-[860px] mx-auto bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-md)] p-2 shadow-sm focus-within:border-[var(--accent-primary)] transition-colors">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything, execute automations, or write code with Nullpk..."
              rows={1}
              className="w-full bg-transparent border-0 outline-none resize-none text-[13px] sm:text-[14px] text-[var(--text-primary)] placeholder-[var(--text-muted)] p-2 max-h-48 leading-relaxed"
            />

            {/* Input Toolbar */}
            <div className="flex flex-wrap items-center justify-between pt-2 border-t border-[var(--border-subtle)] gap-2">
              <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                {/* Model Picker Pill */}
                <div className="flex items-center gap-1.5 bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] px-2 py-1 text-[11px]">
                  <span className="text-[var(--text-muted)] font-mono hidden xs:inline">Model:</span>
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
                </div>

                {/* Mode Selector */}
                <div className="flex items-center gap-0.5 bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-0.5 text-[10px] sm:text-[11px]">
                  {(['standard', 'agent', 'omni'] as const).map((mode) => (
                    <button
                      key={mode}
                      onClick={() => setSelectedMode(mode)}
                      className={`px-2 py-0.5 rounded-[4px] font-medium transition-all duration-120 capitalize select-none cursor-pointer ${
                        selectedMode === mode
                          ? 'bg-[var(--bg-surface-elevated)] text-[var(--text-primary)] shadow-xs border border-[var(--border-subtle)]'
                          : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border border-transparent'
                      }`}
                    >
                      {mode}
                    </button>
                  ))}
                </div>

                {/* Voice Toggle */}
                <button
                  onClick={onToggleVoice}
                  className={`p-1.5 rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors ${
                    isVoiceActive ? 'text-[var(--status-error)] bg-[var(--status-error-bg)]' : ''
                  }`}
                  title="Voice dictation"
                >
                  {isVoiceActive ? <Mic size={14} /> : <MicOff size={14} />}
                </button>

                {/* Teacher Mode Group */}
                {onToggleTeacherMode && (
                  <div className="flex items-center">
                    <button
                      type="button"
                      onClick={onToggleTeacherMode}
                      className={`flex items-center gap-1 px-2 py-1 ${isTeacherModeActive && onSelectTeacherModel ? 'rounded-l-[var(--radius-xs)] border-r-0' : 'rounded-[var(--radius-xs)]'} text-[11px] font-medium transition-colors border ${
                        isTeacherModeActive
                          ? 'bg-[var(--accent-subtle)] text-[var(--accent-primary)] border-[var(--accent-border)]'
                          : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-[var(--border-subtle)] hover:bg-[var(--bg-hover)]'
                      }`}
                      title={
                        isTeacherModeActive
                          ? `Teacher Mode Active (${teacherModel}): Autonomous escalation & trajectory recording`
                          : 'Enable Teacher Mode (escalates hard queries to frontier model)'
                      }
                    >
                      <GraduationCap size={13} />
                      <span className="hidden xs:inline">Teacher</span>
                    </button>
                    {isTeacherModeActive && onSelectTeacherModel && (
                      <select
                        value={teacherModel}
                        onChange={(e) => onSelectTeacherModel(e.target.value)}
                        className="bg-[var(--accent-subtle)] border border-[var(--accent-border)] text-[10px] text-[var(--accent-primary)] font-mono rounded-r-[var(--radius-xs)] px-1 py-1 outline-none cursor-pointer"
                        title="Select Designated Teacher Model"
                      >
                        <option value="gemini-3.8-flash">Gemini 3.8 Flash</option>
                        <option value="gemini-3.5-flash-lite">Gemini 3.5 Lite</option>
                        <option value="gemini-4-argon">Gemini 4 Argon</option>
                        <option value="claude-3-5-sonnet-20241022">Claude 3.5 Sonnet</option>
                        <option value="gpt-4o">GPT-4o</option>
                      </select>
                    )}
                  </div>
                )}

                {/* Training Mode Toggle */}
                {onToggleTrainingMode && (
                  <button
                    type="button"
                    onClick={onToggleTrainingMode}
                    className={`flex items-center gap-1 px-2 py-1 rounded-[var(--radius-xs)] text-[11px] font-medium transition-colors border ${
                      isTrainingModeActive
                        ? 'bg-[var(--status-warning-bg)] text-[var(--status-warning)] border-[var(--status-warning-bg)] font-medium animate-pulse'
                        : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] border-[var(--border-subtle)] hover:bg-[var(--bg-hover)]'
                    }`}
                    title={
                      isTrainingModeActive
                        ? 'Training Mode Active: Capturing prompts & solutions to The Forge dataset'
                        : 'Enable Training Mode (saves interaction trajectories for fine-tuning)'
                    }
                  >
                    <Sparkles size={13} />
                    <span className="hidden xs:inline">Training</span>
                  </button>
                )}
              </div>

              <div className="flex items-center gap-2 ml-auto">
                {isLoading && onStopGeneration ? (
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={onStopGeneration}
                    icon={<Square size={11} />}
                  >
                    Stop
                  </Button>
                ) : (
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => handleSubmit()}
                    disabled={!input.trim()}
                    icon={<Send size={11} />}
                  >
                    Send
                  </Button>
                )}
              </div>
            </div>
          </div>

          <div className="max-w-[860px] mx-auto flex flex-col sm:flex-row items-start sm:items-center justify-between text-[10px] sm:text-[11px] text-[var(--text-muted)] pt-2 px-2 gap-1 sm:gap-0">
            <span className="truncate">Nexus AI OS • Zero-refusal local runtime</span>
            <span className="hidden sm:inline">Shift+Enter for newline • Ctrl+N for new chat</span>
          </div>
        </div>
      </div>
    </div>
  );
}
