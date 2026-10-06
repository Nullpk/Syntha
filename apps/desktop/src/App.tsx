import React, { useState, useEffect } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { Settings, MessageSquare, Briefcase, Activity, Search, Command, Menu, Cpu, Book, Wrench, Folder, FileText } from 'lucide-react';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

function SidebarItem({ icon: Icon, label, active = false }: { icon: React.ElementType, label: string, active?: boolean }) {
  return (
    <button
      className={cn(
        "flex items-center gap-3 w-full px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-200",
        active 
          ? "bg-primary/10 text-primary" 
          : "text-textMuted hover:bg-surfaceHighlight hover:text-text"
      )}
    >
      <Icon size={18} className={active ? "text-primary" : "text-textMuted"} />
      {label}
    </button>
  );
}

export default function App() {
  const [conversations, setConversations] = useState<string[]>([]);
  const [inputValue, setInputValue] = useState("");
  const [indexing, setIndexing] = useState(false);
  const [ragStatus, setRagStatus] = useState("Ready");

  useEffect(() => {
    invoke<string[]>('get_conversations').then(setConversations).catch(console.error);
  }, []);

  const handleIndex = async () => {
    setIndexing(true);
    setRagStatus("Indexing workspace...");
    try {
      // Mock path for demonstration
      const res: any = await invoke('index_directory', { 
        request: { directory_path: "./src" } 
      });
      setRagStatus(`Indexed ${res.chunks_indexed} chunks`);
    } catch (e) {
      console.error(e);
      setRagStatus("Failed to index");
    }
    setIndexing(false);
  };

  return (
    <div className="flex h-screen w-screen bg-background text-text overflow-hidden font-sans">
      
      {/* SIDEBAR */}
      <aside className="w-64 flex flex-col border-r border-surfaceHighlight bg-surface/50 backdrop-blur-xl">
        <div className="p-4 flex items-center gap-2 border-b border-surfaceHighlight">
          <div className="w-8 h-8 rounded-md bg-gradient-to-br from-primary to-blue-700 flex items-center justify-center shadow-lg shadow-primary/20">
            <Cpu size={20} className="text-white" />
          </div>
          <span className="font-semibold text-lg tracking-wide">Nexus AI</span>
        </div>
        
        <div className="flex-1 overflow-y-auto p-3 space-y-1">
          <div className="text-xs font-semibold text-textMuted uppercase tracking-wider mb-2 mt-4 px-3">Primary</div>
          <SidebarItem icon={MessageSquare} label="Chats" active />
          <SidebarItem icon={Briefcase} label="Projects" />
          <SidebarItem icon={Cpu} label="Agents" />
          
          <div className="text-xs font-semibold text-textMuted uppercase tracking-wider mb-2 mt-6 px-3">Knowledge</div>
          <SidebarItem icon={Book} label="Memory" />
          <SidebarItem icon={Wrench} label="Skills & MCP" />
        </div>

        <div className="p-3 border-t border-surfaceHighlight">
          <SidebarItem icon={Settings} label="Settings" />
        </div>
      </aside>

      {/* MAIN CONTENT AREA */}
      <main className="flex-1 flex flex-col min-w-0 bg-background relative">
        {/* HEADER */}
        <header className="h-14 border-b border-surfaceHighlight flex items-center justify-between px-6 bg-background/80 backdrop-blur-md sticky top-0 z-10">
          <div className="flex items-center gap-4">
            <button className="p-2 -ml-2 rounded-md text-textMuted hover:bg-surfaceHighlight transition-colors">
              <Menu size={20} />
            </button>
            <div className="flex items-center gap-2 text-sm text-textMuted bg-surface px-3 py-1.5 rounded-full border border-surfaceHighlight shadow-inner">
              <span className="w-2 h-2 rounded-full bg-green-500 animate-pulse"></span>
              Local AI Ready
            </div>
            
            <button 
              onClick={handleIndex}
              disabled={indexing}
              className="flex items-center gap-2 text-xs bg-primary/20 text-primary px-3 py-1.5 rounded-md hover:bg-primary/30 transition-colors disabled:opacity-50"
            >
              <Folder size={14} />
              <span>{indexing ? 'Indexing...' : 'Index Workspace'}</span>
            </button>
          </div>
          
          <div className="flex items-center gap-4">
            <button className="flex items-center gap-2 text-xs text-textMuted bg-surface px-3 py-1.5 rounded-md border border-surfaceHighlight hover:bg-surfaceHighlight transition-colors">
              <Command size={14} />
              <span>Global Command</span>
            </button>
          </div>
        </header>

        {/* CHAT AREA */}
        <div className="flex-1 overflow-y-auto p-6 flex flex-col items-center">
          
          {/* Welcome Screen / Empty State */}
          <div className="flex-1 flex flex-col items-center justify-center max-w-2xl w-full text-center space-y-6 opacity-80 animate-in fade-in zoom-in duration-700">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-primary/20 to-blue-500/10 flex items-center justify-center shadow-[0_0_50px_-12px_rgba(59,130,246,0.5)]">
              <Cpu size={32} className="text-primary" />
            </div>
            <h1 className="text-3xl font-light tracking-tight text-white">How can I help you today?</h1>
            <p className="text-textMuted text-sm max-w-md">
              I am your personal AI operating system. I can manage your projects, run terminal commands, control your browser, and remember your preferences.
            </p>
            
            <div className="flex flex-wrap justify-center gap-3 mt-8">
              {['Analyze my screen', 'Summarize recent commits', 'Organize files', 'Check database status'].map((suggestion, i) => (
                <button key={i} className="px-4 py-2 rounded-full bg-surface border border-surfaceHighlight text-xs text-textMuted hover:text-text hover:border-primary/50 transition-all">
                  {suggestion}
                </button>
              ))}
            </div>
          </div>

        </div>

        {/* INPUT AREA */}
        <div className="p-6 pt-0">
          <div className="max-w-3xl mx-auto">
            <div className="relative group">
              <div className="absolute -inset-0.5 bg-gradient-to-r from-primary to-blue-600 rounded-xl blur opacity-20 group-hover:opacity-40 transition duration-500"></div>
              <div className="relative flex items-center bg-surface border border-surfaceHighlight rounded-xl overflow-hidden shadow-2xl focus-within:border-primary/50 transition-colors">
                <input
                  type="text"
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  placeholder="Ask Nexus AI or type '/' for commands..."
                  className="flex-1 bg-transparent px-4 py-4 text-sm outline-none placeholder:text-textMuted/70"
                />
                <div className="pr-4 flex items-center gap-2">
                  <button className="p-2 text-textMuted hover:text-text hover:bg-surfaceHighlight rounded-md transition-colors">
                    <Search size={18} />
                  </button>
                </div>
              </div>
            </div>
            <div className="mt-3 flex items-center justify-between text-[11px] text-textMuted px-2">
              <div className="flex items-center gap-3">
                <span className="flex items-center gap-1"><Command size={10} /> + Enter to send</span>
              </div>
              <div className="flex items-center gap-2">
                <span>Model: Llama 3.2 8B</span>
                <span className="px-1.5 py-0.5 rounded-sm bg-surfaceHighlight text-text">Local</span>
              </div>
            </div>
          </div>
        </div>
      </main>

      {/* RIGHT CONTEXT PANEL */}
      <aside className="w-72 flex flex-col border-l border-surfaceHighlight bg-surface/30 backdrop-blur-md hidden xl:flex">
        <div className="p-4 border-b border-surfaceHighlight flex items-center gap-2">
          <Activity size={16} className="text-textMuted" />
          <span className="text-sm font-medium">Context & Activity</span>
        </div>
        <div className="flex-1 overflow-y-auto p-4">
          <div className="space-y-6">
            <div>
              <h3 className="text-xs font-semibold text-textMuted uppercase tracking-wider mb-3">Knowledge Graph</h3>
              <div className="text-sm p-3 rounded-md bg-surface border border-surfaceHighlight text-green-400 font-mono text-xs shadow-sm flex items-center gap-2">
                <FileText size={14} />
                {ragStatus}
              </div>
            </div>
            
            <div>
              <h3 className="text-xs font-semibold text-textMuted uppercase tracking-wider mb-3">Active DB Connections</h3>
              {conversations.map((c, i) => (
                <div key={i} className="text-sm p-3 rounded-md bg-surface border border-surfaceHighlight text-green-400 font-mono text-xs shadow-sm">
                  ✓ {c}
                </div>
              ))}
            </div>
            
            <div>
              <h3 className="text-xs font-semibold text-textMuted uppercase tracking-wider mb-3">Recent Memory</h3>
              <div className="space-y-2">
                <div className="p-3 rounded-md bg-surface/50 border border-surfaceHighlight text-xs text-textMuted line-clamp-2">
                  User prefers dark themes and Tailwind CSS for styling applications.
                </div>
              </div>
            </div>
          </div>
        </div>
      </aside>

    </div>
  );
}
