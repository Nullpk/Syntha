export interface AgentStepInfo {
  id?: string;
  name: string;
  description: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'WAITING_APPROVAL' | string;
  tools_used?: string[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp?: number;
  model?: string;
  taskId?: string;
  taskStatus?: string;
  steps?: AgentStepInfo[];
  pendingApprovals?: Array<{
    id: string;
    description: string;
    tool_name?: string;
    arguments?: Record<string, any>;
  }>;
  isStreaming?: boolean;
  toolsUsed?: Array<{
    name: string;
    args?: Record<string, any>;
    output?: string;
    success?: boolean;
    duration_ms?: number;
  }>;
}

export interface AgentExecutionEvent {
  id: string;
  task_id: string;
  sequence_number: number;
  event_type: string;
  payload: Record<string, any>;
  timestamp: number;
}

export interface ChatConversation {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
  model?: string;
}

