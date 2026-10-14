import React, { useState, useEffect } from 'react';
import { 
  BrainCircuit, 
  Search, 
  Plus, 
  Trash2, 
  RefreshCw, 
  BookOpen, 
  Share2, 
  Tag, 
  Clock,
  ShieldCheck
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { Modal } from '../../components/ui/Modal';

interface MemoryItem {
  id: string;
  scope: 'WORKING' | 'EPISODIC' | 'SEMANTIC' | 'PROCEDURAL';
  content: string;
  context?: string;
  created_at?: number;
  confidence?: number;
}

export function MemoryView() {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeScope, setActiveScope] = useState<string>('ALL');
  const [isLoading, setIsLoading] = useState(false);
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [newContent, setNewContent] = useState('');
  const [newScope, setNewScope] = useState<'WORKING' | 'EPISODIC' | 'SEMANTIC' | 'PROCEDURAL'>('SEMANTIC');
  const [newContext, setNewContext] = useState('');

  const fetchMemories = async () => {
    setIsLoading(true);
    try {
      const endpoint = searchQuery.trim()
        ? `http://127.0.0.1:8000/memory/search?query=${encodeURIComponent(searchQuery)}`
        : 'http://127.0.0.1:8000/memory/list';
      const res = await fetch(endpoint);
      if (res.ok) {
        const data = await res.json();
        setMemories(data.memories || []);
      }
    } catch (e) {
      console.warn('Memory fetch offline', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchMemories();
  }, [searchQuery]);

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContent.trim()) return;
    try {
      const res = await fetch('http://127.0.0.1:8000/memory/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          content: newContent,
          scope: newScope,
          context: newContext
        })
      });
      if (res.ok) {
        setNewContent('');
        setNewContext('');
        setIsAddModalOpen(false);
        fetchMemories();
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleDeleteMemory = async (id: string) => {
    try {
      await fetch(`http://127.0.0.1:8000/memory/${id}`, { method: 'DELETE' });
      fetchMemories();
    } catch (e) {
      console.error(e);
    }
  };

  const filtered = memories.filter((m) => {
    if (activeScope !== 'ALL' && m.scope !== activeScope) return false;
    return true;
  });

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top Header */}
      <div className="h-auto min-h-12 py-2 px-3 sm:px-6 border-b border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2 bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-2 sm:gap-3">
          <h2 className="nexus-h2 text-[14px] sm:text-[15px]">Multi-Tier Memory & Knowledge Graph</h2>
          <Badge variant="neutral" size="sm">
            {memories.length} Entries
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
          {/* Scope Filters */}
          <div className="flex items-center gap-0.5 sm:gap-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] p-0.5 text-[10px] sm:text-[11px] overflow-x-auto">
            {['ALL', 'WORKING', 'EPISODIC', 'SEMANTIC', 'PROCEDURAL'].map((scope) => (
              <button
                key={scope}
                onClick={() => setActiveScope(scope)}
                className={`px-1.5 sm:px-2 py-0.5 rounded-[var(--radius-xs)] font-medium capitalize transition-colors whitespace-nowrap ${
                  activeScope === scope
                    ? 'bg-[var(--accent-primary)] text-white'
                    : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                }`}
              >
                {scope.toLowerCase()}
              </button>
            ))}
          </div>

          <Button
            variant="primary"
            size="sm"
            icon={<Plus size={13} />}
            onClick={() => setIsAddModalOpen(true)}
          >
            Add Memory
          </Button>

          <Button
            variant="ghost"
            size="sm"
            icon={<RefreshCw size={13} className={isLoading ? 'animate-spin' : ''} />}
            onClick={fetchMemories}
            title="Refresh"
          />
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-5xl mx-auto space-y-6">
          {/* Search bar */}
          <div className="relative">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search facts, semantic memories, or procedural skills..."
              className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] py-2 px-3 pl-9 outline-none focus:border-[var(--accent-primary)]"
            />
            <Search size={14} className="absolute left-3 top-3 text-[var(--text-muted)]" />
          </div>

          {/* Cards Grid */}
          {filtered.length === 0 ? (
            <Card className="p-12 text-center text-[13px] text-[var(--text-muted)] space-y-2">
              <BrainCircuit size={28} className="mx-auto text-[var(--text-muted)] opacity-50" />
              <div className="font-medium text-[var(--text-secondary)]">No memory records found</div>
              <p className="text-[12px] max-w-sm mx-auto">
                Memories are automatically consolidated from completed tasks and verified trajectories, or can be added manually.
              </p>
            </Card>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {filtered.map((item) => (
                <Card key={item.id} className="p-4 space-y-2.5 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <Badge variant={item.scope === 'SEMANTIC' ? 'accent' : 'neutral'} size="sm">
                        {item.scope}
                      </Badge>
                      <button
                        onClick={() => handleDeleteMemory(item.id)}
                        className="text-[var(--text-muted)] hover:text-[var(--status-error)] transition-colors p-1"
                        title="Delete memory record"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                    <p className="text-[13px] text-[var(--text-primary)] leading-relaxed select-text font-normal">
                      {item.content}
                    </p>
                  </div>

                  {item.context && (
                    <div className="pt-2 border-t border-[var(--border-subtle)] text-[11px] text-[var(--text-muted)] font-mono truncate">
                      Context: {item.context}
                    </div>
                  )}
                </Card>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Add Memory Modal */}
      <Modal
        isOpen={isAddModalOpen}
        onClose={() => setIsAddModalOpen(false)}
        title="Add Knowledge Memory"
        description="Persist verified information into Nexus multi-tier memory."
      >
        <form onSubmit={handleAddMemory} className="space-y-4">
          <div>
            <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1">
              Memory Content / Fact
            </label>
            <textarea
              rows={3}
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
              placeholder="e.g. Nexus uses AES-128 Fernet with PBKDF2 for end-to-end memory encryption."
              className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2.5 outline-none focus:border-[var(--accent-primary)] placeholder-[var(--text-muted)]"
              required
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1">
                Memory Scope
              </label>
              <select
                value={newScope}
                onChange={(e) => setNewScope(e.target.value as any)}
                className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2 outline-none"
              >
                <option value="WORKING">Working (Session Transient)</option>
                <option value="EPISODIC">Episodic (Task History)</option>
                <option value="SEMANTIC">Semantic (Verified Facts)</option>
                <option value="PROCEDURAL">Procedural (Executable Skills)</option>
              </select>
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1">
                Context Tag
              </label>
              <input
                type="text"
                value={newContext}
                onChange={(e) => setNewContext(e.target.value)}
                placeholder="e.g. security, architecture"
                className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2 outline-none placeholder-[var(--text-muted)]"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-[var(--border-subtle)]">
            <Button variant="ghost" size="sm" type="button" onClick={() => setIsAddModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit">
              Save Memory
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
