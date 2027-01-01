import React, { useState, useEffect, useRef } from 'react';
import { 
  Search, 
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
  Mic, 
  Eye, 
  Trash2,
  ArrowRight,
  Command,
  Globe
} from 'lucide-react';
import type { NavItemKey } from './Sidebar';

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectView: (view: NavItemKey) => void;
  onToggleTheme: () => void;
  onToggleVoice: () => void;
  onToggleVision: () => void;
  onClearChat: () => void;
}

interface CommandItem {
  id: string;
  title: string;
  category: 'Navigation' | 'Actions';
  icon: React.ElementType;
  shortcut?: string;
  run: () => void;
}

export function CommandPalette({
  isOpen,
  onClose,
  onSelectView,
  onToggleTheme,
  onToggleVoice,
  onToggleVision,
  onClearChat
}: CommandPaletteProps) {
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const commands: CommandItem[] = [
    // Navigation
    {
      id: 'nav-chat',
      title: 'Go to Syntha Chat',
      category: 'Navigation',
      icon: MessageSquare,
      shortcut: '1',
      run: () => onSelectView('chat')
    },
    {
      id: 'nav-agents',
      title: 'Go to Mission Control',
      category: 'Navigation',
      icon: Activity,
      shortcut: '2',
      run: () => onSelectView('agents')
    },
    {
      id: 'nav-forge',
      title: 'Go to The Forge (AI Laboratory)',
      category: 'Navigation',
      icon: Cpu,
      shortcut: '3',
      run: () => onSelectView('forge')
    },
    {
      id: 'nav-models',
      title: 'Go to Model Registry',
      category: 'Navigation',
      icon: Layers,
      shortcut: '4',
      run: () => onSelectView('models')
    },
    {
      id: 'nav-memory',
      title: 'Go to Memory & Knowledge Graph',
      category: 'Navigation',
      icon: BrainCircuit,
      shortcut: '5',
      run: () => onSelectView('memory')
    },
    {
      id: 'nav-mcp',
      title: 'Go to Skills & MCP Integrations',
      category: 'Navigation',
      icon: Wrench,
      shortcut: '6',
      run: () => onSelectView('mcp')
    },
    {
      id: 'nav-projects',
      title: 'Go to Projects & File Indexer',
      category: 'Navigation',
      icon: Folder,
      shortcut: '7',
      run: () => onSelectView('projects')
    },
    {
      id: 'nav-browser',
      title: 'Go to Syntha Browser (Autonomous Engine)',
      category: 'Navigation',
      icon: Globe,
      shortcut: '8',
      run: () => onSelectView('browser')
    },
    {
      id: 'nav-settings',
      title: 'Go to Settings',
      category: 'Navigation',
      icon: Settings,
      shortcut: ',',
      run: () => onSelectView('settings')
    },

    // Actions
    {
      id: 'action-theme',
      title: 'Toggle Theme (Dark / Light)',
      category: 'Actions',
      icon: Sun,
      run: onToggleTheme
    },
    {
      id: 'action-voice',
      title: 'Toggle Omni Voice Real-Time Mode',
      category: 'Actions',
      icon: Mic,
      run: onToggleVoice
    },
    {
      id: 'action-vision',
      title: 'Toggle Screen Vision Automation (xcap)',
      category: 'Actions',
      icon: Eye,
      run: onToggleVision
    },
    {
      id: 'action-clear',
      title: 'Clear Active Chat Session',
      category: 'Actions',
      icon: Trash2,
      run: onClearChat
    }
  ];

  const filteredCommands = commands.filter((cmd) =>
    cmd.title.toLowerCase().includes(query.toLowerCase()) ||
    cmd.category.toLowerCase().includes(query.toLowerCase())
  );

  useEffect(() => {
    if (isOpen) {
      setQuery('');
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [isOpen]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % (filteredCommands.length || 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev - 1 + filteredCommands.length) % (filteredCommands.length || 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (filteredCommands[selectedIndex]) {
        filteredCommands[selectedIndex].run();
        onClose();
      }
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    }
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-24 p-4 bg-black/60 backdrop-blur-sm animate-in fade-in duration-100"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xl bg-[var(--bg-surface-elevated)] border border-[var(--border-subtle)] rounded-2xl shadow-2xl overflow-hidden flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Search Input Bar */}
        <div className="flex items-center gap-3 px-4 py-3.5 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <Search size={16} className="text-[var(--text-muted)] shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Type a command or search..."
            className="w-full bg-transparent text-[14px] text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none"
          />
          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-[var(--radius-xs)] bg-[var(--bg-hover)] text-[var(--text-muted)] border border-[var(--border-subtle)] shrink-0">
            ESC
          </span>
        </div>

        {/* Results List */}
        <div className="max-h-[340px] overflow-y-auto p-1.5 space-y-0.5">
          {filteredCommands.length === 0 ? (
            <div className="px-4 py-8 text-center text-[13px] text-[var(--text-muted)]">
              No matching commands found.
            </div>
          ) : (
            filteredCommands.map((cmd, idx) => {
              const Icon = cmd.icon;
              const isSelected = idx === selectedIndex;
              return (
                <div
                  key={cmd.id}
                  onClick={() => {
                    cmd.run();
                    onClose();
                  }}
                  onMouseEnter={() => setSelectedIndex(idx)}
                  className={`flex items-center justify-between px-3 py-2 rounded-[var(--radius-sm)] text-[13px] cursor-pointer transition-colors ${
                    isSelected
                      ? 'bg-[var(--accent-primary)] text-[var(--text-inverse)]'
                      : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <Icon size={15} className={isSelected ? 'text-[var(--text-inverse)]' : 'text-[var(--text-muted)]'} />
                    <span className="font-medium">{cmd.title}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`text-[10px] uppercase tracking-wider ${
                        isSelected ? 'text-[var(--text-inverse)]/80' : 'text-[var(--text-muted)]'
                      }`}
                    >
                      {cmd.category}
                    </span>
                    {cmd.shortcut && (
                      <span
                        className={`text-[10px] font-mono px-1 rounded ${
                          isSelected ? 'bg-[var(--text-inverse)]/15 text-[var(--text-inverse)]' : 'bg-[var(--bg-surface)] text-[var(--text-muted)]'
                        }`}
                      >
                        ⌘{cmd.shortcut}
                      </span>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Footer info */}
        <div className="px-4 py-2 bg-[var(--bg-surface)] border-t border-[var(--border-subtle)] flex items-center justify-between text-[11px] text-[var(--text-muted)]">
          <span>Navigate with ↑ and ↓</span>
          <span>Select with ↵ Enter</span>
        </div>
      </div>
    </div>
  );
}
