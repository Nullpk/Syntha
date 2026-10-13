import React, { useState } from 'react';
import { 
  Folder, 
  Search, 
  Database, 
  RefreshCw, 
  CheckCircle2, 
  FileText, 
  HardDrive, 
  Layers
} from 'lucide-react';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';

export function WorkspaceView() {
  const [directoryPath, setDirectoryPath] = useState('');
  const [isIndexing, setIsIndexing] = useState(false);
  const [indexStatus, setIndexStatus] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [isSearching, setIsSearching] = useState(false);

  const handleIndexDirectory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!directoryPath.trim()) return;
    setIsIndexing(true);
    setIndexStatus('Indexing local files into ChromaDB vector store...');
    try {
      const res = await fetch('http://127.0.0.1:8000/rag/index', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ directory_path: directoryPath.trim() })
      });
      if (res.ok) {
        const data = await res.json();
        setIndexStatus(`Successfully indexed ${data.indexed_count || 'all'} files into vector store.`);
      } else {
        setIndexStatus('Indexing encountered an error. Check directory path.');
      }
    } catch (e) {
      setIndexStatus('Failed to connect to backend RAG service.');
    } finally {
      setIsIndexing(false);
    }
  };

  const handleSearchRag = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setIsSearching(true);
    try {
      const res = await fetch('http://127.0.0.1:8000/rag/search', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: searchQuery.trim(), limit: 5 })
      });
      if (res.ok) {
        const data = await res.json();
        setSearchResults(data.results || []);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsSearching(false);
    }
  };

  return (
    <div className="h-full flex flex-col bg-[var(--bg-main)]">
      {/* Top Header */}
      <div className="h-12 px-6 border-b border-[var(--border-subtle)] flex items-center justify-between bg-[var(--bg-main)] shrink-0">
        <div className="flex items-center gap-3">
          <h2 className="nexus-h2 text-[15px]">Projects & RAG Vector Indexer</h2>
          <Badge variant="neutral" size="sm">ChromaDB Store</Badge>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-4xl mx-auto space-y-6">
          {/* Indexing Section */}
          <Card className="p-5 space-y-4">
            <div>
              <h3 className="nexus-h2 text-[15px]">Index Workspace for Semantic Search</h3>
              <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                Embed your codebase or project documentation locally to give Nexus agents deep semantic context.
              </p>
            </div>

            <form onSubmit={handleIndexDirectory} className="space-y-3">
              <div className="flex gap-2">
                <input
                  type="text"
                  value={directoryPath}
                  onChange={(e) => setDirectoryPath(e.target.value)}
                  placeholder="e.g. C:\Users\naqas\Desktop\Programming\Nexus"
                  className="flex-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] px-3 py-2 outline-none font-mono focus:border-[var(--accent-primary)] placeholder-[var(--text-muted)]"
                />
                <Button
                  variant="primary"
                  size="md"
                  type="submit"
                  disabled={isIndexing || !directoryPath.trim()}
                  icon={<HardDrive size={13} className={isIndexing ? 'animate-spin' : ''} />}
                >
                  {isIndexing ? 'Indexing...' : 'Index Path'}
                </Button>
              </div>

              {indexStatus && (
                <div className="text-[12px] font-mono text-[var(--status-info)] flex items-center gap-1.5 pt-1">
                  <CheckCircle2 size={13} />
                  <span>{indexStatus}</span>
                </div>
              )}
            </form>
          </Card>

          {/* Semantic Query Testing */}
          <Card className="p-5 space-y-4">
            <div>
              <h3 className="nexus-h2 text-[15px]">Semantic Vector Query</h3>
              <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">
                Search embeddings across all indexed local documents.
              </p>
            </div>

            <form onSubmit={handleSearchRag} className="flex gap-2">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Ask a question or search code semantics..."
                className="flex-1 bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[13px] text-[var(--text-primary)] rounded-[var(--radius-sm)] px-3 py-2 outline-none focus:border-[var(--accent-primary)] placeholder-[var(--text-muted)]"
              />
              <Button
                variant="secondary"
                size="md"
                type="submit"
                disabled={isSearching || !searchQuery.trim()}
                icon={<Search size={13} className={isSearching ? 'animate-spin' : ''} />}
              >
                Search
              </Button>
            </form>

            {searchResults.length > 0 && (
              <div className="space-y-2 pt-2">
                <span className="text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
                  Relevant Chunks Found ({searchResults.length}):
                </span>
                {searchResults.map((res, idx) => (
                  <div key={idx} className="p-3 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-[var(--radius-sm)] text-[12px] space-y-1">
                    <div className="font-mono text-[11px] text-[var(--accent-primary)] font-medium">
                      {res.document_path || `Result #${idx + 1}`}
                    </div>
                    <p className="text-[var(--text-secondary)] whitespace-pre-wrap font-mono text-[11px]">
                      {typeof res === 'string' ? res : res.content || JSON.stringify(res)}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
