<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import ResourcePreviewDialog from '../components/ResourcePreviewDialog.vue'
import type { PreviewTarget } from '../components/resourcePreview'
import { pageItems, pageQuery } from '../api/pagination'
import { renderAnswer } from '../utils/answerRenderer'

type Session = { id: number; title: string; createdAt: string }
type Citation = { ordinal: number; resourceId: number; title: string; locatorType: string; locatorValue: string; excerpt?: string | null }
type Message = { id: number; role: string; content: string; citations?: Citation[] }

const sessions = ref<Session[]>([])
const current = ref<Session | null>(null)
const messages = ref<Message[]>([])
const question = ref('')
const busy = ref(false)
const notice = ref('')
const noticeTone = ref<'ok' | 'error'>('ok')
const loadingSession = ref(false)
const messageList = ref<HTMLElement | null>(null)
const previewTarget = ref<PreviewTarget | null>(null)
const previewContext = ref('')
const previewExcerpt = ref('')

const suggestions = [
  '线性规划的标准形式和求解步骤是什么？',
  '如何判断一个评价模型是否合理？',
  '灵敏度分析应该怎么写进论文？',
  '给我一个数学建模论文摘要的结构示例。',
]
const canSend = computed(() => question.value.trim().length > 0 && !busy.value)

function csrf() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}
async function api(path: string, init: RequestInit = {}) {
  return fetch(path, { credentials: 'include', ...init })
}
async function post(path: string, body: unknown) {
  await api('/api/v1/auth/csrf')
  return api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-XSRF-TOKEN': csrf() },
    body: JSON.stringify(body),
  })
}
function notify(text: string, tone: 'ok' | 'error' = 'ok') {
  notice.value = text
  noticeTone.value = tone
}
function citationLabel(citation: Citation) {
  if (citation.locatorType === 'page') return `第 ${citation.locatorValue} 页`
  if (citation.locatorType === 'slide') return `第 ${citation.locatorValue} 张幻灯片`
  if (citation.locatorType === 'table_row') return `表格行 ${citation.locatorValue}`
  return `段落 ${citation.locatorValue}`
}
async function openCitation(citation: Citation) {
  try {
    const response = await api('/api/v1/resources/' + citation.resourceId)
    if (response.ok) {
      const resource = await response.json() as { id?: number; title?: string; mimeType?: string | null }
      previewTarget.value = {
        id: citation.resourceId,
        title: resource.title || citation.title,
        mimeType: resource.mimeType ?? null,
      }
      previewContext.value = citationLabel(citation)
      previewExcerpt.value = citation.excerpt || ''
      return
    }
  } catch {
    // fall back to the download endpoint below
  }
  window.open('/api/v1/resources/' + citation.resourceId + '/download', '_blank', 'noopener')
}

async function scrollToBottom() {
  await nextTick()
  if (messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight
}

async function loadSessions() {
  const response = await api('/api/v1/chat/sessions?' + pageQuery(0, 100))
  if (!response.ok) {
    notify('会话列表加载失败，请刷新页面重试。', 'error')
    return
  }
  sessions.value = pageItems(await response.json() as Session[] | { items: Session[] })
  if (!current.value && sessions.value.length) await selectSession(sessions.value[0])
}

async function selectSession(session: Session) {
  if (current.value?.id === session.id && messages.value.length) return
  current.value = session
  loadingSession.value = true
  notice.value = ''
  try {
    const response = await api(`/api/v1/chat/sessions/${session.id}`)
    if (!response.ok) throw new Error('会话内容加载失败。')
    const conversation = await response.json() as { messages: Message[] }
    messages.value = conversation.messages
    await scrollToBottom()
  } catch (cause) {
    messages.value = []
    notify(cause instanceof Error ? cause.message : '会话内容加载失败。', 'error')
  } finally {
    loadingSession.value = false
  }
}

async function createSession(): Promise<Session | null> {
  const response = await post('/api/v1/chat/sessions', { title: '新对话' })
  if (!response.ok) {
    notify('创建会话失败，请稍后重试。', 'error')
    return null
  }
  const session = await response.json() as Session
  sessions.value.unshift(session)
  current.value = session
  messages.value = []
  return session
}

async function ask(preset?: string) {
  const content = (preset ?? question.value).trim()
  if (!content || busy.value) return
  if (!current.value) {
    const created = await createSession()
    if (!created) return
  }
  question.value = ''
  notice.value = ''
  const localMessage: Message = { id: -Date.now(), role: 'user', content }
  messages.value.push(localMessage)
  busy.value = true
  await scrollToBottom()
  try {
    const response = await post(`/api/v1/chat/sessions/${current.value!.id}/messages`, { content })
    if (!response.ok) throw new Error((await response.json() as { message?: string }).message || '暂时无法回答，请稍后重试。')
    const answer = await response.json() as {
      assistantMessageId: number
      answer: string
      citations?: Citation[]
      refused: boolean
    }
    messages.value.push({
      id: answer.assistantMessageId,
      role: 'assistant',
      content: answer.answer,
      citations: answer.citations,
    })
    if (answer.refused) notify('课程资料不足，系统没有依据资料作答。')
    if (current.value?.title === '新对话' && content.length > 0) {
      current.value = { ...current.value, title: content.slice(0, 24) }
    }
    await scrollToBottom()
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '请求失败，请稍后重试。', 'error')
  } finally {
    busy.value = false
    await scrollToBottom()
  }
}

async function rate(messageId: number, rating: number) {
  if (messageId <= 0) return
  const response = await post(`/api/v1/chat/messages/${messageId}/feedback`, { rating })
  notify(response.ok ? '反馈已保存，谢谢。' : '反馈保存失败，请稍后重试。', response.ok ? 'ok' : 'error')
}

async function clearSession() {
  if (!current.value || busy.value) return
  const session = current.value
  if (!window.confirm(`确定清空「${session.title}」及其全部消息吗？此操作不可撤销。`)) return
  try {
    await api('/api/v1/auth/csrf')
    const response = await api(`/api/v1/chat/sessions/${session.id}`, {
      method: 'DELETE',
      headers: { 'X-XSRF-TOKEN': csrf() },
    })
    if (!response.ok) throw new Error('清空会话失败，请稍后重试。')
    sessions.value = sessions.value.filter((item) => item.id !== session.id)
    current.value = null
    messages.value = []
    notify('会话已清空。', 'ok')
    if (sessions.value.length) await selectSession(sessions.value[0])
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '清空会话失败。', 'error')
  }
}

onMounted(loadSessions)
</script>

<template>
  <div class="assistant-shell">
    <AppHeader />
    <main class="assistant-page">
      <aside class="session-panel">
        <div class="session-head">
          <h2>学习助手</h2>
          <button class="new-session" type="button" @click="createSession">＋ 新建</button>
        </div>
        <p v-if="!sessions.length" class="session-empty">还没有会话。新建会话或直接在右侧提问即可。</p>
        <ul v-else class="session-list">
          <li v-for="session in sessions" :key="session.id">
            <button
              type="button"
              class="session-item"
              :class="{ selected: current?.id === session.id }"
              :aria-current="current?.id === session.id ? 'true' : undefined"
              @click="selectSession(session)"
            >{{ session.title }}</button>
          </li>
        </ul>
        <RouterLink class="back-workspace" to="/student">← 返回学生工作台</RouterLink>
      </aside>

      <section class="conversation">
        <header class="conversation-head">
          <div>
            <strong>{{ current?.title || '新对话' }}</strong>
            <span>仅检索你有权访问的已发布资料，回答附带出处</span>
          </div>
          <button v-if="current" class="clear-session" type="button" :disabled="busy" @click="clearSession">清空会话</button>
        </header>

        <div ref="messageList" class="messages">
          <div v-if="!messages.length && !loadingSession" class="welcome">
            <span class="section-kicker">MATHHUB AI</span>
            <h1>一起拆解建模问题</h1>
            <p>描述你卡住的地方，助手会先检索课程资料，再给出带页码或幻灯片标注的回答。资料不足时会明确说明。</p>
            <div class="suggestions" aria-label="建议问题">
              <button v-for="prompt in suggestions" :key="prompt" type="button" class="suggestion" @click="ask(prompt)">
                <span>{{ prompt }}</span>
                <span class="suggestion-arrow" aria-hidden="true">↗</span>
              </button>
            </div>
          </div>

          <p v-if="loadingSession" class="loading-line" role="status">正在加载会话…</p>

          <article v-for="message in messages" :key="message.id" class="message" :class="message.role">
            <strong>{{ message.role === 'user' ? '我' : 'MathHub 助手' }}</strong>
            <div v-if="message.role === 'assistant'" class="answer-body" v-html="renderAnswer(message.content)"></div>
            <p v-else>{{ message.content }}</p>
            <div v-if="message.citations?.length" class="citations">
              <span class="citations-label">引用资料 · 点击预览</span>
              <a
                v-for="citation in message.citations"
                :key="citation.ordinal"
                :href="`/api/v1/resources/${citation.resourceId}/download`"
                target="_blank"
                rel="noopener"
                :title="`预览引用：${citation.title}（${citationLabel(citation)}）`"
                @click.prevent="openCitation(citation)"
              >
                <b>[{{ citation.ordinal }}]</b> {{ citation.title }} · {{ citationLabel(citation) }}
              </a>
              <small class="citations-help">点击引用在站内预览；DOCX/PPTX 可下载后用 Office 打开。</small>
            </div>
            <div v-if="message.role === 'assistant' && message.id > 0" class="rating">
              <button type="button" @click="rate(message.id, 1)">有帮助</button>
              <button type="button" @click="rate(message.id, -1)">没帮助</button>
            </div>
          </article>

          <p v-if="busy" class="loading-line" role="status">正在检索课程资料并整理回答…</p>
        </div>

        <p v-if="notice" class="notice" :class="noticeTone" role="status">{{ notice }}</p>

        <form class="composer" @submit.prevent="ask()">
          <label class="sr-only" for="assistant-question">输入问题</label>
          <textarea
            id="assistant-question"
            v-model="question"
            rows="2"
            maxlength="4000"
            placeholder="输入你的建模或课程问题，例如：线性规划的对偶问题怎么理解？"
            @keydown.ctrl.enter.prevent="ask()"
            @keydown.meta.enter.prevent="ask()"
          />
          <div class="composer-actions">
            <small>Ctrl / ⌘ + Enter 发送</small>
            <button type="submit" :disabled="!canSend">{{ busy ? '回答中…' : '发送' }}</button>
          </div>
        </form>
      </section>
    </main>
    <ResourcePreviewDialog :resource="previewTarget" :context="previewContext" :excerpt="previewExcerpt" @close="previewTarget = null; previewContext = ''; previewExcerpt = ''" />
  </div>
</template>

<style scoped>
.assistant-shell{min-height:100vh;background:var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.assistant-page{display:grid;grid-template-columns:260px minmax(0,1fr);height:calc(100vh - 61px)}
.session-panel{display:flex;flex-direction:column;min-height:0;padding:20px 16px;background:var(--mh-surface,#fff);border-right:1px solid var(--mh-line,#ececf3)}
.session-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px}
.session-head h2{margin:0;font-size:17px}
.new-session{padding:5px 10px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-accent,#6d64c8);font:inherit;font-size:12px;cursor:pointer}
.new-session:hover{background:var(--mh-accent-soft,#f1efff)}
.session-list{flex:1;min-height:0;overflow:auto;list-style:none;margin:0;padding:0}
.session-item{display:block;width:100%;padding:10px 11px;margin-bottom:6px;border:1px solid transparent;border-radius:var(--mh-radius-xs,8px);background:transparent;color:var(--mh-ink-soft,#44516f);font:inherit;font-size:12px;text-align:left;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.session-item:hover{background:var(--mh-fog,#f4f6fb)}
.session-item.selected{background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);border-color:#e5e2fa}
.session-empty{margin:0;color:var(--mh-muted,#78839e);font-size:12px;line-height:1.7}
.back-workspace{margin-top:14px;padding-top:14px;border-top:1px solid var(--mh-line,#ececf3);color:var(--mh-accent,#6d64c8);text-decoration:none;font-size:12px}
.conversation{display:flex;flex-direction:column;min-width:0;min-height:0}
.conversation-head{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 24px;background:var(--mh-surface,#fff);border-bottom:1px solid var(--mh-line,#ececf3)}
.conversation-head strong{display:block;font-size:13px}
.conversation-head span{display:block;margin-top:2px;color:var(--mh-muted,#78839e);font-size:11px}
.clear-session{padding:6px 11px;border:1px solid #efd9dc;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-error-fg,#b33c4a);font:inherit;font-size:12px;cursor:pointer}
.clear-session:hover{background:var(--mh-error-bg,#fbeced)}
.clear-session:disabled{opacity:.55;cursor:default}
.messages{flex:1;min-height:0;overflow:auto;width:100%;max-width:900px;margin:0 auto;padding:26px 24px}
.welcome{padding:5vh 2% 2vh}
.welcome h1{margin:10px 0 8px;font-size:clamp(24px,3vw,31px)}
.welcome p{max-width:620px;margin:0;color:var(--mh-muted,#78839e);font-size:13px;line-height:1.8}
.suggestions{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:22px}
.suggestion{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:13px 14px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-sm,10px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#44516f);font:inherit;font-size:12px;line-height:1.5;text-align:left;cursor:pointer;transition:border-color var(--mh-motion-fast,180ms),box-shadow var(--mh-motion-fast,180ms)}
.suggestion:hover{border-color:var(--mh-accent,#6d64c8);box-shadow:var(--mh-shadow-sm,0 10px 30px rgb(26 42 87 / 8%))}
.suggestion-arrow{color:var(--mh-accent,#6d64c8)}
.message{max-width:780px;margin:16px auto;padding:16px 18px;border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-sm,10px);background:var(--mh-surface,#fff)}
.message.user{background:var(--mh-accent-soft,#f2f0ff);border-color:#e5e2fa}
.message strong{font-size:11px;letter-spacing:.04em;color:var(--mh-accent-ink,#625bb3)}
.message p{margin:8px 0 0;white-space:pre-wrap;line-height:1.8;font-size:13px}
.citations-help{display:block;margin-top:4px;color:var(--mh-muted,#78839e);font-size:10px;line-height:1.5}
.citations{display:grid;gap:7px;margin-top:14px;padding-top:12px;border-top:1px solid var(--mh-line,#ececf3)}
.citations-label{font-size:11px;color:var(--mh-muted,#78839e)}
.citations a{font-size:12px;color:var(--mh-accent-ink,#5d59a4);text-decoration:none;line-height:1.5}
.citations a:hover{text-decoration:underline}
.citations b{font-weight:600}
.rating{display:flex;gap:10px;margin-top:12px}
.rating button{padding:4px 9px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-pill,999px);background:transparent;color:var(--mh-muted,#78839e);font:inherit;font-size:11px;cursor:pointer}
.rating button:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.loading-line{width:max-content;max-width:100%;margin:14px auto;padding:8px 12px;border-radius:var(--mh-radius-pill,999px);background:var(--mh-fog,#f4f6fb);color:var(--mh-muted,#78839e);font-size:12px}
.notice{max-width:850px;width:calc(100% - 48px);margin:0 auto 8px;padding:9px 12px;border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-muted,#78839e);font-size:12px}
.notice.error{border-color:#f3d6da;color:var(--mh-error-fg,#b33c4a)}
.notice.ok{border-color:#d6ecd9;color:var(--mh-ok-fg,#2f7d4f)}
.composer{max-width:850px;width:calc(100% - 48px);margin:0 auto 20px;padding:12px 14px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-sm,10px)}
.composer textarea{display:block;width:100%;border:0;resize:vertical;outline:0;font:inherit;font-size:13px;color:var(--mh-ink,#202238);background:transparent}
.composer-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px}
.composer-actions small{color:var(--mh-muted,#78839e);font-size:11px}
.composer-actions button{padding:8px 16px;border:0;border-radius:var(--mh-radius-xs,8px);background:var(--mh-accent,#6d64c8);color:#fff;font:inherit;font-size:12px;cursor:pointer}
.composer-actions button:hover:not(:disabled){background:var(--mh-accent-ink,#5e56bb)}
.composer-actions button:disabled{opacity:.55;cursor:default}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
@media(max-width:900px){
  .assistant-page{grid-template-columns:1fr;height:auto;min-height:calc(100vh - 61px)}
  .session-panel{border-right:0;border-bottom:1px solid var(--mh-line,#ececf3)}
  .session-list{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px}
  .session-list li{flex-shrink:0}
  .session-item{max-width:200px;margin-bottom:0}
  .conversation{min-height:60vh}
  .messages{padding:20px 16px}
  .suggestions{grid-template-columns:1fr}
  .composer{width:calc(100% - 32px);margin-bottom:14px}
  .notice{width:calc(100% - 32px)}
}

.answer-body{font-size:14px;line-height:1.8;color:var(--mh-ink,#202238)}
.answer-body :deep(p){margin:0 0 10px}
.answer-body :deep(p:last-child){margin-bottom:0}
.answer-body :deep(strong){font-weight:600}
.answer-body :deep(ol),.answer-body :deep(ul){margin:0 0 10px 22px;padding:0}
.answer-body :deep(li){margin:4px 0}
.answer-body :deep(h1),.answer-body :deep(h2),.answer-body :deep(h3),.answer-body :deep(h4){margin:14px 0 8px;font-size:15px;font-weight:600}
.answer-body :deep(code){background:#f3f2f8;border-radius:4px;padding:1px 5px;font-size:12px}
.answer-body :deep(pre){background:#f7f8fc;border-radius:8px;padding:10px;overflow:auto}
.answer-body :deep(pre code){background:transparent;padding:0}
.answer-body :deep(a){color:var(--mh-accent-ink,#5e56bb);text-decoration:underline}
.answer-body :deep(.katex-display){overflow-x:auto;overflow-y:hidden;padding:6px 0;margin:8px 0}
.answer-body :deep(.math-fallback){font-family:ui-monospace,monospace;font-size:12px;background:#f7f8fc;padding:1px 4px;border-radius:4px}
</style>