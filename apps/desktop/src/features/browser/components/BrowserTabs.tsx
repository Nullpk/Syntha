import React from 'react';
import { Globe, X, Plus } from 'lucide-react';
import type { TabInfo } from '../types/browser';

interface BrowserTabsProps {
  tabs: TabInfo[];
  activeTabId: string | null;
  onSelectTab: (tabId: string) => void;
  onCloseTab: (tabId: string) => void;
  onNewTab: () => void;
}

export function BrowserTabs({
  tabs,
  activeTabId,
  onSelectTab,
  onCloseTab,
  onNewTab
}: BrowserTabsProps) {
  if (tabs.length === 0) {
    return null;
  }

  return (
    <div className="h-9 bg-[var(--bg-card)] border-b border-[var(--border-subtle)] flex items-center px-2 gap-1 overflow-x-auto no-scrollbar select-none shrink-0">
      {tabs.map((tab) => {
        const isActive = tab.tab_id === activeTabId;
        return (
          <div
            key={tab.tab_id}
            onClick={() => onSelectTab(tab.tab_id)}
            className={`group max-w-[200px] min-w-[120px] h-7 px-2.5 rounded-t flex items-center justify-between gap-1.5 cursor-pointer text-xs transition border-t border-x ${
              isActive
                ? 'bg-[var(--bg-app)] border-[var(--border-subtle)] text-[var(--text-primary)] font-medium shadow-sm'
                : 'border-transparent hover:bg-[var(--bg-hover)] text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
          >
            <div className="flex items-center gap-1.5 truncate">
              <Globe className={`w-3.5 h-3.5 shrink-0 ${isActive ? 'text-[var(--accent-primary)]' : 'text-[var(--text-muted)]'}`} />
              <span className="truncate">{tab.title || tab.url || 'New Tab'}</span>
            </div>

            <button
              onClick={(e) => {
                e.stopPropagation();
                onCloseTab(tab.tab_id);
              }}
              className="opacity-0 group-hover:opacity-100 p-0.5 rounded hover:bg-[var(--bg-hover)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition shrink-0"
              title="Close tab"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        );
      })}

      <button
        onClick={onNewTab}
        className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition shrink-0 ml-1"
        title="Open new tab"
      >
        <Plus className="w-3.5 h-3.5" />
      </button>
    </div>
  );
}
