export type BrowserControlMode = 'AGENT_CONTROL' | 'USER_CONTROL' | 'APPROVAL_REQUIRED';

export interface TabInfo {
  tab_id: string;
  title: string;
  url: string;
  is_loading: boolean;
  is_active?: boolean;
}

export interface InteractiveElement {
  ref_id: string;
  tag: string;
  role: string;
  type: string;
  label: string;
  selector: string;
  href: string | null;
  bounds: {
    x: number;
    y: number;
    width: number;
    height: number;
  };
}

export interface PendingApproval {
  approval_id: string;
  action: string;
  details: Record<string, any>;
  reason: string;
  created_at: number;
}

export interface BrowserStatus {
  running: boolean;
  mode: BrowserControlMode;
  active_tab: TabInfo | null;
  tabs_count: number;
  console_errors_count: number;
  network_failures_count: number;
  downloads_count: number;
  pending_approval: PendingApproval | null;
  active_task_id: string | null;
  active_objective: string | null;
}

export interface BrowserActivityItem {
  action: string;
  details: Record<string, any>;
  timestamp: number;
  tab_id?: string;
}

export interface ConsoleErrorItem {
  type: string;
  text: string;
  location?: any;
  timestamp: number;
}

export interface NetworkFailureItem {
  url: string;
  method: string;
  failure?: string;
  timestamp: number;
}

export interface DownloadItem {
  filename: string;
  path: string;
  url: string;
  size_bytes: number;
  timestamp: number;
}
