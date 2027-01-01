import React from 'react';
import {
  MessageSquare,
  Activity,
  Cpu,
  Layers,
  BrainCircuit,
  Wrench,
  Folder,
  Settings,
  Sun,
  Moon,
  ChevronLeft,
  Plus,
  Globe,
  Trash2
} from 'lucide-react';
import { cn } from '../ui/Button';

export type NavItemKey = 'chat' | 'agents' | 'forge' | 'models' | 'memory' | 'mcp' | 'projects' | 'settings' | 'browser';

export interface NavItem {
  key: NavItemKey;
  label: string;
  icon: React.ElementType;
}

export interface SidebarConversation {
  id: string;
  title: string;
  messages?: any[];
}

interface SidebarProps {
  activeView: NavItemKey;
  onSelectView: (view: NavItemKey) => void;
  isOpen: boolean;
  onToggleOpen: () => void;
  activeModel: string;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
  backendConnected: boolean;
  conversations?: SidebarConversation[];
  activeConversationId?: string;
  onSelectConversation?: (id: string) => void;
  onNewConversation?: () => void;
  onDeleteConversation?: (id: string) => void;
}

export function Sidebar({
  activeView,
  onSelectView,
  isOpen,
  onToggleOpen,
  activeModel,
  theme,
  onToggleTheme,
  backendConnected,
  conversations = [],
  activeConversationId,
  onSelectConversation,
  onNewConversation,
  onDeleteConversation
}: SidebarProps) {
  const toolItems: NavItem[] = [
    { key: 'agents', label: 'Mission Control', icon: Activity },
    { key: 'forge', label: 'The Forge', icon: Cpu },
    { key: 'browser', label: 'Browser', icon: Globe },
    { key: 'projects', label: 'Projects & Files', icon: Folder },
    { key: 'models', label: 'Models', icon: Layers },
    { key: 'memory', label: 'Memory', icon: BrainCircuit },
    { key: 'mcp', label: 'Skills & MCP', icon: Wrench },
  ];

  return (
    <div className="flex h-full shrink-0 select-none z-30">
      <aside
        className={cn(
          'h-full bg-[var(--bg-sidebar)] border-r border-[var(--border-subtle)] flex flex-col shrink-0 transition-all duration-200 select-none overflow-hidden',
          isOpen ? 'w-[248px]' : 'w-0 border-r-0'
        )}
      >
        {/* Brand Header */}
        <div className="h-12 border-b border-[var(--border-subtle)] px-3.5 flex items-center justify-between shrink-0">
          <button
            onClick={() => onSelectView('chat')}
            className="flex items-center gap-2 cursor-pointer text-[var(--text-primary)] hover:text-[var(--text-on-active)] transition-colors"
            title="Syntha"
          >
            <span
              className={cn(
                'w-2 h-2 rounded-full shrink-0',
                backendConnected ? 'bg-[var(--status-success)]' : 'bg-[var(--status-error)]'
              )}
            />
            <span className="text-[13px] font-semibold tracking-tight">Syntha</span>
          </button>

          <button
            onClick={onToggleOpen}
            className="p-1.5 rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
            title="Collapse sidebar"
          >
            <ChevronLeft size={14} />
          </button>
        </div>

        {/* Primary Action: + New Chat */}
        <div className="p-3 pb-2 shrink-0">
          <button
            onClick={() => {
              if (onNewConversation) {
                onNewConversation();
              } else {
                onSelectView('chat');
              }
            }}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--text-inverse)] rounded-lg text-[12px] font-medium transition-colors cursor-pointer"
          >
            <Plus size={14} />
            <span>New Chat</span>
          </button>
        </div>

        {/* Scrollable Area: Chats (Primary) + Compact Workspace Tools */}
        <div className="flex-1 overflow-y-auto px-2.5 py-2 space-y-5">
          {/* Conversations List directly inside the single left sidebar */}
          <div>
            <div className="px-2 pb-1.5 text-[10px] font-semibold tracking-wider text-[var(--text-muted)] uppercase flex items-center justify-between">
              <span>Chats</span>
              <span className="text-[10px] font-normal">{conversations.length}</span>
            </div>
            <div className="space-y-0.5 max-h-[42vh] overflow-y-auto">
              {conversations.length === 0 ? (
                <button
                  onClick={() => onSelectView('chat')}
                  className={cn(
                    'w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-[12.5px] transition-colors cursor-pointer',
                    activeView === 'chat'
                      ? 'bg-[var(--bg-active)] text-[var(--text-on-active)]'
                      : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
                  )}
                >
                  <MessageSquare size={13} className="shrink-0 text-[var(--text-muted)]" />
                  <span className="truncate">New Conversation</span>
                </button>
              ) : (
                conversations.slice(0, 20).map((conv) => {
                  const isActive = activeView === 'chat' && activeConversationId === conv.id;
                  return (
                    <div
                      key={conv.id}
                      onClick={() => onSelectConversation?.(conv.id)}
                      className={cn(
                        'group w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-[12.5px] transition-colors cursor-pointer',
                        isActive
                          ? 'bg-[var(--bg-active)] text-[var(--text-on-active)] font-medium'
                          : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
                      )}
                    >
                      <MessageSquare size={13} className="shrink-0 text-[var(--text-muted)]" />
                      <span className="flex-1 truncate">{conv.title || 'New Conversation'}</span>
                      {onDeleteConversation && conversations.length > 1 && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onDeleteConversation(conv.id);
                          }}
                          className="opacity-0 group-hover:opacity-100 p-0.5 text-[var(--text-muted)] hover:text-[var(--status-error)] transition-opacity cursor-pointer"
                          title="Delete conversation"
                        >
                          <Trash2 size={12} />
                        </button>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Compact Workspace Tools */}
          <div>
            <div className="px-2 pb-1.5 text-[10px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
              Workspace
            </div>
            <div className="space-y-0.5">
              {toolItems.map((item) => {
                const Icon = item.icon;
                const isActive = activeView === item.key;
                return (
                  <button
                    key={item.key}
                    onClick={() => onSelectView(item.key)}
                    className={cn(
                      'w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[12.5px] font-medium transition-colors duration-150 outline-none cursor-pointer',
                      isActive
                        ? 'bg-[var(--bg-active)] text-[var(--text-on-active)]'
                        : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
                    )}
                  >
                    <Icon
                      size={14}
                      className={cn(
                        'shrink-0',
                        isActive ? 'text-[var(--text-primary)]' : 'text-[var(--text-muted)]'
                      )}
                      strokeWidth={1.75}
                    />
                    <span className="truncate text-left">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Footer: Settings, Theme & Active Model */}
        <div className="p-2.5 border-t border-[var(--border-subtle)] bg-[var(--bg-sidebar)] shrink-0 space-y-2">
          <div className="flex items-center gap-1">
            <button
              onClick={() => onSelectView('settings')}
              className={cn(
                'flex-1 flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-[12px] font-medium transition-colors cursor-pointer',
                activeView === 'settings'
                  ? 'bg-[var(--bg-active)] text-[var(--text-on-active)]'
                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
              )}
              title="Settings"
            >
              <Settings size={14} />
              <span>Settings</span>
            </button>
            <button
              onClick={onToggleTheme}
              className="p-1.5 rounded-lg text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
              title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            >
              {theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
            </button>
          </div>
          <div className="px-2.5 py-1.5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-lg flex items-center justify-between text-[11px]">
            <span className="text-[var(--text-muted)] truncate">Model</span>
            <span className="font-mono text-[var(--text-primary)] truncate font-medium">{activeModel}</span>
          </div>
        </div>
      </aside>
    </div>
  );
}
