export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp?: number;
  model?: string;
  toolsUsed?: Array<{
    name: string;
    args: Record<string, any>;
    output?: string;
    success?: boolean;
    duration_ms?: number;
  }>;
}

export interface ChatConversation {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
  model?: string;
}
