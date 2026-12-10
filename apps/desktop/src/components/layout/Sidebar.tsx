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
  ChevronDown,
  Bell,
  Search,
  Plus,
  GitBranch,
  Globe
} from 'lucide-react';
import { cn } from '../ui/Button';
import { Badge } from '../ui/Badge';

export type NavItemKey = 'chat' | 'agents' | 'forge' | 'models' | 'memory' | 'mcp' | 'projects' | 'settings' | 'browser';

export interface NavItem {
  key: NavItemKey;
  label: string;
  icon: React.ElementType;
  badge?: string;
  subtext?: string;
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
}

export function Sidebar({
  activeView,
  onSelectView,
  isOpen,
  onToggleOpen,
  activeModel,
  theme,
  onToggleTheme,
  backendConnected
}: SidebarProps) {
  const primaryRailItems: Array<{ key: NavItemKey; label: string; icon: React.ElementType }> = [
    { key: 'chat', label: 'Chat', icon: MessageSquare },
    { key: 'agents', label: 'Mission Control', icon: Activity },
    { key: 'forge', label: 'The Forge', icon: Cpu },
    { key: 'projects', label: 'Workspace', icon: Folder },
    { key: 'browser', label: 'Browser', icon: Globe },
    { key: 'models', label: 'Models', icon: Layers },
    { key: 'mcp', label: 'MCP & Skills', icon: Wrench },
    { key: 'memory', label: 'Memory', icon: BrainCircuit }
  ];

  const navSections: Array<{ title: string; items: NavItem[] }> = [
    {
      title: 'WORKSPACE',
      items: [
        { key: 'projects', label: 'Projects & Files', icon: Folder },
        { key: 'browser', label: 'Syntha Browser', icon: Globe, badge: 'Auto' },
      ]
    },
    {
      title: 'INTELLIGENCE',
      items: [
        { key: 'chat', label: 'Syntha Chat', icon: MessageSquare, badge: 'Live' },
        { key: 'agents', label: 'Mission Control', icon: Activity, badge: 'Agent' },
        { key: 'forge', label: 'The Forge', icon: Cpu, badge: 'Lab' },
      ]
    },
    {
      title: 'KNOWLEDGE & OS',
      items: [
        { key: 'models', label: 'Model Registry', icon: Layers },
        { key: 'memory', label: 'Memory & KG', icon: BrainCircuit },
        { key: 'mcp', label: 'Skills & MCP', icon: Wrench },
      ]
    }
  ];

  return (
    <div className="flex h-full shrink-0 select-none z-30">
      {/* 1. Ultra-dark Left Activity Rail (Screenshot far-left bar) */}
      <div className="w-[50px] bg-[var(--bg-rail)] border-r border-[var(--border-subtle)] flex flex-col items-center py-3.5 justify-between shrink-0">
        <div className="flex flex-col items-center gap-4 w-full">
          {/* Top Logo / App Icon */}
          <button
            onClick={() => onSelectView('chat')}
            className="w-8 h-8 rounded-lg bg-[var(--bg-surface-elevated)] border border-[var(--border-strong)] hover:border-[var(--accent-primary)]/60 flex items-center justify-center text-[var(--text-primary)] transition-all cursor-pointer shadow-[0_0_12px_var(--accent-glow)] group"
            title="Syntha — Self-Training AI OS"
          >
            <div className="w-2.5 h-2.5 rounded-full bg-[var(--accent-primary)] shadow-[0_0_8px_var(--accent-primary)] group-hover:scale-110 transition-transform" />
          </button>

          <div className="w-6 h-px bg-[var(--border-subtle)] my-0.5" />

          {/* Primary View Icons */}
          <div className="flex flex-col items-center gap-1.5 w-full">
            {primaryRailItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeView === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => onSelectView(item.key)}
                  className={cn(
                    'w-9 h-9 rounded-lg flex items-center justify-center transition-all cursor-pointer relative',
                    isActive
                      ? 'bg-[var(--bg-active)] text-[var(--text-on-active)] shadow-xs border border-[var(--border-strong)]/60'
                      : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
                  )}
                  title={item.label}
                >
                  <Icon size={17} strokeWidth={isActive ? 2 : 1.75} />
                  {isActive && (
                    <div className="absolute left-0 top-2 bottom-2 w-[3px] bg-[var(--accent-primary)] rounded-r-full shadow-[0_0_8px_var(--accent-primary)]" />
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* Rail Bottom: Settings & User Avatar ("NA" from screenshot) */}
        <div className="flex flex-col items-center gap-3 w-full">
          <button
            onClick={() => onSelectView('settings')}
            className={cn(
              'w-9 h-9 rounded-lg flex items-center justify-center transition-all cursor-pointer',
              activeView === 'settings'
                ? 'bg-[var(--bg-active)] text-[var(--text-on-active)]'
                : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
            )}
            title="Settings"
          >
            <Settings size={17} />
          </button>

          <button
            onClick={onToggleTheme}
            className="w-8 h-8 rounded-lg flex items-center justify-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
            title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
          </button>

          {/* Workspace Identity Node */}
          <div
            className="w-7 h-7 rounded-full bg-[var(--bg-surface-elevated)] border border-[var(--border-strong)] flex items-center justify-center text-[10px] font-mono font-semibold text-[var(--text-primary)] relative cursor-pointer hover:border-[var(--accent-primary)]/60 transition-colors shadow-xs"
            title={backendConnected ? 'Syntha Workspace (Connected)' : 'Syntha Workspace (Offline)'}
          >
            SY
            <span
              className={cn(
                'absolute -bottom-0.5 -right-0.5 w-2 h-2 rounded-full border border-[var(--bg-rail)]',
                backendConnected ? 'bg-[var(--status-success)] shadow-[0_0_6px_var(--status-success)]' : 'bg-[var(--status-error)]'
              )}
            />
          </div>
        </div>
      </div>

      {/* 2. Secondary Navigation Panel (Collapsible drawer with project & section list) */}
      <aside
        className={cn(
          'h-full bg-[var(--bg-sidebar)] border-r border-[var(--border-subtle)] flex flex-col shrink-0 transition-all duration-200 select-none overflow-hidden',
          isOpen ? 'w-[220px]' : 'w-0 border-r-0'
        )}
      >
        {/* Workspace Dropdown Header */}
        <div className="h-12 border-b border-[var(--border-subtle)] px-3 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-1.5 cursor-pointer text-[var(--text-primary)] hover:text-[var(--text-on-active)] transition-colors group">
            <span className="text-[13px] font-semibold tracking-tight">Syntha</span>
            <ChevronDown size={14} className="text-[var(--text-muted)] group-hover:text-[var(--text-primary)] transition-colors" />
          </div>

          <div className="flex items-center gap-0.5 text-[var(--text-muted)]">
            <button
              onClick={onToggleOpen}
              className="p-1.5 rounded-[var(--radius-xs)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
              title="Collapse sidebar"
            >
              <ChevronLeft size={14} />
            </button>
          </div>
        </div>

        {/* New Action Button */}
        <div className="p-3 pb-2">
          <button
            onClick={() => onSelectView('chat')}
            className="w-full flex items-center gap-2 px-3 py-2 bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] border border-[var(--border-subtle)] hover:border-[var(--border-strong)] rounded-lg text-[12px] font-medium text-[var(--text-primary)] transition-all shadow-xs cursor-pointer"
          >
            <Plus size={14} className="text-[var(--text-secondary)]" />
            <span>New chat</span>
          </button>
        </div>

        {/* Navigation Sections & Items */}
        <div className="flex-1 overflow-y-auto px-2 py-2 space-y-4">
          {navSections.map((section, idx) => (
            <div key={idx}>
              <div className="px-2 pb-1.5 text-[11px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                {section.title}
              </div>
              <div className="space-y-0.5">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = activeView === item.key;
                  return (
                    <button
                      key={item.key}
                      onClick={() => onSelectView(item.key)}
                      className={cn(
                        'w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[13px] font-medium transition-colors duration-150 outline-none cursor-pointer',
                        isActive
                          ? 'bg-[var(--bg-active)] text-[var(--text-on-active)] shadow-xs'
                          : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
                      )}
                    >
                      <Icon
                        size={15}
                        className={cn(
                          'shrink-0',
                          isActive ? 'text-[var(--accent-primary)]' : 'text-[var(--text-muted)]'
                        )}
                        strokeWidth={1.75}
                      />
                      <div className="flex-1 flex items-center justify-between truncate text-left">
                        <span className="truncate">{item.label}</span>
                        {item.badge && (
                          <Badge variant={isActive ? 'accent' : 'neutral'} size="sm">
                            {item.badge}
                          </Badge>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        {/* Active Model & Engine Footer */}
        <div className="p-2.5 border-t border-[var(--border-subtle)] bg-[var(--bg-sidebar)] shrink-0">
          <div className="px-2.5 py-1.5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-lg flex items-center justify-between text-[11px]">
            <span className="text-[var(--text-muted)] truncate">Model:</span>
            <span className="font-mono text-[var(--text-primary)] truncate font-medium">{activeModel}</span>
          </div>
        </div>
      </aside>
    </div>
  );
}
