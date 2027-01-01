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
      {/* Unified Minimalist Left Sidebar */}
      <aside
        className={cn(
          'h-full bg-[var(--bg-sidebar)] border-r border-[var(--border-subtle)] flex flex-col shrink-0 transition-all duration-200 select-none overflow-hidden',
          isOpen ? 'w-[232px]' : 'w-0 border-r-0'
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

        {/* New Action Button */}
        <div className="p-3 pb-2">
          <button
            onClick={() => onSelectView('chat')}
            className="w-full flex items-center gap-2 px-3 py-2 bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] border border-[var(--border-subtle)] hover:border-[var(--border-strong)] rounded-lg text-[12px] font-medium text-[var(--text-primary)] transition-colors cursor-pointer"
          >
            <Plus size={14} className="text-[var(--text-secondary)]" />
            <span>New chat</span>
          </button>
        </div>

        {/* Navigation Sections & Items */}
        <div className="flex-1 overflow-y-auto px-2.5 py-2 space-y-4">
          {navSections.map((section, idx) => (
            <div key={idx}>
              <div className="px-2 pb-1.5 text-[10px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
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
                          ? 'bg-[var(--bg-active)] text-[var(--text-on-active)]'
                          : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]'
                      )}
                    >
                      <Icon
                        size={15}
                        className={cn(
                          'shrink-0',
                          isActive ? 'text-[var(--text-primary)]' : 'text-[var(--text-muted)]'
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
