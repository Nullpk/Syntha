import React, { useState, useEffect, useRef } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { Home, Clock, User, Plus, Search, Command, Menu, Cpu, Book, Wrench, Folder, FileText, X, Minus, Square, Mic, MicOff, MoreHorizontal, MessageSquare, ChevronDown, Activity, BrainCircuit, Eye, EyeOff } from 'lucide-react';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

function PrimaryRailItem({ icon: Icon, label, active = false, onClick }: { icon: React.ElementType, label?: string, active?: boolean, onClick?: () => void }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "py-3 w-full rounded flex flex-col items-center justify-center border-l-2 outline-none gap-1.5 transition-colors",
        active ? "border-primary text-primary bg-primary/10" : "border-transparent text-textMuted hover:text-white hover:bg-surfaceHighlight/50"
      )}
    >
      <Icon size={18} strokeWidth={1.5} />
      {label && <span className="text-[9px] font-medium tracking-wide uppercase">{label}</span>}
    </button>
  );
}

function SidebarSection({ title, children, defaultExpanded = true }: { title: string, children: React.ReactNode, defaultExpanded?: boolean }) {
  const [isExpanded, setIsExpanded] = React.useState(defaultExpanded);
  
  return (
    <div className="mb-6">
      <div 
        className="flex items-center gap-1.5 text-[11px] font-semibold text-textMuted px-2 mb-2 cursor-pointer hover:text-white select-none transition-colors"
        onClick={() => setIsExpanded(!isExpanded)}
      >
        <ChevronDown size={12} className={cn("transition-transform duration-200", !isExpanded && "-rotate-90")} />
        <h3>{title}</h3>
      </div>
      {isExpanded && (
        <div className="space-y-0.5 animate-in fade-in slide-in-from-top-1 duration-200">
          {children}
        </div>
      )}
    </div>
  );
}

function SidebarItem({ icon: Icon, label, active = false, onClick }: { icon: React.ElementType, label: string, active?: boolean, onClick?: () => void }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex items-center gap-2.5 w-full px-3 py-1.5 text-[12px] font-medium transition-colors duration-200 border-l-2 outline-none",
        active 
          ? "border-primary bg-surfaceHighlight/30 text-white" 
          : "border-transparent text-textMuted hover:bg-surfaceHighlight/20 hover:text-white"
      )}
    >
      {Icon && <Icon size={14} className={cn(active ? "text-primary" : "text-textMuted")} strokeWidth={1.5} />}
      <span className="truncate">{label}</span>
    </button>
  );
}

export default function App() {
  const [conversations, setConversations] = useState<string[]>([]);
  const [inputValue, setInputValue] = useState("");
  const [indexing, setIndexing] = useState(false);
  const [ragStatus, setRagStatus] = useState("Ready");
  const [isRecording, setIsRecording] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [artbloomApiKey, setArtbloomApiKey] = useState("");
  const [geminiApiKey, setGeminiApiKey] = useState("");
  const [activeProvider, setActiveProvider] = useState("openai");
  const [activeRail, setActiveRail] = useState("explorer");
  const [activeView, setActiveView] = useState("chat");
  const [activeProject, setActiveProject] = useState("Active Session");
  const [isOmniModeActive, setIsOmniModeActive] = useState(false);
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isRightSidebarOpen, setIsRightSidebarOpen] = useState(true);
  const [isVisionEnabled, setIsVisionEnabled] = useState(false);
  
  type Message = { role: string; content: string };
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  
  const [forgeStats, setForgeStats] = useState({
    total_examples: 1402,
    current_loss: 0.842,
    intelligence_score: 42,
    recent_activity: [
      { topic: 'Converting CSV to nested JSON', source: 'OpenAI (GPT-4o)', time: '2 mins ago' },
      { topic: 'Resolving React Hooks dependency loop', source: 'OpenAI (GPT-4o)', time: '1 hour ago' }
    ] as any[]
  });

  useEffect(() => {
    invoke<string[]>('get_conversations').then(setConversations).catch(console.error);
    
    // Load config and sync with backend
    const savedKey = localStorage.getItem("OPENAI_API_KEY");
    const savedArtbloomKey = localStorage.getItem("ARTBLOOM_API_KEY");
    const savedGeminiKey = localStorage.getItem("GEMINI_API_KEY");
    const savedProvider = localStorage.getItem("ACTIVE_PROVIDER") || "openai";
    
    setActiveProvider(savedProvider);
    
    if (savedKey) setApiKey(savedKey);
    if (savedArtbloomKey) setArtbloomApiKey(savedArtbloomKey);
    if (savedGeminiKey) setGeminiApiKey(savedGeminiKey);
    
    fetch("http://127.0.0.1:8000/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ 
        openai_api_key: savedKey || undefined,
        artbloom_api_key: savedArtbloomKey || undefined,
        gemini_api_key: savedGeminiKey || undefined
      })
    }).catch(console.error);
  }, []);

  useEffect(() => {
    if (activeView === 'forge') {
      fetch("http://127.0.0.1:8000/forge/stats")
        .then(res => res.json())
        .then(data => {
          if (data && data.total_examples !== undefined) {
            setForgeStats(data);
          }
        })
        .catch(console.error);
    }
  }, [activeView]);

  useEffect(() => {
    invoke('toggle_vision', { enabled: isVisionEnabled }).catch(console.error);
  }, [isVisionEnabled]);

  const handleIndex = async () => {
    setIndexing(true);
    setRagStatus("Indexing workspace...");
    try {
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

  const handleSendMessage = async (e?: React.KeyboardEvent | React.FormEvent | any, overrideMessage?: string) => {
    if (e && e.key && e.key !== 'Enter') return;
    const userMessage = overrideMessage || inputValue.trim();
    if (!userMessage || isLoading) return;

    if (!overrideMessage) setInputValue("");
    setMessages(prev => [...prev, { role: 'user', content: userMessage }]);
    setIsLoading(true);

    try {
      const response: any = await invoke('agent_chat', {
        request: {
          user_message: userMessage,
          provider_id: activeProvider,
          session_history: messages,
          training_mode: isVisionEnabled
        }
      });
      
      const responseContent = typeof response === 'string' 
        ? response 
        : (response.content || JSON.stringify(response));
        
      setMessages(prev => [...prev, { role: 'assistant', content: responseContent }]);
    } catch (e: any) {
      console.error(e);
      setMessages(prev => [...prev, { role: 'assistant', content: `Error: ${e.toString()}` }]);
    } finally {
      setIsLoading(false);
    }
  };

  const saveSettings = async () => {
    localStorage.setItem("OPENAI_API_KEY", apiKey);
    localStorage.setItem("ARTBLOOM_API_KEY", artbloomApiKey);
    localStorage.setItem("GEMINI_API_KEY", geminiApiKey);
    localStorage.setItem("ACTIVE_PROVIDER", activeProvider);
    
    try {
      await fetch("http://127.0.0.1:8000/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          openai_api_key: apiKey,
          artbloom_api_key: artbloomApiKey,
          gemini_api_key: geminiApiKey
        })
      });
      setActiveView('chat');
    } catch (e) {
      console.error("Failed to save config to backend", e);
    }
  };

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<BlobPart[]>([]);

  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];
      
      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };
      
      mediaRecorder.onstop = async () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        const formData = new FormData();
        formData.append('file', audioBlob, 'audio.webm');
        
        try {
          const res = await fetch("http://127.0.0.1:8000/voice/transcribe", {
            method: "POST",
            body: formData
          });
          const data = await res.json();
          if (data.text) {
             setInputValue(data.text);
             // Optionally auto-send
             // setTimeout(() => handleSendMessage({ key: 'Enter' } as any), 100);
          }
        } catch(e) {
          console.error("Transcribe failed", e);
          setInputValue("");
        }
        
        // Cleanup microphone stream
        stream.getTracks().forEach(track => track.stop());
      };
      
      mediaRecorder.start();
      setIsRecording(true);
      setInputValue("🎤 Listening...");
    } catch(e) {
      console.error("Microphone access denied", e);
      setInputValue("Microphone access denied.");
      setTimeout(() => setInputValue(""), 2000);
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
      setInputValue("Processing audio...");
    }
  };

  const appWindow = getCurrentWindow();

  return (
    <div className="flex h-screen w-screen bg-background text-text overflow-hidden font-sans">
      
      {isSidebarOpen && (
        <aside className="w-60 flex flex-col bg-surface border-r border-border shrink-0">
          <div data-tauri-drag-region className="h-12 px-4 flex items-center justify-between select-none border-b border-transparent">
            <div className="flex items-center gap-1.5 text-[13px] font-semibold text-text tracking-wide">
              Nexus<span className="text-primary font-bold">OS</span>
            </div>
            <button onClick={() => setIsSidebarOpen(false)} className="text-textMuted hover:text-white transition-colors">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><line x1="9" y1="3" x2="9" y2="21"></line></svg>
            </button>
          </div>
          
          <div className="flex-1 overflow-y-auto px-2 py-4 flex flex-col gap-1">
            <SidebarItem icon={Plus} label="New chat" onClick={() => setActiveView('chat')} />
            <SidebarItem icon={Search} label="Search" />
            <SidebarItem icon={Cpu} label="Agents" onClick={() => setActiveView('agents')} />
            <SidebarItem icon={Activity} label="The Forge" onClick={() => setActiveView('forge')} />
            <SidebarItem icon={Command} label="MCP" onClick={() => setActiveView('mcp')} />
            
            <div className="mt-6 mb-2 px-2 text-[10px] font-semibold text-textMuted uppercase tracking-wider">Chats</div>
            <SidebarItem icon={MessageSquare} label="Welcome to Nexus AI" active={true} onClick={() => setActiveView('chat')} />
            
            <div className="mt-6 mb-2 px-2 text-[10px] font-semibold text-textMuted uppercase tracking-wider">Projects</div>
            <SidebarItem icon={Folder} label="Nexus AI Core" active={false} onClick={() => { setActiveView('projects'); setActiveProject('Nexus AI Core'); }} />
            <SidebarItem icon={Folder} label="Desktop App (Tauri)" active={false} onClick={() => { setActiveView('projects'); setActiveProject('Desktop App (Tauri)'); }} />
          </div>

          <div className="p-3 border-t border-border flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="w-6 h-6 rounded-full bg-surfaceHighlight flex items-center justify-center text-[9px] font-bold text-text">NA</div>
              <span className="text-xs text-textMuted">Account</span>
            </div>
            <button onClick={() => { setActiveView('settings'); setActiveProject('Settings'); }} className="text-textMuted hover:text-white transition-colors">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 21v-7"></path><path d="M4 10V3"></path><path d="M12 21v-9"></path><path d="M12 8V3"></path><path d="M20 21v-5"></path><path d="M20 12V3"></path><path d="M1 14h6"></path><path d="M9 8h6"></path><path d="M17 16h6"></path></svg>
            </button>
          </div>
        </aside>
      )}

      {/* MAIN WRAPPER */}
      <div className="flex-1 flex flex-col min-w-0 bg-background relative">
        {/* HEADER */}
        <header className="h-12 flex items-center px-4 bg-background shrink-0 z-10 select-none">
          <div className="flex items-center gap-2 text-[10px] font-medium text-textMuted font-mono uppercase tracking-wider">
            {!isSidebarOpen && (
              <button 
                onClick={() => setIsSidebarOpen(true)}
                className="p-1 text-textMuted hover:text-white rounded transition-colors mr-1"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><line x1="9" y1="3" x2="9" y2="21"></line></svg>
              </button>
            )}
            <span>NEXUS</span> <span className="text-border">/</span> <span className="text-text">ACTIVE SESSION</span> <span className="w-1.5 h-1.5 rounded-full bg-red-500 ml-1"></span>
          </div>
          
          <div data-tauri-drag-region className="flex-1 h-full mx-4 cursor-grab active:cursor-grabbing"></div>

          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5">
              <button 
                onClick={() => setIsRightSidebarOpen(!isRightSidebarOpen)} 
                className="p-1.5 text-textMuted hover:text-white border border-[#333] hover:bg-[#2A2A2A] rounded-md transition-colors cursor-pointer mr-2"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><line x1="15" y1="3" x2="15" y2="21"></line></svg>
              </button>
              <button onClick={async () => {
                try {
                  await appWindow.minimize();
                } catch (e) {
                  console.error("Minimize err:", e);
                }
              }} className="p-1.5 text-textMuted hover:text-white rounded transition-colors cursor-pointer">
                <Minus size={14} />
              </button>
              <button onClick={async () => {
                try {
                  const isMax = await appWindow.isMaximized();
                  if (isMax) {
                    await appWindow.unmaximize();
                  } else {
                    await appWindow.maximize();
                  }
                } catch (e) {
                  console.error("Maximize err:", e);
                }
              }} className="p-1.5 text-textMuted hover:text-white rounded transition-colors cursor-pointer">
                <Square size={12} />
              </button>
              <button onClick={async () => {
                try {
                  await appWindow.close();
                } catch (e) {
                  console.error("Close err:", e);
                }
              }} className="p-1.5 text-textMuted hover:bg-red-500/20 hover:text-red-500 rounded transition-colors cursor-pointer">
                <X size={14} />
              </button>
            </div>
          </div>
        </header>

        <div className="flex-1 flex min-h-0 overflow-hidden">
          {/* MAIN CONTENT AREA */}
          <main className="flex-1 flex flex-col relative overflow-y-auto">
          {activeView === 'chat' && (
            <>
            {/* CHAT AREA */}
            <div className="flex-1 overflow-y-auto px-10 py-6 flex flex-col items-center">
              
              {messages.length === 0 ? (
                /* Welcome Screen / Empty State */
                <div className="flex-1 flex flex-col items-center justify-center max-w-2xl w-full text-center space-y-4">
                  <h1 className="text-[32px] font-medium tracking-tight text-text">How can I help you today?</h1>
                  <p className="text-[#a1a1a1] text-[15px] max-w-md font-light leading-relaxed mb-8">
                    Your personal AI operating system. It manages projects, runs terminal commands, controls your browser, and remembers your preferences.
                  </p>
                  
                  <div className="grid grid-cols-2 gap-3 mt-4 w-full max-w-[600px]">
                    {[
                      { icon: <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect><line x1="8" y1="21" x2="16" y2="21"></line><line x1="12" y1="17" x2="12" y2="21"></line></svg>, label: 'Analyze my screen' },
                      { icon: <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="18" cy="18" r="3"></circle><circle cx="6" cy="6" r="3"></circle><path d="M13 6h3a2 2 0 0 1 2 2v7"></path><line x1="6" y1="9" x2="6" y2="21"></line></svg>, label: 'Summarize recent commits' },
                      { icon: <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>, label: 'Organize files' },
                      { icon: <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><ellipse cx="12" cy="5" rx="9" ry="3"></ellipse><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"></path><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path></svg>, label: 'Check database status' }
                    ].map((item, i) => (
                      <button 
                        key={i} 
                        onClick={() => {
                          setInputValue(item.label);
                          setTimeout(() => handleSendMessage({ key: 'Enter' } as any), 10);
                        }}
                        className="flex items-center gap-3 px-5 py-3.5 rounded-xl border border-[#333] hover:bg-[#2A2A2A] transition-colors text-left text-sm text-[#e0e0e0]"
                      >
                        <span className="text-[#888]">{item.icon}</span>
                        {item.label}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                /* Actual Chat Messages */
                <div className="w-full max-w-3xl space-y-6 pb-20">
                  {messages.map((msg, i) => {
                    // Parse tool requests from AI
                    const hasCommand = msg.role === 'assistant' && msg.content.includes('<RUN_COMMAND>');
                    const hasBrowser = msg.role === 'assistant' && msg.content.includes('<BROWSER_NAVIGATE>');
                    
                    let textContent = msg.content;
                    let commandToRun = "";
                    let browserUrl = "";
                    
                    if (hasCommand) {
                      const match = msg.content.match(/<RUN_COMMAND>(.*?)<\/RUN_COMMAND>/s);
                      if (match) {
                        commandToRun = match[1].trim();
                        textContent = msg.content.replace(/<RUN_COMMAND>.*?<\/RUN_COMMAND>/s, '').trim();
                      }
                    }
                    
                    if (hasBrowser) {
                      const match = msg.content.match(/<BROWSER_NAVIGATE>(.*?)<\/BROWSER_NAVIGATE>/s);
                      if (match) {
                        browserUrl = match[1].trim();
                        textContent = msg.content.replace(/<BROWSER_NAVIGATE>.*?<\/BROWSER_NAVIGATE>/s, '').trim();
                      }
                    }

                    return (
                      <div key={i} className={cn("flex w-full flex-col gap-2 mb-6", msg.role === 'user' ? "items-end" : "items-start")}>
                        {textContent && (
                          <div className={cn(
                            "max-w-[90%] text-[13px] leading-relaxed",
                            msg.role === 'user' 
                              ? "border border-border bg-surfaceHighlight/30 text-text px-4 py-3 rounded-md shadow-sm" 
                              : "bg-transparent text-textMuted px-2 py-2 whitespace-pre-wrap font-mono"
                          )}>
                            {textContent}
                          </div>
                        )}
                        
                        {/* Tool Confirmation Cards */}
                        {(commandToRun || browserUrl) && (
                          <div className="max-w-[85%] w-full bg-surface border border-border rounded-md p-3 shadow-sm animate-in fade-in slide-in-from-bottom-2">
                            <div className="flex items-center gap-2 text-primary mb-2 border-b border-border pb-2">
                              <Wrench size={14} />
                              <span className="text-[11px] font-mono uppercase tracking-wider">System Execution Request</span>
                            </div>
                            <div className="bg-background rounded px-3 py-2 font-mono text-[11px] text-textMuted mb-3 overflow-x-auto border border-border">
                              {commandToRun ? `> ${commandToRun}` : `GET ${browserUrl}`}
                            </div>
                            <div className="flex gap-2">
                              <button 
                                onClick={async () => {
                                   // Handle approval
                                   setMessages(prev => [...prev, { role: 'assistant', content: `[User Approved Action]` }]);
                                   setIsLoading(true);
                                   try {
                                     let resultText = "";
                                     if (commandToRun) {
                                       const res: any = await invoke('computer_action', { request: { action: 'shell', command: commandToRun } });
                                       resultText = `Command output:\n${res.result || 'Success'}`;
                                     } else if (browserUrl) {
                                       const res: any = await invoke('browser_action', { request: { action: 'navigate', url: browserUrl } });
                                       resultText = `Browser status:\n${res.message || 'Navigated'}`;
                                     }
                                     
                                     // Auto send result back
                                     handleSendMessage({ key: 'Enter', type: 'mock' } as any, resultText);
                                   } catch (e) {
                                     setIsLoading(false);
                                     setMessages(prev => [...prev, { role: 'system', content: `Action failed: ${e}` }]);
                                   }
                                }}
                                className="px-3 py-1.5 bg-primary/10 text-primary border border-primary/20 rounded text-[11px] font-medium hover:bg-primary/20 transition-colors"
                              >
                                Approve & Execute
                              </button>
                              <button 
                                onClick={() => {
                                  setMessages(prev => [...prev, { role: 'user', content: `I denied the request to run that action.` }]);
                                  setTimeout(() => handleSendMessage({ key: 'Enter', type: 'mock' } as any, "I denied the request."), 10);
                                }}
                                className="px-3 py-1.5 bg-background text-textMuted border border-border rounded text-[11px] font-medium hover:text-white transition-colors"
                              >
                                Reject
                              </button>
                            </div>
                          </div>
                        )}
                        
                        {/* Plugin Permission Cards */}
                        {msg.content.includes('<PLUGIN_PERMISSION>') && (
                          <div className="max-w-[85%] w-full bg-red-500/10 border border-red-500/30 rounded-md p-3 shadow-sm animate-in fade-in slide-in-from-bottom-2 mt-2">
                            <div className="flex items-center gap-2 text-red-400 mb-2 border-b border-red-500/20 pb-2">
                              <Cpu size={14} />
                              <span className="text-[11px] font-mono uppercase tracking-wider">Plugin Permission Request</span>
                            </div>
                            <div className="text-[11px] text-textMuted mb-3">
                              A third-party plugin is requesting elevated OS permissions:
                            </div>
                            <div className="bg-background rounded px-3 py-2 font-mono text-[11px] text-red-400/80 mb-3 overflow-x-auto border border-red-500/20">
                              filesystem.write.recursive
                            </div>
                            <div className="flex gap-2">
                              <button className="px-3 py-1.5 bg-red-500/20 text-red-400 border border-red-500/30 rounded text-[11px] font-medium hover:bg-red-500/30 transition-colors">
                                Grant Permission
                              </button>
                              <button className="px-3 py-1.5 bg-background text-textMuted border border-border rounded text-[11px] font-medium hover:text-white transition-colors">
                                Deny
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                  {isLoading && (
                    <div className="flex w-full justify-start">
                      <div className="max-w-[85%] rounded-2xl px-5 py-3.5 text-[15px] bg-surface border border-surfaceHighlight text-textMuted flex items-center gap-2">
                        <span className="w-1.5 h-1.5 bg-primary rounded-full animate-bounce"></span>
                        <span className="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style={{ animationDelay: "150ms" }}></span>
                        <span className="w-1.5 h-1.5 bg-primary rounded-full animate-bounce" style={{ animationDelay: "300ms" }}></span>
                      </div>
                    </div>
                  )}
                </div>
              )}

            </div>

            {/* INPUT AREA */}
            <div className="p-6 pt-0 flex justify-center bg-background z-10 relative">
              <div className="w-full max-w-[800px] relative mt-6">
                <div className="bg-[#202020] border border-[#333] rounded-2xl overflow-hidden flex flex-col transition-colors">
                  <input
                    type="text"
                    value={inputValue}
                    onChange={(e) => setInputValue(e.target.value)}
                    onKeyDown={handleSendMessage}
                    placeholder="Initialize task..."
                    className="w-full bg-transparent px-5 py-4 text-[14px] outline-none placeholder:text-[#666] text-[#e0e0e0]"
                  />
                  <div className="px-3 pb-3 pt-1 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <button className="p-1 text-[#666] hover:text-[#e0e0e0] rounded transition-colors ml-1">
                        <Plus size={16} />
                      </button>
                      <button className="flex items-center gap-1.5 px-2 py-1 rounded text-[#e0e0e0] text-[13px] hover:bg-[#333] transition-colors">
                        <span className="w-1.5 h-1.5 rounded-full bg-red-500"></span>
                        Autonomous
                      </button>
                      
                      <button 
                        onClick={() => {
                          const providers = ['nullpk', 'openai', 'ollama', 'artbloom', 'gemini'];
                          const nextIdx = (providers.indexOf(activeProvider) + 1) % providers.length;
                          setActiveProvider(providers[nextIdx]);
                        }}
                        className="flex items-center gap-1 px-2 py-1 rounded text-[#e0e0e0] text-[13px] hover:bg-[#333] transition-colors"
                      >
                        {activeProvider === 'openai' ? 'OpenAI' : activeProvider === 'nullpk' ? 'Nullpk' : activeProvider.charAt(0).toUpperCase() + activeProvider.slice(1)} <ChevronDown size={14} className="text-[#666]" />
                      </button>

                      <button 
                        onClick={() => setIsOmniModeActive(!isOmniModeActive)}
                        className={cn(
                          "flex items-center px-2 py-1 rounded text-[13px] transition-colors",
                          isOmniModeActive
                            ? "bg-[#333] text-white"
                            : "text-[#e0e0e0] hover:bg-[#333]"
                        )}
                      >
                        Omni
                      </button>

                      <button 
                        onClick={() => setIsVisionEnabled(!isVisionEnabled)}
                        className={cn(
                          "flex items-center gap-1.5 px-2 py-1 rounded text-[13px] transition-colors ml-1",
                          isVisionEnabled
                            ? "bg-primary/20 text-primary font-medium"
                            : "text-[#e0e0e0] hover:bg-[#333]"
                        )}
                        title="Toggle Background Behavioral Cloning (The Forge)"
                      >
                        {isVisionEnabled ? <BrainCircuit size={14} className="animate-pulse" /> : <BrainCircuit size={14} className="text-[#666]" />}
                        Training Mode
                      </button>
                    </div>
                    
                    <div className="flex items-center gap-3 pr-1">
                      <button 
                        onClick={() => {
                          if (!isRecording) startRecording();
                          else stopRecording();
                        }}
                        className={cn(
                          "p-1.5 rounded-full transition-colors",
                          isRecording 
                            ? "text-red-500 bg-red-500/10" 
                            : "text-[#888] hover:text-[#e0e0e0]"
                        )}
                      >
                        {isRecording ? <MicOff size={16} /> : <Mic size={16} />}
                      </button>
                      <button onClick={handleSendMessage} className="w-7 h-7 bg-red-500/80 hover:bg-red-500 text-white flex items-center justify-center rounded-full transition-colors">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><line x1="12" y1="19" x2="12" y2="5"></line><polyline points="5 12 12 5 19 12"></polyline></svg>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* OMNI MODE OVERLAY */}
            {isOmniModeActive && (
              <div className="absolute inset-0 z-40 bg-background/95 flex flex-col items-center justify-center">
                <div className="flex flex-col items-center gap-8">
                  <div className="relative flex items-center justify-center">
                    {/* Pulsing circles */}
                    <div className="absolute w-32 h-32 rounded-full bg-blue-500/10 animate-ping" style={{ animationDuration: '3s' }}></div>
                    <div className="absolute w-24 h-24 rounded-full bg-blue-500/20 animate-ping" style={{ animationDuration: '2s' }}></div>
                    <div className="relative w-16 h-16 rounded-full bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center shadow-[0_0_40px_-5px_rgba(59,130,246,0.6)]">
                      <Mic size={24} className="text-white animate-pulse" />
                    </div>
                  </div>
                  <div className="text-center">
                    <h2 className="text-2xl font-light text-white mb-2 tracking-wide">Listening...</h2>
                    <p className="text-sm text-blue-400 font-mono">Omni Mode active. Real-time WebRTC audio connected.</p>
                  </div>
                  <button 
                    onClick={() => setIsOmniModeActive(false)}
                    className="px-6 py-2 bg-surface border border-surfaceHighlight rounded-full text-sm hover:bg-surfaceHighlight/50 hover:text-white transition-colors mt-4"
                  >
                    Disconnect
                  </button>
                </div>
              </div>
            )}
          </>
        )}

        {/* FUNCTIONAL PLACEHOLDER VIEWS */}
        {activeView === 'projects' && (
          <div className="flex-1 p-10 animate-in fade-in duration-300">
            <h2 className="text-xl font-medium text-white mb-6">Workspace Projects</h2>
            <div className="grid grid-cols-2 gap-4">
              {['Nexus AI Core', 'Desktop App (Tauri)', 'Client Website A'].map((proj, i) => (
                <div key={i} className="p-4 bg-surface border border-border rounded-lg hover:border-primary/50 transition-colors cursor-pointer" onClick={() => { setActiveProject(proj); setActiveView('chat'); }}>
                  <div className="flex items-center gap-3 mb-2">
                    <Folder className="text-primary" size={20} />
                    <h3 className="font-medium text-white">{proj}</h3>
                  </div>
                  <p className="text-xs text-textMuted font-mono">Last modified: 2 hours ago</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeView === 'agents' && (
          <div className="flex-1 p-10 overflow-y-auto animate-in fade-in duration-300">
            <div className="flex justify-between items-center mb-6">
              <h2 className="text-xl font-medium text-white">Agent Roster</h2>
              <button className="px-4 py-2 bg-primary/20 text-primary border border-primary/30 rounded text-xs font-medium hover:bg-primary/30 transition-colors">
                + Create Custom Skill
              </button>
            </div>
            
            <div className="space-y-4 mb-10">
              {['System Architect', 'Browser Automation', 'Data Analyst'].map((agent, i) => (
                <div key={i} className="p-4 bg-surface border border-border rounded-lg flex justify-between items-center">
                  <div className="flex items-center gap-4">
                    <div className="w-10 h-10 rounded-full bg-primary/20 flex items-center justify-center">
                      <Cpu className="text-primary" size={20} />
                    </div>
                    <div>
                      <h3 className="font-medium text-white">{agent}</h3>
                      <p className="text-xs text-textMuted">Specialized autonomous worker</p>
                    </div>
                  </div>
                  <button onClick={() => setActiveView('chat')} className="px-4 py-2 bg-background border border-border rounded text-xs hover:text-white hover:border-primary/50 transition-colors">Activate</button>
                </div>
              ))}
            </div>

            <h2 className="text-lg font-medium text-white mb-4 border-b border-border pb-2">Community Skills Registry</h2>
            <div className="grid grid-cols-2 gap-4">
              {[
                { name: 'Notion Sync', desc: 'Syncs notes to Notion via API', author: '@community', installed: false },
                { name: 'PR Reviewer', desc: 'Automatically reviews GitHub PRs', author: '@devops', installed: true },
                { name: 'Calendar Agent', desc: 'Manages Google Calendar', author: '@productivity', installed: false }
              ].map((plugin, i) => (
                <div key={i} className="p-4 bg-background border border-border rounded-lg flex flex-col justify-between hover:border-surfaceHighlight transition-colors">
                  <div>
                    <div className="flex justify-between items-start mb-2">
                      <h3 className="font-medium text-white text-sm">{plugin.name}</h3>
                      {plugin.installed ? (
                        <span className="text-[10px] bg-green-500/20 text-green-400 px-2 py-0.5 rounded border border-green-500/30">Installed</span>
                      ) : (
                        <span className="text-[10px] bg-surfaceHighlight/50 text-textMuted px-2 py-0.5 rounded border border-border">Available</span>
                      )}
                    </div>
                    <p className="text-xs text-textMuted mb-2">{plugin.desc}</p>
                    <p className="text-[10px] text-textMuted/50 font-mono">By {plugin.author}</p>
                  </div>
                  {!plugin.installed && (
                    <button className="mt-4 w-full py-1.5 bg-surface border border-border rounded text-xs hover:text-white hover:bg-surfaceHighlight transition-colors">
                      Install Skill
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {activeView === 'forge' && (
          <div className="flex-1 p-10 overflow-y-auto animate-in fade-in duration-300 custom-scrollbar max-w-5xl mx-auto w-full">
            <div className="flex items-center gap-3 mb-10">
              <BrainCircuit className="text-primary" size={28} />
              <h2 className="text-[28px] font-medium text-[#e0e0e0]">The Forge Intelligence</h2>
            </div>
            
            <div className="grid grid-cols-3 gap-6 mb-10">
              <div className="bg-[#191919] border border-[#333] p-5 rounded-xl">
                <p className="text-xs font-semibold text-[#888] uppercase tracking-wider mb-2">Synthetic Examples</p>
                <div className="text-3xl font-light text-white">{forgeStats.total_examples.toLocaleString()}</div>
                <div className="text-[10px] text-green-500 mt-2 font-mono">Live tracking active</div>
              </div>
              <div className="bg-[#191919] border border-[#333] p-5 rounded-xl">
                <p className="text-xs font-semibold text-[#888] uppercase tracking-wider mb-2">Current Loss</p>
                <div className="text-3xl font-light text-white">{forgeStats.current_loss}</div>
                <div className="text-[10px] text-green-500 mt-2 font-mono">Simulated convergence</div>
              </div>
              <div className="bg-[#191919] border border-[#333] p-5 rounded-xl">
                <p className="text-xs font-semibold text-[#888] uppercase tracking-wider mb-2">Intelligence Score</p>
                <div className="text-3xl font-light text-white">{forgeStats.intelligence_score}%</div>
                <div className="text-[10px] text-primary mt-2 font-mono">Autonomy threshold: 85%</div>
              </div>
            </div>

            <section className="mb-10">
              <h3 className="text-sm font-semibold text-[#e0e0e0] mb-4">Distillation Progress</h3>
              <div className="bg-[#191919] border border-[#333] rounded-xl p-6">
                <div className="flex justify-between text-xs text-[#888] mb-2 font-mono">
                  <span>Nullpk Phase 1 (Data Formatting)</span>
                  <span>{forgeStats.intelligence_score}% Complete</span>
                </div>
                <div className="h-1.5 w-full bg-[#222] rounded-full overflow-hidden">
                  <div className="h-full bg-primary rounded-full transition-all duration-1000" style={{ width: `${forgeStats.intelligence_score}%` }}></div>
                </div>
                <p className="text-xs text-[#666] mt-4">
                  The local Nullpk model is currently analyzing {forgeStats.total_examples.toLocaleString()} trajectory paths collected from Cloud Providers to build its initial base knowledge. Background LoRA fine-tuning will trigger once the dataset hits 1,000 examples.
                </p>
              </div>
            </section>

            <section>
              <h3 className="text-sm font-semibold text-[#e0e0e0] mb-4">Recent Learning Activity</h3>
              <div className="border border-[#333] rounded-xl overflow-hidden">
                <table className="w-full text-left text-sm">
                  <thead className="bg-[#191919] border-b border-[#333] text-[#888] text-xs font-semibold uppercase tracking-wider">
                    <tr>
                      <th className="px-6 py-3 font-medium">Trajectory Topic</th>
                      <th className="px-6 py-3 font-medium">Source</th>
                      <th className="px-6 py-3 font-medium text-right">Time</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#333] text-[#e0e0e0]">
                    {forgeStats.recent_activity.length > 0 ? forgeStats.recent_activity.map((row, i) => (
                      <tr key={i} className="hover:bg-[#1a1a1a] transition-colors">
                        <td className="px-6 py-4">{row.topic}</td>
                        <td className="px-6 py-4 text-[#888] font-mono text-xs">{row.source}</td>
                        <td className="px-6 py-4 text-right text-[#666] font-mono text-xs">{row.time}</td>
                      </tr>
                    )) : (
                      <tr>
                        <td colSpan={3} className="px-6 py-8 text-center text-[#666] text-sm">No distillation data collected yet. Use the Cloud models to seed the dataset.</td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}

        {activeView === 'mcp' && (
          <div className="flex-1 p-10 animate-in fade-in duration-300">
            <h2 className="text-xl font-medium text-white mb-6">MCP Server Connections</h2>
            <div className="space-y-3">
              {['Filesystem (stdio)', 'Playwright (stdio)', 'SQLite Database (local)'].map((mcp, i) => (
                <div key={i} className="p-3 bg-surface border border-border rounded-lg flex items-center justify-between font-mono text-sm">
                  <div className="flex items-center gap-3 text-text">
                    <Command className="text-textMuted" size={16} />
                    {mcp}
                  </div>
                  <div className="flex items-center gap-2 text-xs text-green-500">
                    <div className="w-2 h-2 rounded-full bg-green-500"></div> Connected
                  </div>
                </div>
              ))}
            </div>
            <button className="mt-6 px-4 py-2 bg-primary/10 text-primary border border-primary/20 rounded text-xs font-mono hover:bg-primary/20 transition-colors">
              + Connect Server
            </button>
          </div>
        )}

        {activeView === 'settings' && (
          <div className="flex-1 p-10 overflow-y-auto animate-in fade-in duration-300 custom-scrollbar max-w-4xl mx-auto w-full">
            <h2 className="text-[28px] font-medium text-[#e0e0e0] mb-10">System Configuration</h2>
            
            <div className="space-y-12">
              {/* Cloud Providers */}
              <section>
                <h3 className="text-xs font-bold text-[#666] uppercase tracking-widest mb-6 border-b border-[#333] pb-2">Cloud Providers</h3>
                <div className="space-y-6 max-w-2xl">
                  <div>
                    <label className="block text-sm text-[#e0e0e0] font-medium mb-2">OpenAI API Key</label>
                    <input 
                      type="password" 
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      className="w-full bg-transparent border border-[#333] rounded-lg py-2.5 px-4 text-sm text-[#e0e0e0] font-mono focus:outline-none focus:border-[#666] transition-colors placeholder:text-[#444]"
                      placeholder="sk-..."
                    />
                  </div>
                  <div>
                    <label className="block text-sm text-[#e0e0e0] font-medium mb-2">Google Gemini API Key</label>
                    <input 
                      type="password" 
                      value={geminiApiKey}
                      onChange={(e) => setGeminiApiKey(e.target.value)}
                      className="w-full bg-transparent border border-[#333] rounded-lg py-2.5 px-4 text-sm text-[#e0e0e0] font-mono focus:outline-none focus:border-[#666] transition-colors placeholder:text-[#444]"
                      placeholder="AIza..."
                    />
                  </div>
                  <div>
                    <label className="block text-sm text-[#e0e0e0] font-medium mb-2">Artbloom API Key</label>
                    <input 
                      type="password" 
                      value={artbloomApiKey}
                      onChange={(e) => setArtbloomApiKey(e.target.value)}
                      className="w-full bg-transparent border border-[#333] rounded-lg py-2.5 px-4 text-sm text-[#e0e0e0] font-mono focus:outline-none focus:border-[#666] transition-colors placeholder:text-[#444]"
                      placeholder="Artbloom Key..."
                    />
                  </div>
                </div>
              </section>

              {/* The Forge / Local Intelligence */}
              <section>
                <h3 className="text-xs font-bold text-[#666] uppercase tracking-widest mb-6 border-b border-[#333] pb-2">The Forge (Local Engine)</h3>
                <div className="max-w-2xl">
                  <label className="block text-sm text-[#e0e0e0] font-medium mb-2">Active Foundational Model</label>
                  <div className="flex gap-3 mb-3">
                    <input 
                      type="text" 
                      value="Nullpk_v1.gguf"
                      readOnly
                      className="flex-1 bg-[#191919] border border-[#333] rounded-lg py-2.5 px-4 text-sm text-primary font-mono focus:outline-none cursor-default opacity-80"
                    />
                    <button className="px-6 border border-[#333] hover:bg-[#2A2A2A] rounded-lg text-sm text-[#e0e0e0] font-medium transition-colors">
                      Swap
                    </button>
                  </div>
                  <p className="text-sm text-[#888] leading-relaxed">
                    <strong className="text-[#e0e0e0] font-medium">Nullpk</strong> is your "Empty Box" foundational model. As you use the app, it self-trains and distills knowledge from the Cloud Providers you configured above, growing intelligent over time.
                  </p>
                </div>
              </section>

              {/* Advanced */}
              <section>
                <h3 className="text-xs font-bold text-[#666] uppercase tracking-widest mb-6 border-b border-[#333] pb-2">System Integration</h3>
                <div className="flex justify-between items-center max-w-2xl p-4 border border-[#333] rounded-lg">
                  <div>
                    <p className="text-sm text-[#e0e0e0] font-medium">OS Notifications</p>
                    <p className="text-xs text-[#888] mt-1">Enable native system alerts for tasks</p>
                  </div>
                  <button 
                    onClick={async () => {
                      import('@tauri-apps/plugin-notification').then(async ({ isPermissionGranted, requestPermission, sendNotification }) => {
                        let permissionGranted = await isPermissionGranted();
                        if (!permissionGranted) {
                          const permission = await requestPermission();
                          permissionGranted = permission === 'granted';
                        }
                        if (permissionGranted) {
                          sendNotification({ title: 'Nexus AI', body: 'Notifications connected.' });
                        }
                      });
                    }}
                    className="px-4 py-2 border border-[#333] hover:bg-[#2A2A2A] rounded-md text-xs text-[#e0e0e0] font-medium transition-colors"
                  >
                    Test Access
                  </button>
                </div>
              </section>

              <div className="pt-8 pb-10 flex gap-3 max-w-2xl">
                <button 
                  onClick={saveSettings}
                  className="px-6 py-2.5 bg-[#e0e0e0] text-[#111] font-medium rounded-lg hover:bg-white transition-colors"
                >
                  Save Changes
                </button>
                <button 
                  onClick={() => setActiveView('chat')}
                  className="px-6 py-2.5 border border-[#333] text-[#e0e0e0] font-medium rounded-lg hover:bg-[#2A2A2A] transition-colors"
                >
                  Cancel
                </button>
              </div>

            </div>
          </div>
        )}
      </main>

      {/* RIGHT CONTEXT PANEL */}
      {isRightSidebarOpen && (
        <aside className="w-[280px] flex flex-col bg-[#191919] border-l border-[#333] shrink-0">
          <div className="p-4 flex items-center justify-between mt-2">
            <span className="text-[10px] font-bold text-[#666] uppercase tracking-widest font-mono">System Insights</span>
            <X size={14} onClick={() => setIsRightSidebarOpen(false)} className="text-[#666] cursor-pointer hover:text-white" />
          </div>
          
          <div className="flex-1 overflow-y-auto px-4 pb-4 space-y-8">
            <div>
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-semibold text-[#e0e0e0]">Memory</h3>
                <Plus size={14} className="text-[#888] cursor-pointer hover:text-white" />
              </div>
              <div className="space-y-3">
                <div className="flex items-start gap-2 text-[13px] text-[#a0a0a0]">
                  <div className="mt-1.5 w-1 h-1 rounded-full bg-red-500 shrink-0"></div>
                  Requires confirmation for commands.
                </div>
                <div className="flex items-start gap-2 text-[13px] text-[#a0a0a0]">
                  <div className="mt-1.5 w-1 h-1 rounded-full bg-red-500 shrink-0"></div>
                  Prefers dark Titanium OS layout.
                </div>
              </div>
            </div>
            
            <div>
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-semibold text-[#e0e0e0]">Local knowledge</h3>
                <div className="flex items-center gap-1.5 text-[10px] font-semibold text-[#888]">
                  <div className="w-1.5 h-1.5 rounded-full bg-[#2ECC71]"></div> Ready
                </div>
              </div>
              <button onClick={handleIndex} className="w-full py-2 bg-transparent hover:bg-[#222] border border-[#333] rounded-lg text-xs text-[#e0e0e0] font-medium transition-colors">
                Index workspace
              </button>
            </div>
            
            <div>
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-semibold text-[#e0e0e0]">Activity</h3>
              </div>
              <div className="space-y-2 font-mono">
                <div className="text-[11px] text-[#888]">
                  Core sidecar started
                </div>
                <div className="text-[11px] text-[#888]">
                  MCP ready (stdio)
                </div>
              </div>
            </div>
          </div>
          </aside>
        )}
        
        </div>
      </div>

    </div>
  );
}
