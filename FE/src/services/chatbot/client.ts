import { ChatbotError } from './types'
import type { ChatbotClient } from './types'

// Dedicated transport shares the existing ACCESS session, without logging Axios
// configs or automatically replaying a message POST during token refresh.
export function createChatbotClient(base: string, token: () => string | null): ChatbotClient {
  async function call(path: string, method = 'GET', body?: object, key?: string,
    signal?: AbortSignal) {
    const access = token()
    if (!access) throw new ChatbotError(401)
    const controller = new AbortController()
    const abort = () => controller.abort()
    signal?.addEventListener('abort', abort, { once: true })
    if (signal?.aborted) abort()
    const timer = setTimeout(abort, 40000)
    try {
      const response = await fetch(base.replace(/\/$/, '') + '/buyer/chatbot' + path, {
        method,
        headers: {
          Authorization: `Bearer ${access}`,
          ...(body ? { 'Content-Type': 'application/json' } : {}),
          ...(key ? { 'Idempotency-Key': key } : {})
        },
        body: body ? JSON.stringify(body) : undefined,
        signal: controller.signal,
        cache: 'no-store',
        credentials: 'omit',
        redirect: 'error'
      })
      if (!response.ok) {
        const retry = Number(response.headers.get('Retry-After'))
        throw new ChatbotError(response.status, Number.isFinite(retry) ? retry : 0)
      }
      return response.status === 204 ? undefined : (await response.json()).data
    } catch (error) {
      if (error instanceof ChatbotError) throw error
      throw new ChatbotError(0)
    } finally {
      clearTimeout(timer)
      signal?.removeEventListener('abort', abort)
    }
  }
  const query = (cursor?: string) => '?limit=20' + (cursor
    ? '&cursor=' + encodeURIComponent(cursor) : '')
  const route = (id: string) => '/conversations/' + encodeURIComponent(id)
  return {
    conversations: (cursor) => call('/conversations' + query(cursor)),
    create: () => call('/conversations', 'POST', {}),
    messages: (id, cursor) => call(route(id) + '/messages' + query(cursor)),
    send: (id, text, key, signal) => call(route(id) + '/messages', 'POST', { text }, key, signal),
    remove: (id) => call(route(id), 'DELETE'),
    quota: () => call('/quota')
  }
}
