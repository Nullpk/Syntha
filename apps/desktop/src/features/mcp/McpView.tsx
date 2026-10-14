import React, { useState, useEffect } from 'react';
import { 
  Wrench, 
  Plus, 
  Terminal, 
  RefreshCw, 
  CheckCircle2, 
  XCircle, 
  Power, 
  PowerOff,
  ChevronRight,
  ChevronDown,
  ShieldCheck,
  Code
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { Modal } from '../../components/ui/Modal';

interface McpServer {
  id: string;
  command: string;
  args: string[];
  status: 'CONNECTED' | 'DISCONNECTED';
  tools: Array<{
    name: string;
    description: string;
    parameters?: Record<string, any>;
  }>;
}

export function McpView() {
  const [servers, setServers] = useState<McpServer[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isConnectModalOpen, setIsConnectModalOpen] = useState(false);
  const [serverId, setServerId] = useState('');
  const [command, setCommand] = useState('');
  const [argsStr, setArgsStr] = useState('');
  const [expandedServer, setExpandedServer] = useState<string | null>(null);

  const fetchServers = async () => {
    setIsLoading(true);
    try {
      const res = await fetch('http://127.0.0.1:8000/mcp/servers');
      if (res.ok) {
        const data = await res.json();
        setServers(data.servers || []);
      }
    } catch (e) {
      console.warn('MCP servers fetch offline', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchServers();
  }, []);

  const handleConnect = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!serverId.trim() || !command.trim()) return;
    try {
      const args = argsStr.trim() ? argsStr.split(' ') : [];
      await fetch('http://127.0.0.1:8000/mcp/connect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          server_id: serverId,
          command,
          args
        })
      });
      setServerId('');
      setCommand('');
      setArgsStr('');
      setIsConnectModalOpen(false);
      fetchServers();
    } catch (e) {
      console.error(e);
    }
  };

  const handleDisconnect = async (id: string) => {
    try {
      await fetch('http://127.0.0.1:8000/mcp/disconnect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ server_id: id })
      });
      fetchServers();
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top Header */}
      <div className="h-auto min-h-12 py-2 px-3 sm:px-6 border-b border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2 bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-2 sm:gap-3">
          <h2 className="nexus-h2 text-[14px] sm:text-[15px]">Model Context Protocol (MCP) & Tool Integrations</h2>
          <Badge variant="neutral" size="sm">
            {servers.length} Servers
          </Badge>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="primary"
            size="sm"
            icon={<Plus size={13} />}
            onClick={() => setIsConnectModalOpen(true)}
          >
            Connect Server
          </Button>
          <Button
            variant="ghost"
            size="sm"
            icon={<RefreshCw size={13} className={isLoading ? 'animate-spin' : ''} />}
            onClick={fetchServers}
            title="Refresh"
          />
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6">
        <div className="max-w-5xl mx-auto space-y-4 sm:space-y-6">
          {/* Info Card */}
          <Card className="p-4 bg-[var(--bg-surface-elevated)] border-[var(--border-subtle)]">
            <div className="flex items-start gap-3">
              <div className="w-8 h-8 rounded-[var(--radius-sm)] bg-[var(--accent-subtle)] flex items-center justify-center text-[var(--accent-primary)] shrink-0 mt-0.5">
                <Wrench size={16} />
              </div>
              <div className="text-[12px] leading-relaxed">
                <div className="font-semibold text-[var(--text-primary)]">
                  Standardized Tool Dispatch Protocol
                </div>
                <p className="text-[var(--text-secondary)] mt-0.5">
                  Nexus connects directly to MCP JSON-RPC subprocesses with native Windows `.cmd`/`.bat` path resolution, non-blocking stderr handling, and automatic permission policy sandboxing.
                </p>
              </div>
            </div>
          </Card>

          {/* Servers List */}
          {servers.length === 0 ? (
            <Card className="p-12 text-center text-[13px] text-[var(--text-muted)] space-y-2">
              <Terminal size={28} className="mx-auto text-[var(--text-muted)] opacity-50" />
              <div className="font-medium text-[var(--text-secondary)]">No MCP servers registered</div>
              <p className="text-[12px] max-w-sm mx-auto">
                Connect external CLI tools, database clients, or custom MCP servers to give Nexus autonomous execution abilities.
              </p>
            </Card>
          ) : (
            <div className="space-y-3">
              {servers.map((srv) => {
                const isExpanded = expandedServer === srv.id;
                return (
                  <Card key={srv.id} className="overflow-hidden">
                    <div className="p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 sm:gap-0">
                      <div className="flex items-center gap-3">
                        <div className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--bg-surface)] border border-[var(--border-subtle)] flex items-center justify-center text-[var(--accent-primary)] font-mono text-[11px]">
                          RPC
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <h4 className="font-mono font-medium text-[13px] text-[var(--text-primary)]">
                              {srv.id}
                            </h4>
                            <Badge variant={srv.status === 'CONNECTED' ? 'success' : 'neutral'} size="sm">
                              {srv.status}
                            </Badge>
                          </div>
                          <div className="text-[11px] text-[var(--text-muted)] font-mono mt-0.5">
                            {srv.command} {srv.args?.join(' ')}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        <Button
                          variant="ghost"
                          size="xs"
                          onClick={() => setExpandedServer(isExpanded ? null : srv.id)}
                          icon={isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                        >
                          {srv.tools?.length || 0} Tools
                        </Button>
                        <Button
                          variant="danger"
                          size="xs"
                          icon={<PowerOff size={11} />}
                          onClick={() => handleDisconnect(srv.id)}
                        >
                          Disconnect
                        </Button>
                      </div>
                    </div>

                    {isExpanded && srv.tools && srv.tools.length > 0 && (
                      <div className="p-4 border-t border-[var(--border-subtle)] bg-[var(--bg-main)] space-y-2">
                        <div className="text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
                          Exposed Tool Schemas:
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                          {srv.tools.map((t, idx) => (
                            <div key={idx} className="p-2.5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] text-[12px] space-y-1">
                              <div className="font-mono font-medium text-[var(--accent-primary)] flex items-center gap-1.5">
                                <Code size={12} />
                                <span>{t.name}</span>
                              </div>
                              <p className="text-[11px] text-[var(--text-secondary)] line-clamp-2">
                                {t.description || 'No description provided.'}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Connect Modal */}
      <Modal
        isOpen={isConnectModalOpen}
        onClose={() => setIsConnectModalOpen(false)}
        title="Connect MCP Server"
        description="Launch an MCP server process over standard I/O."
      >
        <form onSubmit={handleConnect} className="space-y-4">
          <div>
            <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1">
              Server Identifier
            </label>
            <input
              type="text"
              value={serverId}
              onChange={(e) => setServerId(e.target.value)}
              placeholder="e.g. filesystem, github, sqlite"
              className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2 outline-none font-mono"
              required
            />
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1">
              Command Binary
            </label>
            <input
              type="text"
              value={command}
              onChange={(e) => setCommand(e.target.value)}
              placeholder="e.g. npx, node, python"
              className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2 outline-none font-mono"
              required
            />
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[var(--text-secondary)] mb-1">
              Arguments (Space-separated)
            </label>
            <input
              type="text"
              value={argsStr}
              onChange={(e) => setArgsStr(e.target.value)}
              placeholder="e.g. -y @modelcontextprotocol/server-filesystem C:\workspace"
              className="w-full bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] p-2 outline-none font-mono"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-[var(--border-subtle)]">
            <Button variant="ghost" size="sm" type="button" onClick={() => setIsConnectModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit">
              Connect
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
