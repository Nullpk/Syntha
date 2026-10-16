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
  ChevronRight,
  Database,
  Terminal,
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
        { key: 'browser', label: 'Nexus Browser', icon: Globe, badge: 'Auto' },
      ]
    },
    {
      title: 'INTELLIGENCE',
      items: [
        { key: 'chat', label: 'Nexus Chat', icon: MessageSquare, badge: 'Live' },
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
    <aside
      className={cn(
        'h-full bg-[var(--bg-sidebar)] border-r border-[var(--border-subtle)] flex flex-col shrink-0 transition-all duration-200 select-none',
        isOpen
          ? 'w-[230px] fixed md:relative z-40 md:z-20 shadow-lg md:shadow-none'
          : 'w-0 md:w-[52px] overflow-hidden'
      )}
    >
      {/* Workspace / Brand Header */}
      <div
        className={cn(
          "h-12 border-b border-[var(--border-subtle)] flex items-center shrink-0",
          isOpen ? "px-3 justify-between" : "px-0 justify-center"
        )}
      >
        {isOpen ? (
          <>
            <div className="flex items-center gap-2 overflow-hidden">
              <div className="w-6 h-6 rounded-[var(--radius-sm)] bg-[var(--accent-primary)] flex items-center justify-center text-white shrink-0 font-semibold text-[11px] shadow-xs">
                N
              </div>
              <div className="truncate">
                <span className="text-[13px] font-semibold text-[var(--text-primary)] tracking-tight">NEXUS</span>
                <span className="text-[10px] text-[var(--text-muted)] font-mono ml-1.5 px-1 py-0.2 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-xs)]">v0.1</span>
              </div>
            </div>
            <button
              onClick={onToggleOpen}
              title="Collapse sidebar"
              className="p-1.5 rounded-[var(--radius-xs)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors flex items-center justify-center cursor-pointer"
            >
              <ChevronLeft size={14} />
            </button>
          </>
        ) : (
          <button
            onClick={onToggleOpen}
            title="Expand sidebar"
            className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--accent-primary)] flex items-center justify-center text-white shrink-0 font-semibold text-[12px] shadow-xs hover:opacity-90 hover:scale-105 transition-all cursor-pointer"
          >
            N
          </button>
        )}
      </div>

      {/* Navigation Groups */}
      <div className="flex-1 overflow-y-auto px-2 py-3 space-y-4">
        {navSections.map((section, idx) => (
          <div key={idx}>
            {isOpen && (
              <div className="px-2 pb-1.5 text-[10px] font-semibold tracking-wider text-[var(--text-muted)] uppercase">
                {section.title}
              </div>
            )}
            <div className="space-y-0.5">
              {section.items.map((item) => {
                const Icon = item.icon;
                const isActive = activeView === item.key;
                return (
                  <button
                    key={item.key}
                    onClick={() => onSelectView(item.key)}
                    title={!isOpen ? item.label : undefined}
                    className={cn(
                      'w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-[var(--radius-sm)] text-[13px] font-medium transition-colors duration-150 outline-none',
                      isActive
                        ? 'bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs border border-[var(--border-subtle)]'
                        : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] border border-transparent'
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
                    {isOpen && (
                      <div className="flex-1 flex items-center justify-between truncate text-left">
                        <span className="truncate">{item.label}</span>
                        {item.badge && (
                          <Badge variant={isActive ? 'accent' : 'neutral'} size="sm">
                            {item.badge}
                          </Badge>
                        )}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      {/* Footer Controls */}
      <div className="p-2 border-t border-[var(--border-subtle)] space-y-1 shrink-0 bg-[var(--bg-sidebar)]">
        {isOpen && (
          <div className="px-2 py-1 mb-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] flex items-center justify-between text-[11px]">
            <span className="text-[var(--text-muted)] truncate">Model:</span>
            <span className="font-mono text-[var(--text-primary)] truncate font-medium">{activeModel}</span>
          </div>
        )}

        <button
          onClick={() => onSelectView('settings')}
          className={cn(
            'w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-[var(--radius-sm)] text-[13px] font-medium transition-colors outline-none',
            activeView === 'settings'
              ? 'bg-[var(--bg-surface)] text-[var(--text-primary)] border border-[var(--border-subtle)]'
              : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] border border-transparent'
          )}
          title="Settings"
        >
          <Settings size={15} className="shrink-0 text-[var(--text-muted)]" />
          {isOpen && <span>Settings</span>}
        </button>

        <div className="flex items-center justify-between pt-1 px-1">
          <button
            onClick={onToggleTheme}
            className="p-1.5 rounded-[var(--radius-sm)] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors flex items-center gap-1.5 text-[11px]"
            title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {theme === 'dark' ? <Sun size={13} /> : <Moon size={13} />}
            {isOpen && <span>{theme === 'dark' ? 'Light' : 'Dark'}</span>}
          </button>

          {isOpen && (
            <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
              <span
                className={cn(
                  'w-2 h-2 rounded-full',
                  backendConnected ? 'bg-[var(--status-success)]' : 'bg-[var(--status-error)]'
                )}
              />
              <span>{backendConnected ? 'Online' : 'Offline'}</span>
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
