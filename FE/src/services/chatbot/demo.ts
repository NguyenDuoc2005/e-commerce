import { ChatbotError } from './types'
import type { ChatbotClient, ChatMessage, Conversation, Reply } from './types'

// Browser-memory UI fixture only. No persistence, fetch, tokens or business data.
export function createDemoClient(): ChatbotClient {
  const rows = new Map<string, Conversation>()
  const history = new Map<string, ChatMessage[]>()
  const replays = new Map<string, { text: string; result: Reply }>()
  let remaining = 20
  const timestamp = () => new Date().toISOString()
  const scope = (id: string) => {
    if (!rows.has(id)) throw new ChatbotError(404)
  }
  return {
    async conversations() { return { items: [...rows.values()].reverse(), nextCursor: null } },
    async create() {
      const now = timestamp()
      const row = { id: crypto.randomUUID(), createdAt: now, lastActivityAt: now,
        expiresAt: new Date(Date.now() + 30 * 86400000).toISOString() }
      rows.set(row.id, row)
      history.set(row.id, [])
      return row
    },
    async messages(id) { scope(id); return { items: [...history.get(id)!], nextCursor: null } },
    async quota() { return { remainingToday: remaining, limit: 20, retryAfterSeconds: 3600 } },
    async remove(id) {
      scope(id)
      rows.delete(id)
      history.delete(id)
      for (const key of replays.keys()) if (key.startsWith(id + '/')) replays.delete(key)
    },
    async send(id, text, key, signal) {
      scope(id)
      const replay = replays.get(id + '/' + key)
      if (replay) {
        if (replay.text !== text) throw new ChatbotError(409)
        return replay.result
      }
      if (!remaining) throw new ChatbotError(429, 3600)
      remaining -= 1
      await new Promise<void>((resolve) => setTimeout(resolve, 600))
      scope(id)
      if (signal.aborted) throw new ChatbotError(0)
      const question: ChatMessage = { id: crypto.randomUUID(), role: 'user', text,
        createdAt: timestamp() }
      const content = /lỗi|503/i.test(text)
        ? 'Demo: nguồn sản phẩm đang tạm lỗi. Mình chưa xác minh được giá và tồn.'
        : /tím|46/i.test(text)
          ? 'Demo: mình chưa thấy mẫu phù hợp trong các kết quả giả đã kiểm tra.'
          : /giày|giay|mây|may|đôi/i.test(text)
            ? 'Demo dữ liệu giả: Giày Mây đen cỡ 42, giá 650000 VND, tồn 3. Giá chưa tính voucher. Mình không giữ hàng hoặc đặt đơn.'
            : 'Demo: bạn muốn tìm sản phẩm nào, màu/cỡ và khoảng giá ra sao?'
      const message: ChatMessage = { id: crypto.randomUUID(), role: 'assistant',
        text: content, createdAt: timestamp() }
      history.get(id)!.push(question, message)
      const result: Reply = { turnId: crypto.randomUUID(), message, outcome: /503|lỗi/i.test(text)
        ? 'unavailable' : 'final', remainingToday: remaining }
      replays.set(id + '/' + key, { text, result })
      rows.get(id)!.lastActivityAt = timestamp()
      return result
    }
  }
}
