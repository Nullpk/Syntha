import { useState, useEffect, useRef, useCallback } from 'react';
import { api } from '../../../services/api';
import type { BrowserStatus, TabInfo, InteractiveElement, BrowserControlMode } from '../types/browser';

export function useBrowserSession() {
  const [status, setStatus] = useState<BrowserStatus | null>(null);
  const [tabs, setTabs] = useState<TabInfo[]>([]);
  const [activeTab, setActiveTab] = useState<TabInfo | null>(null);
  const [urlInput, setUrlInput] = useState<string>('');
  const [screenshotBase64, setScreenshotBase64] = useState<string | null>(null);
  const [interactiveElements, setInteractiveElements] = useState<InteractiveElement[]>([]);
  const [textSummary, setTextSummary] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [isNavigating, setIsNavigating] = useState<boolean>(false);
  const [activityData, setActivityData] = useState<{
    history: any[];
    console_errors: any[];
    network_failures: any[];
    downloads: any[];
  }>({ history: [], console_errors: [], network_failures: [], downloads: [] });

  const pollIntervalRef = useRef<any>(null);

  const fetchStatusAndScreenshot = useCallback(async () => {
    try {
      const st = await api.getBrowserStatus();
      setStatus(st);
      if (st.active_tab) {
        setActiveTab(st.active_tab);
        setUrlInput(st.active_tab.url);
      }

      if (st.running) {
        // Fetch screenshot
        const shot = await api.getBrowserScreenshot(70);
        if (shot?.image_base64) {
          setScreenshotBase64(shot.image_base64);
        }

        // Fetch tabs
        const tabsRes = await api.getBrowserTabs();
        if (tabsRes?.tabs) {
          setTabs(tabsRes.tabs);
        }
      }
    } catch (e) {
      console.debug('Browser polling note:', e);
    }
  }, []);

  const isRunningRef = useRef(false);
  isRunningRef.current = Boolean(status?.running);
  const statusInFlightRef = useRef(false);

  const fetchObservationAndActivity = useCallback(async () => {
    try {
      if (!isRunningRef.current) return;
      const [obs, act] = await Promise.all([
        api.getBrowserObservation().catch(() => null),
        api.getBrowserActivity().catch(() => null)
      ]);
      if (obs?.interactive_elements) {
        setInteractiveElements(obs.interactive_elements);
      }
      if (obs?.text_summary) {
        setTextSummary(obs.text_summary);
      }
      if (act) {
        setActivityData(act);
      }
    } catch (_) {}
  }, []);

  useEffect(() => {
    let mounted = true;
    const pollStatus = async () => {
      if (statusInFlightRef.current || !mounted) return;
      statusInFlightRef.current = true;
      try {
        await fetchStatusAndScreenshot();
      } finally {
        statusInFlightRef.current = false;
      }
    };

    pollStatus();
    pollIntervalRef.current = setInterval(pollStatus, 1200);

    const actInterval = setInterval(() => {
      if (mounted) fetchObservationAndActivity();
    }, 3000);

    return () => {
      mounted = false;
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
      clearInterval(actInterval);
    };
  }, [fetchStatusAndScreenshot, fetchObservationAndActivity]);

  const launch = async (initialUrl?: string) => {
    setIsLoading(true);
    try {
      await api.launchBrowser(initialUrl);
      await fetchStatusAndScreenshot();
      await fetchObservationAndActivity();
    } finally {
      setIsLoading(false);
    }
  };

  const close = async () => {
    setIsLoading(true);
    try {
      await api.closeBrowser();
      setStatus(null);
      setScreenshotBase64(null);
      setTabs([]);
      setActiveTab(null);
    } finally {
      setIsLoading(false);
    }
  };

  const navigate = async (targetUrl: string) => {
    if (!targetUrl) return;
    setIsNavigating(true);
    try {
      await api.browserNavigate(targetUrl);
      await fetchStatusAndScreenshot();
      await fetchObservationAndActivity();
    } finally {
      setIsNavigating(false);
    }
  };

  const newTab = async (url?: string) => {
    setIsLoading(true);
    try {
      await api.newBrowserTab(url);
      await fetchStatusAndScreenshot();
    } finally {
      setIsLoading(false);
    }
  };

  const switchTab = async (tabId: string) => {
    try {
      await api.switchBrowserTab(tabId);
      await fetchStatusAndScreenshot();
    } catch (e) {
      console.error(e);
    }
  };

  const closeTab = async (tabId: string) => {
    try {
      await api.closeBrowserTab(tabId);
      await fetchStatusAndScreenshot();
    } catch (e) {
      console.error(e);
    }
  };

  const setControlMode = async (mode: BrowserControlMode) => {
    try {
      await api.setBrowserControlMode(mode as any);
      await fetchStatusAndScreenshot();
    } catch (e) {
      console.error(e);
    }
  };

  const resolveApproval = async (approvalId: string, approved: boolean) => {
    try {
      await api.resolveBrowserApproval(approvalId, approved);
      await fetchStatusAndScreenshot();
    } catch (e) {
      console.error(e);
    }
  };

  const executeAction = async (action: string, params: Record<string, any> = {}) => {
    try {
      await api.executeBrowserAction({ action, ...params });
      // Fast refresh
      setTimeout(fetchStatusAndScreenshot, 200);
    } catch (e) {
      console.error('Browser action failed:', e);
    }
  };

  return {
    status,
    tabs,
    activeTab,
    urlInput,
    setUrlInput,
    screenshotBase64,
    interactiveElements,
    textSummary,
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
    executeAction,
    refreshObservation: fetchObservationAndActivity
  };
}
