<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import PaginationBar from '../components/PaginationBar.vue'
import { pageItems, pageQuery } from '../api/pagination'
import ResourcePreviewDialog from '../components/ResourcePreviewDialog.vue'
import { usePagination, type PageEnvelope } from '../composables/usePagination'
import { isPreviewable, type PreviewTarget } from '../components/resourcePreview'

type Course = { id: number; title: string; code: string }
type Resource = {
  id: number
  title: string
  status: string
  sizeBytes: number
  resourceType: string
  mimeType: string | null
  visibility: string
  createdAt: string
}
type Ingestion = {
  resourceId: number
  status: string
  attempts: number
  errorCode: string | null
  startedAt: string | null
  finishedAt: string | null
}

const courses = ref<Course[]>([])
const courseId = ref('')
const title = ref('')
const visibility = ref('course')
const file = ref<File | null>(null)
const message = ref('')
const messageTone = ref<'ok' | 'error'>('ok')
const busy = ref(false)
const coursesError = ref('')
const courseCode = ref('')
const courseTitle = ref('')
const retryingId = ref<number | null>(null)
const expandedId = ref<number | null>(null)
const ingestion = ref<Ingestion | null>(null)
const ingestionLoading = ref(false)
const ingestionError = ref('')
const previewTarget = ref<PreviewTarget | null>(null)
const dragging = ref(false)
const filterStatus = ref('')
const keyword = ref('')
const confirmState = ref<{ item: Resource; action: 'publish' | 'withdraw' } | null>(null)
const confirming = ref(false)
const {
  items: resources,
  total: resourcesTotal,
  page: resourcesPage,
  size: resourcesSize,
  loading: resourcesLoading,
  error: resourcesError,
  load: loadResourcePage,
  goTo: goToResourcePage,
  reset: resetResources,
  dispose: disposeResources,
} = usePagination<Resource>(async ({ page, size, signal }) => {
  if (!courseId.value) return { items: [], total: 0, page, size }
  const params = new URLSearchParams({ page: String(page), size: String(size) })
  if (filterStatus.value) params.set('status', filterStatus.value)
  if (keyword.value.trim()) params.set('q', keyword.value.trim())
  const response = await request('/api/v1/courses/' + courseId.value + '/resources?' + params, { signal })
  if (!response.ok) throw new Error('资源列表加载失败，请稍后重试。')
  return await response.json() as PageEnvelope<Resource>
}, { size: 10 })
let filterTimer: ReturnType<typeof setTimeout> | undefined

const statusFilters = [
  { value: '', label: '全部' },
  { value: 'published', label: '已发布' },
  { value: 'ready', label: '待发布' },
  { value: 'draft', label: '草稿' },
  { value: 'failed', label: '解析失败' },
  { value: 'withdrawn', label: '已撤回' },
]
const statusLabels: Record<string, string> = {
  published: '已发布',
  ready: '待发布',
  processing: '解析中',
  draft: '草稿',
  withdrawn: '已撤回',
  failed: '解析失败',
}
const ingestionLabels: Record<string, string> = {
  queued: '排队中',
  running: '解析中',
  succeeded: '已完成',
  failed: '失败',
}
const failedCount = computed(() => resources.value.filter((item) => item.status === 'failed').length)

function statusLabel(value: string) {
  return statusLabels[value] ?? value
}
function canPreview(item: Resource) {
  return isPreviewable(item.mimeType)
}
function mimeLabel(mime: string | null) {
  if (!mime) return '文件'
  if (mime === 'application/pdf') return 'PDF'
  if (mime.includes('wordprocessingml')) return 'Word'
  if (mime.includes('presentationml')) return 'PowerPoint'
  if (mime.startsWith('image/')) return mime.slice(6).toUpperCase()
  return mime.split('/').pop()?.toUpperCase() ?? mime
}
function openPreview(item: Resource) {
  previewTarget.value = { id: item.id, title: item.title, mimeType: item.mimeType }
}
function ingestionLabel(value: string) {
  return ingestionLabels[value] ?? value
}
function ingestionHint(code: string) {
  if (code === 'PARSE_FAILED') return '文档解析失败，可能是文件损坏或格式不受支持。可修复文件后重新上传，或直接重试。'
  if (code === 'INDEX_FAILED') return '文本索引失败，通常与 AI 服务暂时不可用有关，可稍后重试。'
  return '解析未完成，请结合错误码排查，或稍后重试。'
}
function formatSize(bytes: number) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / 1024 / 1024).toFixed(1) + ' MB'
}
function formatDate(value: string | null) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}
async function request(path: string, init: RequestInit = {}) {
  return fetch(path, { credentials: 'include', ...init })
}
async function writeRequest(path: string, method: 'POST' | 'DELETE') {
  await request('/api/v1/auth/csrf')
  return request(path, { method, headers: { 'X-XSRF-TOKEN': csrfToken() } })
}
async function responseMessage(response: Response, fallback: string) {
  try {
    const data = await response.json() as { message?: string }
    return data.message || fallback
  } catch {
    return fallback
  }
}
function notify(text: string, tone: 'ok' | 'error') {
  message.value = text
  messageTone.value = tone
}

async function loadCourses() {
  coursesError.value = ''
  try {
    const response = await request('/api/v1/courses?' + pageQuery(0, 100))
    if (!response.ok) throw new Error('课程列表加载失败，请稍后重试。')
    courses.value = pageItems(await response.json() as Course[] | { items: Course[] })
    if (!courseId.value && courses.value.length) courseId.value = String(courses.value[0].id)
  } catch (cause) {
    coursesError.value = cause instanceof Error ? cause.message : '课程列表加载失败。'
  }
}

async function loadResources() {
  expandedId.value = null
  ingestion.value = null
  ingestionError.value = ''
  if (!courseId.value) {
    resetResources()
    return
  }
  await loadResourcePage(0)
}

function changeResourcePage(target: number) {
  void goToResourcePage(target)
}

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.pdf', '.pptx', '.docx']

function acceptFile(candidate: File | null | undefined) {
  if (!candidate) return
  const lower = candidate.name.toLowerCase()
  if (!ALLOWED_EXTENSIONS.some((extension) => lower.endsWith(extension))) {
    notify('只支持 PDF、PPTX、DOCX 文件。请重新选择。', 'error')
    return
  }
  if (candidate.size > MAX_UPLOAD_BYTES) {
    notify('文件超过 50 MB 上限，请压缩或拆分后再上传。', 'error')
    return
  }
  file.value = candidate
  if (!title.value.trim()) title.value = candidate.name.replace(/\.[^.]+$/, '')
  notify(`已选择「${candidate.name}」，确认标题与可见范围后上传。`, 'ok')
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  acceptFile(input.files?.[0])
}

function onDrop(event: DragEvent) {
  dragging.value = false
  acceptFile(event.dataTransfer?.files?.[0])
}

async function upload() {
  if (!courseId.value || !file.value || busy.value) return
  busy.value = true
  message.value = ''
  try {
    await request('/api/v1/auth/csrf')
    const body = new FormData()
    body.set('title', title.value || file.value.name)
    body.set('visibility', visibility.value)
    body.set('file', file.value)
    const response = await request('/api/v1/courses/' + courseId.value + '/resources', {
      method: 'POST',
      headers: { 'X-XSRF-TOKEN': csrfToken() },
      body,
    })
    if (!response.ok) throw new Error(await responseMessage(response, '上传失败，请检查文件格式与课程权限。'))
    title.value = ''
    file.value = null
    notify('上传完成，资源状态为待审核。发布后学生才能检索与下载。', 'ok')
    await loadResources()
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '上传失败。', 'error')
  } finally {
    busy.value = false
  }
}

async function transition(item: Resource, action: 'publish' | 'withdraw') {
  message.value = ''
  try {
    const response = await writeRequest('/api/v1/resources/' + item.id + '/' + action, 'POST')
    if (!response.ok) throw new Error(await responseMessage(response, '状态更新失败，请检查课程权限。'))
    notify(action === 'publish' ? '资源已发布。' : '资源已撤回。', 'ok')
    await loadResources()
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '状态更新失败。', 'error')
  }
}

function askTransition(item: Resource, action: 'publish' | 'withdraw') {
  confirmState.value = { item, action }
}

async function confirmTransition() {
  if (!confirmState.value || confirming.value) return
  confirming.value = true
  const { item, action } = confirmState.value
  try {
    await transition(item, action)
  } finally {
    confirming.value = false
    confirmState.value = null
  }
}

async function loadIngestion(resourceId: number) {
  ingestionLoading.value = true
  ingestionError.value = ''
  ingestion.value = null
  try {
    const response = await request('/api/v1/resources/' + resourceId + '/ingestion')
    if (response.status === 404) {
      ingestionError.value = '暂无解析记录，可能尚未开始解析。'
      return
    }
    if (!response.ok) throw new Error('无法读取解析记录，请稍后重试。')
    ingestion.value = await response.json() as Ingestion
  } catch (cause) {
    ingestionError.value = cause instanceof Error ? cause.message : '无法读取解析记录。'
  } finally {
    ingestionLoading.value = false
  }
}

async function toggleIngestion(item: Resource) {
  if (expandedId.value === item.id) {
    expandedId.value = null
    return
  }
  expandedId.value = item.id
  await loadIngestion(item.id)
}

async function retry(item: Resource) {
  if (retryingId.value !== null) return
  retryingId.value = item.id
  message.value = ''
  try {
    const response = await writeRequest('/api/v1/resources/' + item.id + '/retry', 'POST')
    if (!response.ok) throw new Error(await responseMessage(response, '重试失败，请稍后再次重试。'))
    notify('已重新触发解析，资源状态即将更新。', 'ok')
    if (expandedId.value === item.id) await loadIngestion(item.id)
    await loadResources()
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '重试失败。', 'error')
  } finally {
    retryingId.value = null
  }
}

async function createCourse() {
  if (!courseCode.value.trim() || !courseTitle.value.trim()) return
  message.value = ''
  try {
    await request('/api/v1/auth/csrf')
    const response = await request('/api/v1/courses', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-XSRF-TOKEN': csrfToken() },
      body: JSON.stringify({ code: courseCode.value.trim(), title: courseTitle.value.trim(), description: '' }),
    })
    if (!response.ok) throw new Error(await responseMessage(response, '创建课程失败，请确认课程编码未重复。'))
    const created = await response.json() as Course
    courses.value.push(created)
    courseId.value = String(created.id)
    courseCode.value = ''
    courseTitle.value = ''
    notify('课程已创建，现在可以上传第一份课程资料。', 'ok')
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '创建课程失败。', 'error')
  }
}

watch([filterStatus, keyword], () => {
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => {
    if (courseId.value) void loadResourcePage(0)
  }, 250)
})

onBeforeUnmount(() => {
  clearTimeout(filterTimer)
  disposeResources()
})

onMounted(loadCourses)
watch(courseId, () => {
  filterStatus.value = ''
  keyword.value = ''
  loadResources()
})
</script>

<template>
  <div class="manager-shell">
    <AppHeader />
    <main class="manager-page">
      <nav class="crumbs" aria-label="面包屑">
        <RouterLink to="/teacher">← 教师工作台</RouterLink>
      </nav>

      <header class="head">
        <span class="kicker">RESOURCE OPERATIONS</span>
        <h1>课程资源管理</h1>
        <p>上传 PDF、PPTX 或 DOCX；文件保存在配置的本地目录，发布与撤回会记录审计事件。解析失败的资源会显示「解析失败」徽标，可查看原因并重试。</p>
      </header>

      <p v-if="message" class="notice" :class="messageTone" role="status">{{ message }}</p>

      <p v-if="coursesError" class="notice error" role="alert">
        {{ coursesError }}
        <button type="button" class="inline-action" @click="loadCourses">重试</button>
      </p>

      <form v-if="!coursesError && !courses.length" class="panel create-course" @submit.prevent="createCourse">
        <h2>先创建一门课程</h2>
        <p class="muted">上传资料前需要至少一门课程。创建后即可在本页管理课程资源。</p>
        <div class="field-grid">
          <label>课程编码<input v-model="courseCode" required maxlength="64" placeholder="例如 MATH101" /></label>
          <label>课程名称<input v-model="courseTitle" required maxlength="200" placeholder="例如 数学建模方法与实践" /></label>
        </div>
        <button class="primary" type="submit">创建课程</button>
      </form>

      <template v-else-if="courses.length">
        <section class="panel">
          <div class="panel-head">
            <h2>选择课程</h2>
            <span>{{ courses.length }} 门可管理课程</span>
          </div>
          <label class="course-select">
            当前课程
            <select v-model="courseId">
              <option v-for="course in courses" :key="course.id" :value="String(course.id)">{{ course.code }} · {{ course.title }}</option>
            </select>
          </label>

          <form class="upload-form" @submit.prevent="upload">
            <div class="field-grid">
              <label>资源标题<input v-model="title" maxlength="240" placeholder="默认使用文件名" /></label>
              <label>
                可见范围
                <select v-model="visibility">
                  <option value="course">课程成员</option>
                  <option value="public">公开</option>
                </select>
              </label>
            </div>
            <label
              class="dropzone"
              :class="{ dragging, filled: !!file }"
              @dragover.prevent="dragging = true"
              @dragleave.prevent="dragging = false"
              @drop.prevent="onDrop"
            >
              <input class="file-input" type="file" accept=".pdf,.pptx,.docx" @change="onFileChange" />
              <span class="dropzone-mark">PDF · PPTX · DOCX</span>
              <strong>{{ file ? file.name : '把文件拖到这里，或点击选择' }}</strong>
              <small>{{ file ? formatSize(file.size) + ' · 点击可重新选择' : '单个文件不超过 50 MB；上传后需发布，学生才能检索与下载。' }}</small>
            </label>
            <div class="form-actions">
              <button class="primary" type="submit" :disabled="busy || !courseId || !file">{{ busy ? '正在上传…' : '上传资源' }}</button>
              <span v-if="file" class="muted">{{ file.name }}</span>
            </div>
          </form>
        </section>

        <section class="panel">
          <div class="panel-head">
            <h2>资源列表</h2>
            <span>
              {{ resourcesLoading ? '加载中…' : resourcesTotal + ' 份' }}
              <em v-if="failedCount" class="failed-count">· 本页解析失败 {{ failedCount }} 份</em>
            </span>
          </div>

          <p v-if="resourcesError" class="inline-error" role="alert">
            {{ resourcesError }}
            <button type="button" class="inline-action" @click="loadResources">重试</button>
          </p>
          <template v-else>
            <div class="resource-toolbar">
              <div class="status-filters" role="group" aria-label="按状态筛选资源">
                <button
                  v-for="option in statusFilters"
                  :key="option.value"
                  type="button"
                  class="filter-chip"
                  :class="{ active: filterStatus === option.value }"
                  @click="filterStatus = option.value"
                >{{ option.label }}</button>
              </div>
              <input v-model="keyword" class="search-input" type="search" placeholder="搜索资源标题" aria-label="搜索资源标题" />
            </div>
            <ul v-if="resources.length" class="resource-list">
            <li v-for="item in resources" :key="item.id" class="resource-item">
              <div class="resource-row">
                <div class="resource-main">
                  <div class="resource-title">
                    <strong>{{ item.title }}</strong>
                    <span class="badge" :class="item.status">{{ statusLabel(item.status) }}</span>
                  </div>
                  <small :title="item.mimeType || ''">
                    {{ mimeLabel(item.mimeType) }}
                    · {{ formatSize(item.sizeBytes) }}
                    <template v-if="item.createdAt"> · {{ formatDate(item.createdAt) }}</template>
                    <template v-if="item.visibility === 'public'"> · 公开</template>
                  </small>
                </div>
                <div class="resource-actions">
                  <button v-if="canPreview(item)" type="button" @click="openPreview(item)">预览</button>
                  <a :href="'/api/v1/resources/' + item.id + '/download'">下载</a>
                  <button v-if="item.status === 'ready' || item.status === 'withdrawn'" type="button" @click="askTransition(item, 'publish')">发布</button>
                  <button v-if="item.status === 'published'" type="button" @click="askTransition(item, 'withdraw')">撤回</button>
                  <template v-if="item.status === 'failed'">
                    <button type="button" @click="toggleIngestion(item)">{{ expandedId === item.id ? '收起原因' : '查看原因' }}</button>
                    <button class="retry" type="button" :disabled="retryingId === item.id" @click="retry(item)">
                      {{ retryingId === item.id ? '重试中…' : '重试' }}
                    </button>
                  </template>
                </div>
              </div>

              <div v-if="expandedId === item.id" class="ingestion">
                <p v-if="ingestionLoading" class="muted">正在读取解析记录…</p>
                <p v-else-if="ingestionError" class="ingestion-note">{{ ingestionError }}</p>
                <template v-else-if="ingestion">
                  <dl class="ingestion-grid">
                    <div><dt>解析状态</dt><dd>{{ ingestionLabel(ingestion.status) }}</dd></div>
                    <div><dt>尝试次数</dt><dd>{{ ingestion.attempts }}</dd></div>
                    <div><dt>错误码</dt><dd>{{ ingestion.errorCode || '—' }}</dd></div>
                    <div><dt>开始时间</dt><dd>{{ formatDate(ingestion.startedAt) || '—' }}</dd></div>
                    <div><dt>结束时间</dt><dd>{{ formatDate(ingestion.finishedAt) || '—' }}</dd></div>
                  </dl>
                  <p v-if="ingestion.errorCode" class="ingestion-hint">{{ ingestionHint(ingestion.errorCode) }}</p>
                </template>
              </div>
            </li>
            </ul>
            <p v-else class="empty">
              没有匹配当前筛选条件的资源。
              <button type="button" class="inline-action" @click="filterStatus = ''; keyword = ''">清除筛选</button>
            </p>
            <PaginationBar
              v-if="resourcesTotal > 0"
              :total="resourcesTotal"
              :page="resourcesPage"
              :size="resourcesSize"
              :disabled="resourcesLoading"
              @change="changeResourcePage"
            />
          </template>
        </section>
      </template>
    </main>
    <ResourcePreviewDialog :resource="previewTarget" @close="previewTarget = null" />
    <div v-if="confirmState" class="modal-backdrop" @click.self="confirmState = null">
      <section class="modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
        <h2 id="confirm-title">{{ confirmState.action === 'publish' ? '发布这份资源？' : '撤回这份资源？' }}</h2>
        <p class="modal-sub">{{ confirmState.item.title }}</p>
        <p class="modal-copy">
          {{ confirmState.action === 'publish'
            ? '发布后，课程成员可以在课程详情中下载，AI 助手也会检索这份资料。请确认文件内容与版权均已核对。'
            : '撤回后，学生将无法下载，AI 助手会立即停止检索这份资料；已产生的历史回答不受影响。' }}
        </p>
        <div class="modal-actions">
          <button class="ghost" type="button" :disabled="confirming" @click="confirmState = null">取消</button>
          <button
            :class="confirmState.action === 'withdraw' ? 'danger' : 'primary'"
            type="button"
            :disabled="confirming"
            @click="confirmTransition"
          >{{ confirming ? '处理中…' : confirmState.action === 'publish' ? '确认发布' : '确认撤回' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.manager-shell{min-height:100vh;background:var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.manager-page{max-width:1000px;margin:0 auto;padding:28px 24px 72px}
.crumbs{display:flex;gap:8px;margin-bottom:16px;font-size:var(--mh-text-sm,12px)}
.crumbs a{color:var(--mh-accent,#6d64c8);text-decoration:none}
.crumbs a:hover{text-decoration:underline}
.head{margin-bottom:18px}
.kicker{font-size:10px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
.head h1{margin:8px 0 6px;font-size:clamp(22px,3vw,28px)}
.head p{margin:0;max-width:720px;color:var(--mh-muted,#85889b);font-size:13px;line-height:1.75}
.notice{margin:0 0 16px;padding:11px 13px;border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-muted,#85889b);font-size:13px}
.notice.ok{border-color:#d6ecd9;color:var(--mh-ok-fg,#2f7d4f)}
.notice.error{border-color:#f3d6da;color:var(--mh-error-fg,#b33c4a)}
.panel{margin-top:18px;padding:20px 22px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px)}
.panel-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px}
.panel-head h2{margin:0;font-size:var(--mh-text-xl,17px)}
.panel-head span{font-size:12px;color:var(--mh-muted,#85889b)}
.failed-count{font-style:normal;color:var(--mh-error-fg,#b33c4a)}
.create-course h2{margin:0 0 6px;font-size:17px}
.create-course .primary{margin-top:12px}
.course-select{display:grid;gap:6px;max-width:420px;margin-bottom:16px;font-size:12px;color:var(--mh-ink-soft,#55566a)}
.course-select select{padding:9px 10px;border:1px solid #e4e4ed;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);font:inherit;font-size:13px;color:var(--mh-ink,#202238)}
.upload-form{padding-top:14px;border-top:1px solid #f1f0f7}
.field-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.field-grid label{display:grid;gap:6px;font-size:12px;color:var(--mh-ink-soft,#55566a)}
.field-grid input,.field-grid select{padding:9px 10px;border:1px solid #e4e4ed;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);font:inherit;font-size:13px;color:var(--mh-ink,#202238);min-width:0}
.field-grid input[type=file]{padding:6px;font-size:12px}
.dropzone{position:relative;display:flex;flex-direction:column;align-items:center;gap:4px;margin-top:12px;padding:20px 16px;border:1.5px dashed #d9d7ea;border-radius:var(--mh-radius-sm,10px);background:#fbfbff;text-align:center;cursor:pointer;transition:border-color var(--mh-motion-fast,180ms),background var(--mh-motion-fast,180ms)}
.dropzone:hover{border-color:var(--mh-accent,#6d64c8);background:var(--mh-accent-soft,#f8f7ff)}
.dropzone.dragging{border-color:var(--mh-accent,#6d64c8);background:var(--mh-accent-soft,#f1efff);box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 24%))}
.dropzone.filled{border-style:solid;border-color:#c9c2f2}
.file-input{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);border:0}
.dropzone-mark{font-size:10px;letter-spacing:.12em;color:var(--mh-accent-ink,#8178ca)}
.dropzone strong{font-size:13px;color:var(--mh-ink,#202238);word-break:break-all;max-width:100%}
.dropzone small{color:var(--mh-muted,#85889b);font-size:11px}
.resource-toolbar{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px}
.status-filters{display:flex;gap:6px;flex-wrap:wrap}
.filter-chip{padding:4px 10px;border:1px solid var(--mh-line,#e4e4ed);border-radius:var(--mh-radius-pill,999px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);font:inherit;font-size:11px;cursor:pointer}
.filter-chip:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.filter-chip.active{border-color:#c9c2f2;background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb)}
.search-input{width:200px;max-width:100%;padding:7px 10px;border:1px solid var(--mh-line,#e4e4ed);border-radius:var(--mh-radius-xs,8px);font:inherit;font-size:12px;background:var(--mh-surface,#fff);color:var(--mh-ink,#202238)}
.modal-backdrop{position:fixed;inset:0;z-index:110;display:flex;align-items:center;justify-content:center;padding:20px;background:rgb(9 15 35 / 55%)}
.modal{width:min(440px,100%);padding:22px;background:var(--mh-surface,#fff);border-radius:var(--mh-radius-md,14px);box-shadow:0 30px 80px rgb(5 12 35 / 30%)}
.modal h2{margin:0;font-size:18px;color:var(--mh-ink,#17213d)}
.modal-sub{margin:6px 0 10px;color:var(--mh-muted,#78839e);font-size:12px;word-break:break-word}
.modal-copy{margin:0;color:var(--mh-ink-soft,#44516f);font-size:12px;line-height:1.75}
.modal-actions{display:flex;justify-content:flex-end;gap:10px;margin-top:18px}
.modal-actions .ghost{padding:8px 14px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);font:inherit;font-size:12px;cursor:pointer}
.modal-actions .danger{padding:8px 14px;border:0;border-radius:var(--mh-radius-xs,8px);background:var(--mh-error-fg,#b33c4a);color:#fff;font:inherit;font-size:12px;cursor:pointer}
.modal-actions button:disabled{opacity:.6;cursor:default}
.form-actions{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-top:12px}
.primary{display:inline-flex;align-items:center;justify-content:center;padding:9px 15px;border:0;border-radius:var(--mh-radius-xs,8px);background:var(--mh-accent,#6d64c8);color:#fff;font-size:13px;cursor:pointer}
.primary:hover{background:var(--mh-accent-ink,#5e56bb)}
.primary:disabled{opacity:.55;cursor:default}
.muted{color:var(--mh-muted,#85889b);font-size:13px}
.empty{margin:0;padding:14px;border:1px dashed var(--mh-line,#e3e1ee);border-radius:var(--mh-radius-xs,8px);color:var(--mh-muted,#85889b);font-size:13px}
.inline-error{display:flex;align-items:center;flex-wrap:wrap;gap:10px;color:var(--mh-error-fg,#b33c4a);font-size:13px}
.inline-action{border:0;background:transparent;color:var(--mh-accent,#6d64c8);font-size:13px;cursor:pointer;padding:0}
.resource-list{list-style:none;margin:0;padding:0}
.resource-item{border-top:1px solid #f1f0f7}
.resource-item:first-child{border-top:0}
.resource-row{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:13px 0}
.resource-main{min-width:0}
.resource-title{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.resource-title strong{font-size:var(--mh-text-lg,14px);color:var(--mh-ink,#202238);word-break:break-word}
.resource-main small{display:block;margin-top:5px;color:var(--mh-muted,#9a9aac);font-size:11px;line-height:1.5}
.badge{display:inline-flex;align-items:center;padding:3px 9px;border-radius:var(--mh-radius-pill,999px);background:#f1f0f6;color:#68687c;font-size:11px}
.badge.published{background:var(--mh-ok-bg,#e8f6ec);color:var(--mh-ok-fg,#2f7d4f)}
.badge.failed{background:var(--mh-error-bg,#fbeced);color:var(--mh-error-fg,#b33c4a)}
.badge.ready,.badge.processing,.badge.draft{background:var(--mh-warn-bg,#fdf3e3);color:var(--mh-warn-fg,#a8722a)}
.resource-actions{display:flex;align-items:center;flex-wrap:wrap;gap:10px;flex-shrink:0}
.resource-actions a{color:var(--mh-accent,#6d64c8);font-size:12px;text-decoration:none}
.resource-actions button{padding:6px 11px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);font-size:12px;cursor:pointer}
.resource-actions button:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.resource-actions button:disabled{opacity:.55;cursor:default}
.resource-actions .retry{border-color:var(--mh-accent,#6d64c8);background:var(--mh-accent,#6d64c8);color:#fff}
.resource-actions .retry:hover{background:var(--mh-accent-ink,#5e56bb);color:#fff}
.ingestion{margin:0 0 14px;padding:14px 16px;background:var(--mh-fog,#f8f9fc);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-sm,10px)}
.ingestion-note{margin:0;color:var(--mh-muted,#85889b);font-size:13px}
.ingestion-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px 18px;margin:0}
.ingestion-grid dt{font-size:11px;color:var(--mh-muted,#85889b)}
.ingestion-grid dd{margin:3px 0 0;font-size:13px;color:var(--mh-ink,#202238);word-break:break-all}
.ingestion-hint{margin:12px 0 0;padding-top:10px;border-top:1px solid var(--mh-line,#e7eaf2);color:var(--mh-warn-fg,#a8722a);font-size:12px;line-height:1.7}
@media(max-width:700px){
  .manager-page{padding:22px 16px 56px}
  .resource-row{flex-direction:column;align-items:flex-start;gap:10px}
  .resource-actions{gap:8px}
  .panel{padding:16px}
  .resource-toolbar{flex-direction:column;align-items:stretch}
  .search-input{width:100%}
  .dropzone{padding:16px 12px}
}
</style>