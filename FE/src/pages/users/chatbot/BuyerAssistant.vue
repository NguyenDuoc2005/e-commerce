<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { API_URL } from '@/constants/url'
import { ACCESS_TOKEN_STORAGE_KEY } from '@/constants/storageKey'
import { localStorageAction } from '@/utils/storage'
import { createChatbotClient } from '@/services/chatbot/client'
import { chatbotDemoEnabled } from '@/services/chatbot/flags'
import { ChatbotError } from '@/services/chatbot/types'
import type { ChatbotClient, ChatMessage, Conversation, Quota } from '@/services/chatbot/types'

const props = defineProps<{ demo?: boolean }>()
const demo = props.demo === true && chatbotDemoEnabled
const conversations = ref<Conversation[]>([])
const messages = ref<ChatMessage[]>([])
const active = ref<string | null>(null)
const draft = ref('')
const listCursor = ref<string | null>(null)
const historyCursor = ref<string | null>(null)
const quota = ref<Quota | null>(null)
const busy = ref(false)
const loading = ref(true)
const deleting = ref(false)
const confirmDelete = ref(false)
const error = ref('')
const blocked = ref(false)
const pending = ref<{ id: string; text: string; key: string } | null>(null)
const log = ref<HTMLElement | null>(null)
let api: ChatbotClient
let epoch = 0
let alive = true
let sending: AbortController | null = null
const canSend = computed(() => !busy.value && !loading.value && !blocked.value &&
  quota.value !== null && quota.value.remainingToday > 0 && !pending.value &&
  draft.value.trim().length > 0 && draft.value.trim().length <= 2000)

function showError(cause: unknown) {
  const status = cause instanceof ChatbotError ? cause.status : 0
  if (status === 401 || status === 403) {
    blocked.value = true
    messages.value = []
    conversations.value = []
    error.value = 'Phiên đăng nhập không còn quyền truy cập. Hãy đăng nhập lại bằng tài khoản người mua.'
  } else if (status === 429) {
    if (quota.value) quota.value.remainingToday = 0
    error.value = 'Bạn đã dùng hết lượt hôm nay. Vui lòng quay lại sau khi hạn mức được làm mới.'
  } else if (status === 404) {
    active.value = null
    messages.value = []
    historyCursor.value = null
    pending.value = null
    error.value = 'Cuộc trò chuyện không còn tồn tại hoặc đã hết hạn. Hãy tạo cuộc trò chuyện mới.'
  } else if (status === 409) {
    error.value = 'Tin nhắn đang được xử lý hoặc bị xung đột. Đợi một chút rồi kiểm tra lại cùng tin.'
  } else {
    error.value = 'Chưa kết nối được trợ lý. Nếu tin đã được nhận, nút thử lại sẽ dùng cùng mã để tránh gửi trùng.'
  }
}

async function list(append = false) {
  const page = await api.conversations(append ? listCursor.value || undefined : undefined)
  if (!alive) return
  const rows = append ? [...conversations.value, ...page.items] : page.items
  conversations.value = [...new Map(rows.map((row) => [row.id, row])).values()]
  listCursor.value = page.nextCursor
}

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    const [, currentQuota] = await Promise.all([list(), api.quota()])
    if (alive) quota.value = currentQuota
  } catch (cause) { if (alive) showError(cause) }
  finally { if (alive) loading.value = false }
}

async function select(id: string, older = false) {
  if (busy.value || deleting.value) return
  const version = ++epoch
  loading.value = true
  error.value = ''
  confirmDelete.value = false
  try {
    const page = await api.messages(id, older ? historyCursor.value || undefined : undefined)
    if (!alive || version !== epoch) return
    active.value = id
    messages.value = older ? [...page.items, ...messages.value] : page.items
    messages.value = [...new Map(messages.value.map((row) => [row.id, row])).values()]
    historyCursor.value = page.nextCursor
    if (!older) { pending.value = null; draft.value = ''; await scroll() }
  } catch (cause) { if (alive && version === epoch) showError(cause) }
  finally { if (alive && version === epoch) loading.value = false }
}

async function create() {
  if (busy.value || loading.value || blocked.value) return
  const version = ++epoch
  loading.value = true
  error.value = ''
  try {
    const row = await api.create()
    if (!alive || version !== epoch) return
    active.value = row.id
    conversations.value.unshift(row)
    messages.value = []
    historyCursor.value = null
    pending.value = null
    confirmDelete.value = false
    draft.value = ''
  } catch (cause) { if (alive && version === epoch) showError(cause) }
  finally { if (alive && version === epoch) loading.value = false }
}

async function scroll() {
  await nextTick()
  if (log.value) log.value.scrollTop = log.value.scrollHeight
}

async function send(retry = false) {
  if (busy.value || blocked.value || (!retry && !canSend.value)) return
  if (!active.value) {
    const text = draft.value
    await create()
    draft.value = text
    if (!active.value) return
  }
  if (!retry) pending.value = { id: active.value!, text: draft.value.trim(), key: crypto.randomUUID() }
  const item = pending.value
  if (!item) return
  const version = epoch
  busy.value = true
  error.value = ''
  sending = new AbortController()
  try {
    const result = await api.send(item.id, item.text, item.key, sending.signal)
    if (!alive || version !== epoch) return
    if (quota.value) quota.value.remainingToday = result.remainingToday
    // Reload the filtered server text instead of displaying an unfiltered optimistic copy.
    const page = await api.messages(item.id)
    if (!alive || version !== epoch) return
    messages.value = page.items
    historyCursor.value = page.nextCursor
    pending.value = null
    draft.value = ''
    await list()
    await scroll()
  } catch (cause) { if (alive && version === epoch) showError(cause) }
  finally { if (alive && version === epoch) { busy.value = false; sending = null } }
}

async function remove() {
  if (!active.value || deleting.value) return
  const id = active.value
  ++epoch
  sending?.abort()
  busy.value = false
  loading.value = false
  deleting.value = true
  error.value = ''
  try {
    await api.remove(id)
    if (!alive) return
    conversations.value = conversations.value.filter((row) => row.id !== id)
    active.value = null
    messages.value = []
    pending.value = null
    draft.value = ''
    historyCursor.value = null
    confirmDelete.value = false
  } catch (cause) { if (alive) showError(cause) }
  finally { if (alive) deleting.value = false }
}

const suggestions = ['Tìm giày đen cỡ 42 tối đa 700 nghìn', 'Có giày trắng cỡ 41 không?']
const date = (value: string) => new Date(value).toLocaleString('vi-VN', {
  day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'
})
const sessionChanged = (event: StorageEvent) => {
  if (!demo && (event.key === null || event.key === ACCESS_TOKEN_STORAGE_KEY)) {
    ++epoch
    sending?.abort()
    busy.value = false
    loading.value = false
    showError(new ChatbotError(401))
  }
}

onMounted(async () => {
  if (demo) api = (await import('@/services/chatbot/demo')).createDemoClient()
  else api = createChatbotClient(API_URL, () => {
    try { return localStorageAction.get(ACCESS_TOKEN_STORAGE_KEY) as string | null }
    catch { return null }
  })
  if (!alive) return
  window.addEventListener('storage', sessionChanged)
  await refresh()
})
onBeforeUnmount(() => {
  alive = false
  ++epoch
  sending?.abort()
  window.removeEventListener('storage', sessionChanged)
})
</script>

<template>
  <main class="assistant-page">
    <header class="assistant-heading">
      <div>
        <a class="back-link" href="/trang-chu">GLAMESOLE / Mua sắm</a>
        <h1>Trợ lý mua sắm</h1>
        <p>Tìm đúng màu, cỡ và khoảng giá. Đây là trợ lý tự động, tách biệt với tin nhắn cho shop.</p>
      </div>
      <span class="mode-badge">{{ demo ? 'Demo · Dữ liệu giả' : 'Trợ lý cho người mua' }}</span>
    </header>
    <div v-if="demo" class="demo-notice" role="note">
      Bản demo local: không gọi Claude, không cần key hoặc đăng nhập. Tin nhắn chỉ trong bộ nhớ,
      tải lại trang sẽ xóa. Không nhập thông tin cá nhân. Thử “giày”, “tím cỡ 46” hoặc “lỗi 503”.
    </div>
    <div class="assistant-shell">
      <aside class="conversation-panel" aria-label="Cuộc trò chuyện">
        <button class="primary-button new-chat" :disabled="busy || loading || blocked" @click="create">
          + Cuộc trò chuyện mới
        </button>
        <h2>Gần đây</h2>
        <p v-if="!conversations.length" class="muted">Chưa có cuộc trò chuyện.</p>
        <button v-for="(row, index) in conversations" :key="row.id" class="conversation"
          :class="{ selected: active === row.id }" :disabled="busy || deleting"
          :aria-current="active === row.id ? 'true' : undefined" @click="select(row.id)">
          <span>Cuộc trò chuyện {{ conversations.length - index }}</span>
          <small>{{ date(row.lastActivityAt) }}</small>
        </button>
        <button v-if="listCursor" class="text-button" @click="list(true).catch(showError)">Xem thêm</button>
        <div class="retention-note">Lịch sử được giữ tối đa 30 ngày từ hoạt động gần nhất.
          Bạn có thể xóa bất cứ lúc nào.</div>
      </aside>
      <section class="chat-panel" aria-label="Khung chat trợ lý">
        <div class="chat-toolbar">
          <span v-if="quota" class="quota" role="status">Còn {{ quota.remainingToday }}/{{ quota.limit }} lượt hôm nay</span>
          <span v-else class="muted">Đang kiểm tra hạn mức…</span>
          <button v-if="active" class="text-button danger" :disabled="deleting || blocked"
            @click="confirmDelete = true">Xóa cuộc trò chuyện</button>
        </div>
        <div v-if="confirmDelete" class="delete-confirm" role="alertdialog" aria-label="Xác nhận xóa">
          <p>Xóa toàn bộ tin nhắn? Hạn mức đã dùng vẫn được giữ.</p>
          <button class="primary-button" :disabled="deleting" @click="remove">Xác nhận xóa</button>
          <button class="text-button" :disabled="deleting" @click="confirmDelete = false">Giữ lại</button>
        </div>
        <div ref="log" class="message-list" role="log" aria-label="Tin nhắn" aria-live="polite">
          <button v-if="historyCursor && active" class="text-button" :disabled="busy || loading"
            @click="select(active, true)">Tin nhắn trước đó</button>
          <div v-if="!messages.length && !loading" class="welcome">
            <div class="assistant-symbol" aria-hidden="true">✦</div>
            <h2>Cùng tìm đôi phù hợp với bạn</h2>
            <p>Bắt đầu với sản phẩm, màu, cỡ hoặc ngân sách của bạn.</p>
            <button v-for="text in suggestions" :key="text" class="suggestion" :disabled="busy || blocked"
              @click="draft = text">{{ text }} <span aria-hidden="true">↗</span></button>
          </div>
          <p v-if="loading" class="muted" role="status">Đang tải…</p>
          <article v-for="message in messages" :key="message.id" class="chat-message"
            :class="message.role" :aria-label="message.role === 'user' ? 'Bạn' : 'Trợ lý'">
            <span class="message-author">{{ message.role === 'user' ? 'Bạn' : 'Trợ lý' }}</span>
            <p>{{ message.text }}</p>
            <time :datetime="message.createdAt">{{ date(message.createdAt) }}</time>
          </article>
          <p v-if="busy" class="typing" role="status">Trợ lý đang kiểm tra thông tin…</p>
        </div>
        <div v-if="error" class="error-notice" role="alert">
          <p>{{ error }}</p>
          <a v-if="blocked" href="/login">Đăng nhập lại</a>
          <button v-else-if="pending && quota && quota.remainingToday > 0" class="text-button"
            :disabled="busy" @click="send(true)">Kiểm tra / thử lại cùng tin</button>
          <button v-else-if="!pending" class="text-button" @click="refresh">Tải lại</button>
        </div>
        <form class="composer" @submit.prevent="send()">
          <label for="assistant-message">Tin nhắn của bạn</label>
          <div class="composer-row">
            <textarea id="assistant-message" v-model="draft" rows="2" maxlength="2000"
              :disabled="busy || blocked || !!pending || quota?.remainingToday === 0"
              placeholder="Ví dụ: Giày đen cỡ 42 dưới 700 nghìn…"
              @keydown.ctrl.enter.prevent="send()" />
            <button class="primary-button" type="submit" :disabled="!canSend">Gửi tin</button>
          </div>
          <div class="composer-foot"><span>Giá và tồn có thể thay đổi. Không gửi thông tin cá nhân.</span>
            <span>{{ draft.length }}/2000</span></div>
        </form>
      </section>
    </div>
  </main>
</template>

<style scoped>
.assistant-page { max-width: 1160px; margin: 0 auto; padding: 36px 24px 56px; color: #243242; }
.assistant-heading { display: flex; justify-content: space-between; align-items: center; gap: 24px; margin-bottom: 22px; }
.back-link { color: #b12c3e; font-size: 12px; letter-spacing: .08em; text-decoration: none; }
h1 { margin: 9px 0; font-size: 30px; font-weight: 700; letter-spacing: -.7px; }
.assistant-heading p { max-width: 650px; color: #637080; font-size: 14px; margin: 0; line-height: 1.7; }
.mode-badge { white-space: nowrap; border: 1px solid #ead4d8; border-radius: 20px; padding: 7px 12px; font-size: 12px; color: #a42e40; background: #fff8f9; }
.demo-notice { padding: 12px 16px; background: #fff7e5; color: #795b20; border: 1px solid #f0dfb7; border-radius: 10px; font-size: 13px; line-height: 1.6; margin-bottom: 18px; }
.assistant-shell { display: grid; grid-template-columns: 255px minmax(0, 1fr); border: 1px solid #e2e6ea; border-radius: 16px; overflow: hidden; background: white; box-shadow: 0 8px 36px #29344708; }
.conversation-panel { display: flex; flex-direction: column; padding: 20px 16px; background: #f7f8fa; border-right: 1px solid #e2e6ea; }
.primary-button { border: 0; border-radius: 9px; background: #b52c42; color: #fff; font-size: 13px; font-weight: 600; padding: 12px 16px; cursor: pointer; }
button:disabled { opacity: .5; cursor: not-allowed; }
button:focus-visible, a:focus-visible, textarea:focus-visible { outline: 3px solid #d596a2; outline-offset: 3px; }
.new-chat { width: 100%; margin-bottom: 28px; }
h2 { font-size: 16px; font-weight: 600; }
.conversation-panel h2 { color: #6d7580; font-size: 11px; text-transform: uppercase; letter-spacing: .1em; margin: 0 8px 12px; }
.conversation { text-align: left; border: 1px solid transparent; background: none; border-radius: 9px; padding: 12px; margin-bottom: 7px; font-size: 13px; color: #3d4856; }
.conversation span, .conversation small { display: block; }
.conversation small { color: #7b8490; font-size: 11px; margin-top: 5px; }
.conversation.selected { background: white; border-color: #e5c7cd; color: #a32b3e; }
.retention-note { margin-top: auto; padding: 32px 8px 0; font-size: 11px; color: #78818b; line-height: 1.7; }
.chat-panel { display: flex; flex-direction: column; min-width: 0; }
.chat-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 8px; border-bottom: 1px solid #eef0f3; padding: 15px 24px; min-height: 58px; }
.quota { font-size: 12px; color: #52715a; }
.text-button { background: none; border: 0; padding: 6px; font-size: 12px; color: #a32e40; text-decoration: underline; cursor: pointer; }
.message-list { height: 430px; overflow-y: auto; padding: 28px; background: #fdfdfd; }
.welcome { max-width: 420px; margin: 35px auto 30px; text-align: center; }
.assistant-symbol { display: grid; place-items: center; margin: 0 auto 18px; width: 50px; height: 50px; border-radius: 16px; background: #f9e9ed; color: #ac3145; font-size: 25px; }
.welcome h2 { font-size: 21px; margin-bottom: 12px; }
.welcome p { font-size: 13px; color: #79818b; line-height: 1.7; margin-bottom: 24px; }
.suggestion { display: flex; width: 100%; gap: 12px; justify-content: space-between; text-align: left; padding: 12px 15px; margin: 8px 0; border: 1px solid #e5e8ec; border-radius: 10px; background: white; color: #586370; font-size: 12px; }
.chat-message { max-width: 91%; margin-bottom: 20px; padding: 14px 17px; border-radius: 12px; background: #f0f3f6; border: 1px solid #e7ebef; }
.chat-message.user { margin-left: auto; background: #fbf0f2; border-color: #f1e0e5; }
.message-author { display: block; font-size: 11px; font-weight: 600; color: #7a555e; margin-bottom: 7px; }
.chat-message p { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 14px; line-height: 1.8; margin: 0 0 7px; }
.chat-message time { font-size: 10px; color: #808994; }
.composer { border-top: 1px solid #e9edf0; padding: 18px 24px; }
.composer label { font-size: 11px; font-weight: 600; color: #66717e; margin-bottom: 8px; }
.composer-row { display: flex; gap: 12px; align-items: stretch; }
textarea { width: 100%; min-width: 0; resize: vertical; border: 1px solid #dce1e6; border-radius: 9px; padding: 11px 13px; font: inherit; font-size: 13px; color: #263342; }
.composer-row button { flex-shrink: 0; }
.composer-foot { display: flex; justify-content: space-between; gap: 12px; font-size: 10px; color: #7c8590; margin-top: 10px; }
.muted, .typing { font-size: 12px; color: #74808b; }
.error-notice, .delete-confirm { margin: 12px 24px; padding: 12px 15px; border-radius: 8px; font-size: 12px; background: #fff2ee; color: #913d30; }
.error-notice p, .delete-confirm p { margin: 0 0 5px; }
@media (max-width: 680px) {
  .assistant-page { padding: 22px 12px; }
  .assistant-heading { display: block; }
  .assistant-heading h1 { font-size: 26px; }
  .mode-badge { display: inline-block; margin-top: 14px; }
  .assistant-shell { grid-template-columns: minmax(0, 1fr); }
  .conversation-panel { border-right: 0; border-bottom: 1px solid #e2e6ea; padding: 12px; max-height: 210px; overflow-y: auto; }
  .new-chat { margin-bottom: 14px; }
  .retention-note { display: none; }
  .chat-toolbar { padding: 12px; flex-wrap: wrap; }
  .message-list { height: 370px; padding: 20px 14px; }
  .composer { padding: 14px 12px; }
  .composer-row { gap: 8px; }
  .composer-row button { padding: 10px; }
  .composer-foot { font-size: 9px; }
}
</style>
