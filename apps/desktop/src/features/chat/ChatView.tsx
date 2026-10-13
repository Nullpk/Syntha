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
  AlertCircle
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp?: number;
  model?: string;
  toolsUsed?: Array<{
    name: string;
    args: Record<string, any>;
    output?: string;
    success?: boolean;
    duration_ms?: number;
  }>;
}

interface ChatViewProps {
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
}

export function ChatView({
  messages,
  onSendMessage,
  isLoading,
  onStopGeneration,
  onClearHistory,
  activeModel,
  onSelectModel,
  isVoiceActive,
  onToggleVoice,
  availableModels
}: ChatViewProps) {
  const [input, setInput] = useState('');
  const [selectedMode, setSelectedMode] = useState<'standard' | 'agent' | 'omni'>('standard');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 180)}px`;
    }
  }, [input]);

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

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top action header for Chat */}
      <div className="h-10 px-6 border-b border-[var(--border-subtle)] flex items-center justify-between text-[12px] bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-2 text-[var(--text-secondary)]">
          <span className="font-medium text-[var(--text-primary)]">Conversation</span>
          <span>•</span>
          <span className="text-[var(--text-muted)]">{messages.length} messages</span>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="xs"
            icon={<Trash2 size={12} />}
            onClick={onClearHistory}
            title="Clear Chat History"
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
                  onClick={() => setInput("Check current hardware and model routing strategy")}
                >
                  "Check hardware capabilities"
                </Button>
                <Button
                  variant="secondary"
                  size="xs"
                  onClick={() => setInput("Explain Nullpk 0-refusal local model architecture")}
                >
                  "Explain Nullpk architecture"
                </Button>
                <Button
                  variant="secondary"
                  size="xs"
                  onClick={() => setInput("Inspect active agent tools and permissions")}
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
                              <div className="flex items-center gap-2">
                                <Badge variant={tool.success !== false ? 'success' : 'error'} size="sm">
                                  {tool.success !== false ? 'Verified' : 'Failed'}
                                </Badge>
                                {isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                              </div>
                            </div>
                            {isExpanded && (
                              <div className="p-3 border-t border-[var(--border-subtle)] bg-[var(--bg-main)] font-mono text-[11px] space-y-2 overflow-x-auto">
                                <div>
                                  <div className="text-[10px] text-[var(--text-muted)] mb-1">ARGUMENTS:</div>
                                  <pre className="text-[var(--text-secondary)] whitespace-pre-wrap">
                                    {JSON.stringify(tool.args, null, 2)}
                                  </pre>
                                </div>
                                {tool.output && (
                                  <div>
                                    <div className="text-[10px] text-[var(--text-muted)] mb-1">OUTPUT:</div>
                                    <pre className="text-[var(--text-primary)] whitespace-pre-wrap">
                                      {typeof tool.output === 'string'
                                        ? tool.output
                                        : JSON.stringify(tool.output, null, 2)}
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

                  {/* Message Body */}
                  <div className="whitespace-pre-wrap leading-relaxed select-text font-normal">
                    {msg.content}
                  </div>

                  {/* Message Meta & Copy Action */}
                  <div className="flex items-center justify-between mt-2 pt-1 text-[11px] text-[var(--text-muted)]">
                    <div className="flex items-center gap-2 font-mono">
                      {msg.model && <span>{msg.model}</span>}
                    </div>
                    <button
                      onClick={() => copyToClipboard(msg.id, msg.content)}
                      className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-opacity flex items-center gap-1"
                      title="Copy content"
                    >
                      {copiedId === msg.id ? <Check size={11} className="text-[var(--status-success)]" /> : <Copy size={11} />}
                      <span className="text-[10px]">{copiedId === msg.id ? 'Copied' : 'Copy'}</span>
                    </button>
                  </div>
                </div>

                {msg.role === 'user' && (
                  <div className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--bg-surface)] border border-[var(--border-subtle)] flex items-center justify-center text-[var(--text-secondary)] shrink-0 mt-0.5 shadow-xs">
                    <User size={15} />
                  </div>
                )}
              </div>
            ))
          )}

          {isLoading && (
            <div className="flex gap-3 text-[14px]">
              <div className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--bg-surface)] border border-[var(--border-subtle)] flex items-center justify-center text-[var(--accent-primary)] shrink-0 shadow-xs">
                <Bot size={15} />
              </div>
              <div className="flex items-center gap-2 text-[var(--text-muted)] text-[13px] pt-1 font-mono">
                <RefreshCw size={12} className="animate-spin text-[var(--accent-primary)]" />
                <span>Thinking & streaming response...</span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Premium Bottom Composer */}
      <div className="p-4 bg-[var(--bg-main)] border-t border-[var(--border-subtle)] shrink-0">
        <div className="max-w-[860px] mx-auto bg-[var(--bg-surface)] border border-[var(--border-strong)] rounded-[var(--radius-lg)] p-2.5 shadow-[var(--shadow-sm)] focus-within:border-[var(--accent-primary)] focus-within:ring-1 focus-within:ring-[var(--accent-primary)] transition-all">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask anything, describe a task, or write instructions... (↵ Enter to send)"
            rows={2}
            className="w-full bg-transparent resize-none text-[13px] text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none px-2 py-1 leading-relaxed"
          />

          {/* Composer Controls Bar */}
          <div className="flex items-center justify-between pt-2 px-1 border-t border-[var(--border-subtle)] mt-1">
            <div className="flex items-center gap-2">
              {/* Model Picker Pill */}
              <div className="flex items-center gap-1.5 bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] px-2 py-1 text-[11px]">
                <span className="text-[var(--text-muted)] font-mono">Model:</span>
                <select
                  value={activeModel}
                  onChange={(e) => onSelectModel(e.target.value)}
                  className="bg-transparent text-[var(--text-primary)] font-medium outline-none cursor-pointer"
                >
                  {availableModels.map((m) => (
                    <option key={m} value={m} className="bg-[var(--bg-surface)] text-[var(--text-primary)]">
                      {m}
                    </option>
                  ))}
                </select>
              </div>

              {/* Mode Selector */}
              <div className="flex items-center gap-1 bg-[var(--bg-main)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-0.5 text-[11px]">
                {(['standard', 'agent', 'omni'] as const).map((mode) => (
                  <button
                    key={mode}
                    onClick={() => setSelectedMode(mode)}
                    className={`px-2 py-0.5 rounded-[var(--radius-xs)] font-medium transition-colors capitalize ${
                      selectedMode === mode
                        ? 'bg-[var(--accent-primary)] text-white'
                        : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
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
            </div>

            <div className="flex items-center gap-2">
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

        <div className="max-w-[860px] mx-auto flex items-center justify-between text-[11px] text-[var(--text-muted)] pt-2 px-2">
          <span>Nexus AI OS • Zero-refusal local runtime with encrypted state</span>
          <span>Shift+Enter for newline</span>
        </div>
      </div>
    </div>
  );
}
