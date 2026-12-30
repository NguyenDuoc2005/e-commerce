export interface Conversation {
  id: string
  createdAt: string
  lastActivityAt: string
  expiresAt: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  createdAt: string
}

export interface Page<T> {
  items: T[]
  nextCursor: string | null
}

export interface Quota {
  remainingToday: number
  limit: number
  retryAfterSeconds: number
}

export interface Reply {
  turnId: string
  message: ChatMessage
  outcome: 'final' | 'empty' | 'unavailable'
  remainingToday: number
}

export interface ChatbotClient {
  conversations(cursor?: string): Promise<Page<Conversation>>
  create(): Promise<Conversation>
  messages(id: string, cursor?: string): Promise<Page<ChatMessage>>
  send(id: string, text: string, key: string, signal: AbortSignal): Promise<Reply>
  remove(id: string): Promise<void>
  quota(): Promise<Quota>
}

export class ChatbotError extends Error {
  constructor(public status: number, public retryAfter = 0) {
    super('Chatbot request failed')
  }
}
