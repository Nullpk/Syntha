import React from 'react';
import { useBrowserSession } from './hooks/useBrowserSession';
import { BrowserToolbar } from './components/BrowserToolbar';
import { BrowserTabs } from './components/BrowserTabs';
import { BrowserViewport } from './components/BrowserViewport';
import { BrowserAgentPanel } from './components/BrowserAgentPanel';
import { BrowserActivityTimeline } from './components/BrowserActivityTimeline';

export interface NexusBrowserViewProps {
  compact?: boolean;
  onOpenFullView?: () => void;
  onClosePanel?: () => void;
}

export function NexusBrowserView({
  compact = false,
  onOpenFullView,
  onClosePanel
}: NexusBrowserViewProps = {}) {
  const {
    status,
    tabs,
    activeTab,
    urlInput,
    setUrlInput,
    screenshotBase64,
    interactiveElements,
    activityData,
    isLoading,
    isNavigating,
    launch,
    close,
    navigate,
    newTab,
    switchTab,
    closeTab,
    setControlMode,
    resolveApproval,
    executeAction
  } = useBrowserSession();

  const isRunning = Boolean(status?.running);
  const mode = status?.mode || 'AGENT_CONTROL';

  const handleToggleControlMode = () => {
    const nextMode = mode === 'USER_CONTROL' ? 'AGENT_CONTROL' : 'USER_CONTROL';
    setControlMode(nextMode);
  };

  const handleUserClick = (x: number, y: number) => {
    executeAction('click', { x, y });
  };

  const handleKeyPress = (key: string) => {
    executeAction('press_key', { key });
  };

  const handleType = (text: string, press_enter?: boolean) => {
    executeAction('type', { text, press_enter: Boolean(press_enter) });
  };

  const handleScroll = (direction: 'up' | 'down' | 'left' | 'right', amount?: number) => {
    executeAction('scroll', { direction, amount: amount ?? 400 });
  };

  const handleInteractElement = (selectorOrRef: string) => {
    executeAction('click', { selector: selectorOrRef });
  };

  return (
    <div className="flex-1 h-full flex flex-col bg-[var(--bg-app)] overflow-hidden">
      {/* 1. Address & Control Bar */}
      <BrowserToolbar
        status={status}
        urlInput={urlInput}
        setUrlInput={setUrlInput}
        onNavigate={navigate}
        onBack={() => executeAction('back')}
        onForward={() => executeAction('forward')}
        onReload={() => executeAction('reload')}
        onNewTab={() => newTab()}
        onLaunch={() => launch()}
        onClose={close}
        onToggleControlMode={handleToggleControlMode}
        isNavigating={isNavigating}
      />

      {/* 2. Tab Strip */}
      <BrowserTabs
        tabs={tabs}
        activeTabId={activeTab?.tab_id || null}
        onSelectTab={switchTab}
        onCloseTab={closeTab}
        onNewTab={() => newTab()}
      />

      {/* 3. Center Workspace: Live Viewport + Agent Mission Panel */}
      <div className="flex-1 flex overflow-hidden">
        <BrowserViewport
          isRunning={isRunning}
          screenshotBase64={screenshotBase64}
          mode={mode}
          isLoading={isLoading || isNavigating}
          interactiveElements={interactiveElements}
          onUserClick={handleUserClick}
          onKeyPress={handleKeyPress}
          onType={handleType}
          onScroll={handleScroll}
          onLaunch={() => launch()}
        />

        {isRunning && (!compact || Boolean(status?.pending_approval)) && (
          <BrowserAgentPanel
            status={status}
            onSetControlMode={setControlMode}
            onResolveApproval={resolveApproval}
          />
        )}
      </div>

      {/* 4. Bottom Activity & Inspection Panel */}
      {isRunning && (
        <BrowserActivityTimeline
          interactiveElements={interactiveElements}
          activityData={activityData}
          onInteractElement={handleInteractElement}
          defaultCollapsed={compact}
        />
      )}
    </div>
  );
}

export default NexusBrowserView;
