<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppHeader from '../components/AppHeader.vue'
import { pageItems, pageQuery } from '../api/pagination'
import { renderAnswer } from '../utils/answerRenderer'

type VariableLevel = { value: string | number; count: number; percent?: number }
type DatasetVariable = {
  name: string
  label?: string | null
  type?: string | null
  type_label?: string | null
  role?: string | null
  role_label?: string | null
  n_valid?: number | null
  n_missing?: number | null
  missing_rate?: number | null
  unique?: number | null
  levels?: VariableLevel[] | null
  warnings?: string[] | null
}
type Dataset = {
  id: number
  title: string
  courseId: number | null
  uploaderId?: number | null
  rowCount?: number | null
  columnCount?: number | null
  sha256?: string | null
  status: string
  errorCode?: string | null
  errorMessage?: string | null
  createdAt?: string | null
  /** DatasetView documents a variables[] array; a profile-shaped object is tolerated for safety. */
  variables?: unknown
}
type ResultTable = {
  number?: number
  caption?: string
  columns?: Array<string | number> | null
  rows?: Array<Array<string | number | null>> | null
  note?: string
}
type ResultItem = {
  id?: string
  method?: string
  method_label?: string
  title?: string
  tables?: ResultTable[] | null
  conclusion?: string
  assumption_note?: string
  warnings?: string[] | null
  method_description?: string
  plan_rationale?: string
}
type ResultSummary = {
  title?: string
  n_analyses?: number
  n_tables?: number
  significant_findings?: string[]
}
type ResultDataset = {
  n_rows?: number
  n_columns?: number
  n_complete_rows?: number
  missing_cells?: number
  missing_rate?: number
  counts?: Record<string, number>
}
type ResultDocument = ResultItem & {
  schema_version?: string
  summary?: ResultSummary | null
  dataset?: ResultDataset | null
  results?: ResultItem[] | null
  limitations?: string[] | null
}
type RunView = {
  id: number
  datasetId: number
  mode?: string
  status: string
  result?: ResultDocument | string | null
  interpretation?: string | null
  modelName?: string | null
  warnings?: string[] | null
  durationMs?: number | null
  createdAt?: string | null
  finishedAt?: string | null
  errorCode?: string | null
  errorMessage?: string | null
}

const MAX_DATASET_BYTES = 10 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.csv', '.xlsx']
const statusLabels: Record<string, string> = { probing: '画像中', ready: '已就绪', failed: '画像失败' }
const runStatusLabels: Record<string, string> = { running: '运行中', succeeded: '成功', failed: '失败' }

const datasets = ref<Dataset[]>([])
const datasetsTotal = ref(0)
const datasetsLoading = ref(false)
const datasetsError = ref('')
const selected = ref<Dataset | null>(null)
const detailLoading = ref(false)
const detailError = ref('')

const title = ref('')
const file = ref<File | null>(null)
const dragging = ref(false)
const uploading = ref(false)
const retryingId = ref<number | null>(null)
const deletingId = ref<number | null>(null)

const goal = ref('')
const alpha = ref(0.05)
const includeInterpretation = ref(true)
const running = ref(false)
const runView = ref<RunView | null>(null)
const runError = ref('')
const exporting = ref(false)
const runHistory = ref<RunView[]>([])
const runHistoryTotal = ref(0)
const runHistoryLoading = ref(false)
const runHistoryError = ref('')
const viewedRunId = ref<number | null>(null)
const openingRunId = ref<number | null>(null)

const notice = ref('')
const noticeTone = ref<'ok' | 'error'>('ok')

const canUpload = computed(() => !!file.value && !uploading.value)
const canRun = computed(() => !!selected.value && selected.value.status === 'ready' && goal.value.trim().length > 0 && !running.value)
const selectedVariables = computed(() => normalizeVariables(selected.value?.variables))
const resultDocument = computed(() => parseResultDocument(runView.value?.result ?? null))
const resultItems = computed<ResultItem[]>(() => {
  const document = resultDocument.value
  if (!document) return []
  if (Array.isArray(document.results) && document.results.length) return document.results
  if (Array.isArray(document.tables) && document.tables.length) return [document]
  return []
})
const resultSummary = computed<ResultSummary | null>(() => {
  const summary = resultDocument.value?.summary
  if (!summary || typeof summary !== 'object') return null
  return summary
})
const summaryFindings = computed(() => resultSummary.value?.significant_findings ?? [])
const resultDataset = computed<ResultDataset | null>(() => {
  const dataset = resultDocument.value?.dataset
  if (!dataset || typeof dataset !== 'object') return null
  return dataset
})
const interpretation = computed(() => {
  const text = runView.value?.interpretation
  return typeof text === 'string' ? text.trim() : ''
})
const interpretationHtml = computed(() => renderAnswer(interpretation.value))
const totalTables = computed(() => resultItems.value.reduce((sum, item) => sum + itemTables(item).length, 0))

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
async function postJson(path: string, body: unknown) {
  await request('/api/v1/auth/csrf')
  return request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-XSRF-TOKEN': csrfToken() },
    body: JSON.stringify(body),
  })
}
async function responseMessage(response: Response, fallback: string) {
  try {
    const data = await response.json() as { message?: string }
    return data.message || fallback
  } catch {
    return fallback
  }
}
function notify(text: string, tone: 'ok' | 'error' = 'ok') {
  notice.value = text
  noticeTone.value = tone
}
function formatDate(value?: string | null) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
function formatDuration(ms?: number | null) {
  if (typeof ms !== 'number' || Number.isNaN(ms)) return ''
  return ms >= 1000 ? (ms / 1000).toFixed(1) + ' 秒' : ms + ' 毫秒'
}
function percent(value?: number | null) {
  if (typeof value !== 'number' || Number.isNaN(value)) return '—'
  return (value * 100).toFixed(1) + '%'
}
function statusLabel(value: string) {
  return statusLabels[value] ?? value
}
function runStatusLabel(value: string) {
  return runStatusLabels[value] ?? value
}
function runDurationLabel(item: RunView) {
  if (item.status === 'running') return '进行中'
  return formatDuration(item.durationMs) || '—'
}
function downloadUrl(item: Dataset) {
  return '/api/v1/analysis/datasets/' + item.id + '/download'
}
function variableMissing(variable: DatasetVariable) {
  if (typeof variable.missing_rate === 'number') return percent(variable.missing_rate)
  if (typeof variable.n_missing === 'number') return String(variable.n_missing)
  return '—'
}
function variableLevels(variable: DatasetVariable) {
  const levels = variable.levels ?? []
  if (levels.length) {
    const shown = levels.slice(0, 5).map((level) => String(level.value))
    return shown.join(' / ') + (levels.length > 5 ? ' …' : '')
  }
  if (typeof variable.unique === 'number') return variable.unique + ' 类取值'
  return '—'
}
function normalizeVariables(raw: unknown): DatasetVariable[] {
  if (Array.isArray(raw)) return raw as DatasetVariable[]
  if (raw && typeof raw === 'object') {
    const nested = (raw as { variables?: unknown }).variables
    if (Array.isArray(nested)) return nested as DatasetVariable[]
  }
  return []
}
function itemTables(item: ResultItem) {
  return item.tables ?? []
}
function itemWarnings(item: ResultItem) {
  return item.warnings ?? []
}
function tableColumns(table: ResultTable) {
  return table.columns ?? []
}
function tableRows(table: ResultTable) {
  return table.rows ?? []
}
function parseResultDocument(raw: RunView['result']): ResultDocument | null {
  if (!raw) return null
  let value: unknown = raw
  if (typeof raw === 'string') {
    try {
      value = JSON.parse(raw)
    } catch {
      return null
    }
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  return value as ResultDocument
}
function acceptFile(candidate?: File | null) {
  if (!candidate) return
  const lower = candidate.name.toLowerCase()
  if (!ALLOWED_EXTENSIONS.some((extension) => lower.endsWith(extension))) {
    notify('只支持 CSV 或 XLSX 文件，请重新选择。', 'error')
    return
  }
  if (candidate.size > MAX_DATASET_BYTES) {
    notify('文件超过 10 MB 上限，请精简数据后再上传。', 'error')
    return
  }
  file.value = candidate
  if (!title.value.trim()) title.value = candidate.name.replace(/\.[^.]+$/, '')
  notify('已选择「' + candidate.name + '」，确认标题后上传。', 'ok')
}
function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  acceptFile(input.files?.[0])
}
function onDrop(event: DragEvent) {
  dragging.value = false
  acceptFile(event.dataTransfer?.files?.[0])
}

function clearRunHistory() {
  runHistory.value = []
  runHistoryTotal.value = 0
  runHistoryError.value = ''
  viewedRunId.value = null
}
/** Batch B §1.3: newest-first page of runs for the selected dataset; envelope or legacy array. */
async function loadRunHistory(datasetId: number) {
  runHistoryLoading.value = true
  runHistoryError.value = ''
  try {
    const response = await request('/api/v1/analysis/datasets/' + datasetId + '/runs?' + pageQuery(0, 20))
    if (!response.ok) throw new Error('运行历史加载失败，请稍后重试。')
    const payload = await response.json() as RunView[] | { items: RunView[]; total?: number }
    if (selected.value?.id !== datasetId) return
    runHistory.value = pageItems(payload)
    runHistoryTotal.value = Array.isArray(payload) ? payload.length : payload.total ?? payload.items.length
  } catch (cause) {
    if (selected.value?.id !== datasetId) return
    runHistory.value = []
    runHistoryTotal.value = 0
    runHistoryError.value = cause instanceof Error ? cause.message : '运行历史加载失败。'
  } finally {
    runHistoryLoading.value = false
  }
}
function reloadRunHistory() {
  if (selected.value) void loadRunHistory(selected.value.id)
}
/** Reloads one run (result, interpretation and report target) from the history entry. */
async function openRunHistory(item: RunView) {
  if (openingRunId.value !== null) return
  openingRunId.value = item.id
  runError.value = ''
  try {
    const response = await request('/api/v1/analysis/runs/' + item.id)
    if (!response.ok) throw new Error(await responseMessage(response, '运行记录加载失败，请稍后重试。'))
    runView.value = await response.json() as RunView
    viewedRunId.value = item.id
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '运行记录加载失败，请稍后重试。', 'error')
  } finally {
    openingRunId.value = null
  }
}

async function loadDatasets() {
  datasetsLoading.value = true
  datasetsError.value = ''
  try {
    const response = await request('/api/v1/analysis/datasets?' + pageQuery(0, 50))
    if (!response.ok) throw new Error('数据集列表加载失败，请稍后重试。')
    const payload = await response.json() as Dataset[] | { items: Dataset[]; total?: number }
    datasets.value = pageItems(payload)
    datasetsTotal.value = Array.isArray(payload) ? payload.length : payload.total ?? payload.items.length
    if (selected.value && !datasets.value.some((item) => item.id === selected.value?.id)) {
      selected.value = null
      runView.value = null
      runError.value = ''
      clearRunHistory()
    }
  } catch (cause) {
    datasets.value = []
    datasetsTotal.value = 0
    datasetsError.value = cause instanceof Error ? cause.message : '数据集列表加载失败。'
  } finally {
    datasetsLoading.value = false
  }
}

async function selectDataset(item: Dataset) {
  const switching = selected.value?.id !== item.id
  detailLoading.value = true
  detailError.value = ''
  if (switching) {
    clearRunHistory()
    runView.value = null
    runError.value = ''
  }
  try {
    const response = await request('/api/v1/analysis/datasets/' + item.id)
    if (!response.ok) throw new Error('数据集详情加载失败，请稍后重试。')
    selected.value = await response.json() as Dataset
    runView.value = null
    runError.value = ''
    viewedRunId.value = null
    await loadRunHistory(item.id)
  } catch (cause) {
    selected.value = item
    detailError.value = cause instanceof Error ? cause.message : '数据集详情加载失败。'
  } finally {
    detailLoading.value = false
  }
}
function retryDetail() {
  if (selected.value) void selectDataset(selected.value)
}
function removeSelected() {
  if (selected.value) void removeDataset(selected.value)
}

async function upload() {
  if (!file.value || uploading.value) return
  uploading.value = true
  notice.value = ''
  let createdId: number | null = null
  try {
    await request('/api/v1/auth/csrf')
    const body = new FormData()
    body.set('title', title.value.trim() || file.value.name.replace(/\.[^.]+$/, ''))
    body.set('file', file.value)
    const response = await request('/api/v1/analysis/datasets', {
      method: 'POST',
      headers: { 'X-XSRF-TOKEN': csrfToken() },
      body,
    })
    if (!response.ok) throw new Error(await responseMessage(response, '上传失败，请检查文件格式与大小（CSV/XLSX，≤10 MB）。'))
    const dataset = await response.json() as Dataset
    createdId = dataset.id
    title.value = ''
    file.value = null
    notify(
      dataset.status === 'failed' ? '文件已上传，但数据画像失败，可在数据集中重试画像。' : '上传完成，数据画像已生成。',
      dataset.status === 'failed' ? 'error' : 'ok',
    )
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '上传失败，请稍后重试。', 'error')
  } finally {
    uploading.value = false
    await loadDatasets()
  }
  if (createdId !== null) {
    const created = datasets.value.find((item) => item.id === createdId)
    if (created) await selectDataset(created)
  }
}

async function retryProfile(item: Dataset) {
  if (retryingId.value !== null) return
  retryingId.value = item.id
  notice.value = ''
  try {
    const response = await writeRequest('/api/v1/analysis/datasets/' + item.id + '/profile', 'POST')
    if (!response.ok) throw new Error(await responseMessage(response, '重新画像失败，请稍后重试。'))
    const dataset = await response.json() as Dataset
    if (selected.value?.id === dataset.id) selected.value = dataset
    if (dataset.status === 'ready') notify('数据画像已重新生成。', 'ok')
    else notify('画像仍未成功：' + (dataset.errorMessage || dataset.errorCode || '请检查文件后重试。'), 'error')
    await loadDatasets()
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '重新画像失败，请稍后重试。', 'error')
  } finally {
    retryingId.value = null
  }
}

async function removeDataset(item: Dataset) {
  if (deletingId.value !== null) return
  if (!window.confirm('确定删除数据集「' + item.title + '」及其全部分析记录吗？此操作不可撤销。')) return
  deletingId.value = item.id
  notice.value = ''
  try {
    const response = await writeRequest('/api/v1/analysis/datasets/' + item.id, 'DELETE')
    if (!response.ok) throw new Error(await responseMessage(response, '删除数据集失败，请稍后重试。'))
    if (selected.value?.id === item.id) {
      selected.value = null
      runView.value = null
      runError.value = ''
      clearRunHistory()
    }
    notify('数据集已删除。', 'ok')
    await loadDatasets()
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '删除数据集失败，请稍后重试。', 'error')
  } finally {
    deletingId.value = null
  }
}

async function runAnalysis() {
  if (!canRun.value || !selected.value) return
  const dataset = selected.value
  running.value = true
  runError.value = ''
  runView.value = null
  viewedRunId.value = null
  notice.value = ''
  try {
    const response = await postJson('/api/v1/analysis/datasets/' + dataset.id + '/runs', {
      mode: 'auto',
      goal: goal.value.trim(),
      options: { alpha: Number(alpha.value), includeInterpretation: includeInterpretation.value },
    })
    if (!response.ok) throw new Error(await responseMessage(response, '分析运行失败，请稍后重试。'))
    const run = await response.json() as RunView
    runView.value = run
    viewedRunId.value = run.id
    await loadRunHistory(dataset.id)
    if (run.status === 'failed') {
      notify('分析未能完成：' + (run.errorMessage || run.errorCode || '未知原因'), 'error')
    } else {
      notify('分析完成。', 'ok')
    }
  } catch (cause) {
    runError.value = cause instanceof Error ? cause.message : '分析运行失败，请稍后重试。'
  } finally {
    running.value = false
  }
}

function reportFileName(response: Response) {
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  if (encoded?.[1]) {
    try {
      return decodeURIComponent(encoded[1])
    } catch {
      return encoded[1]
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(disposition)
  if (plain?.[1]) return plain[1]
  const base = (selected.value?.title || '数据集').replace(/[\\/:*?"<>|]/g, '-')
  return '分析报告-' + base + '-' + new Date().toISOString().slice(0, 10) + '.docx'
}
function downloadBlob(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob)
  const anchor = window.document.createElement('a')
  anchor.href = url
  anchor.download = fileName
  window.document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
async function exportReport() {
  if (!runView.value || exporting.value) return
  exporting.value = true
  notice.value = ''
  try {
    const response = await request('/api/v1/analysis/runs/' + runView.value.id + '/report?format=docx')
    if (!response.ok) throw new Error(await responseMessage(response, '报告生成失败，请稍后重试。'))
    const blob = await response.blob()
    downloadBlob(blob, reportFileName(response))
    notify('Word 报告已开始下载。', 'ok')
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '报告导出失败，请稍后重试。', 'error')
  } finally {
    exporting.value = false
  }
}

onMounted(loadDatasets)
</script>

<template>
  <div class="analysis-shell">
    <AppHeader />
    <main class="analysis-page">
      <header class="head">
        <span class="kicker">AI DATA ANALYSIS</span>
        <h1>数据分析</h1>
        <p>上传问卷或统计报表（CSV / XLSX），自动生成变量画像；用一句话描述研究目的，系统会推荐统计方法并输出三线表结果，可一键导出 Word 报告。统计数值由确定性引擎计算，AI 只负责解读。</p>
      </header>

      <p v-if="notice" class="notice" :class="noticeTone" role="status">{{ notice }}</p>

      <div class="analysis-grid">
        <aside class="side-column">
          <section class="panel upload-panel">
            <div class="panel-head">
              <h2>上传数据集</h2>
              <span>CSV / XLSX · ≤ 10 MB</span>
            </div>
            <form class="upload-form" @submit.prevent="upload">
              <label>数据集标题<input v-model="title" class="title-input" maxlength="240" placeholder="默认使用文件名" /></label>
              <label
                class="dropzone"
                :class="{ dragging, filled: !!file }"
                @dragover.prevent="dragging = true"
                @dragleave.prevent="dragging = false"
                @drop.prevent="onDrop"
              >
                <input class="file-input" type="file" accept=".csv,.xlsx" @change="onFileChange" />
                <span class="dropzone-mark">CSV · XLSX</span>
                <strong>{{ file ? file.name : '把数据文件拖到这里，或点击选择' }}</strong>
                <small>{{ file ? '点击可重新选择；上传后自动画像' : '支持 UTF-8 编码的 CSV 与 XLSX（读取第一个工作表）。' }}</small>
              </label>
              <div class="form-actions">
                <button class="primary" type="submit" :disabled="!canUpload">{{ uploading ? '上传并画像中…' : '上传并画像' }}</button>
                <span class="muted">{{ uploading ? '正在解析变量，请稍候…' : '个人数据集仅自己与管理员可见。' }}</span>
              </div>
            </form>
          </section>

          <section class="panel">
            <div class="panel-head">
              <h2>我的数据集</h2>
              <span>{{ datasetsLoading ? '加载中…' : datasetsTotal + ' 个' }}</span>
            </div>
            <p v-if="datasetsError" class="inline-error" role="alert">
              {{ datasetsError }}
              <button type="button" class="inline-action" @click="loadDatasets">重试</button>
            </p>
            <p v-else-if="datasetsLoading" class="state-line" role="status">正在加载数据集…</p>
            <p v-else-if="!datasets.length" class="empty">还没有数据集。上传 CSV 或 XLSX 开始分析。</p>
            <ul v-else class="dataset-list">
              <li v-for="item in datasets" :key="item.id" class="dataset-item" :class="{ selected: selected?.id === item.id }">
                <div class="dataset-row">
                  <button type="button" class="dataset-main" @click="selectDataset(item)">
                    <span class="dataset-title">{{ item.title }}</span>
                    <span class="badge" :class="item.status">{{ statusLabel(item.status) }}</span>
                    <small>{{ item.rowCount ?? '—' }} 行 · {{ item.columnCount ?? '—' }} 列 · {{ formatDate(item.createdAt) || '—' }}</small>
                  </button>
                  <div class="dataset-actions">
                    <a :href="downloadUrl(item)">下载</a>
                    <button v-if="item.status === 'failed'" type="button" class="retry-profile" :disabled="retryingId === item.id" @click="retryProfile(item)">
                      {{ retryingId === item.id ? '重试中…' : '重试画像' }}
                    </button>
                    <button type="button" class="danger" :disabled="deletingId === item.id" @click="removeDataset(item)">
                      {{ deletingId === item.id ? '删除中…' : '删除' }}
                    </button>
                  </div>
                </div>
                <p v-if="item.status === 'failed' && item.errorMessage" class="dataset-error">{{ item.errorMessage }}</p>
              </li>
            </ul>
          </section>
        </aside>

        <section class="workspace">
          <p v-if="detailLoading" class="panel state-line" role="status">正在加载数据集详情…</p>
          <section v-else-if="selected && detailError" class="panel state-line error" role="alert">
            {{ detailError }}
            <button type="button" class="inline-action" @click="retryDetail">重试</button>
          </section>
          <template v-else-if="selected">
            <section class="panel dataset-panel">
              <div class="panel-head">
                <h2>{{ selected.title }}</h2>
                <span class="badge" :class="selected.status">{{ statusLabel(selected.status) }}</span>
              </div>
              <dl class="meta-grid">
                <div><dt>样本行数</dt><dd>{{ selected.rowCount ?? '—' }}</dd></div>
                <div><dt>变量数</dt><dd>{{ selected.columnCount ?? '—' }}</dd></div>
                <div><dt>上传时间</dt><dd>{{ formatDate(selected.createdAt) || '—' }}</dd></div>
                <div class="wide"><dt>文件指纹</dt><dd class="mono">{{ selected.sha256 || '—' }}</dd></div>
              </dl>
              <p v-if="selected.errorMessage" class="dataset-error">画像失败原因：{{ selected.errorMessage }}</p>
              <div class="dataset-actions detail-actions">
                <a class="ghost-link" :href="downloadUrl(selected)">下载原文件</a>
                <button v-if="selected.status === 'failed'" type="button" class="ghost" :disabled="retryingId === selected.id" @click="retryProfile(selected)">
                  {{ retryingId === selected.id ? '重试中…' : '重试画像' }}
                </button>
                <button type="button" class="danger" :disabled="deletingId === selected.id" @click="removeSelected">
                  {{ deletingId === selected.id ? '删除中…' : '删除数据集' }}
                </button>
              </div>

              <h3 class="subtitle">变量画像</h3>
              <p v-if="!selectedVariables.length" class="muted">暂无变量信息。画像完成后会自动展示变量类型、角色与取值分布。</p>
              <div v-else class="table-wrap">
                <table class="data-table variables-table">
                  <thead>
                    <tr><th>变量</th><th>类型</th><th>角色</th><th>有效样本</th><th>缺失率</th><th>取值</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="variable in selectedVariables" :key="variable.name">
                      <td>{{ variable.label || variable.name }}</td>
                      <td>{{ variable.type_label || variable.type || '—' }}</td>
                      <td>{{ variable.role_label || variable.role || '—' }}</td>
                      <td>{{ variable.n_valid ?? '—' }}</td>
                      <td>{{ variableMissing(variable) }}</td>
                      <td class="levels">{{ variableLevels(variable) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <form class="run-form" @submit.prevent="runAnalysis">
                <h3 class="subtitle">运行分析</h3>
                <p v-if="selected.status !== 'ready'" class="muted">数据画像完成（{{ statusLabel(selected.status) }}）后才能运行分析。可先重试画像。</p>
                <label>研究目的<textarea v-model="goal" rows="3" maxlength="1000" placeholder="例如：比较不同性别的满意度差异，并判断是否显著。" /></label>
                <div class="run-options">
                  <label class="inline-field">显著性水平 α
                    <select v-model.number="alpha">
                      <option :value="0.01">0.01</option>
                      <option :value="0.05">0.05</option>
                      <option :value="0.1">0.10</option>
                    </select>
                  </label>
                  <label class="check"><input v-model="includeInterpretation" type="checkbox" /> 生成 AI 解读</label>
                  <span class="muted">方法模式：自动推荐</span>
                </div>
                <div class="form-actions">
                  <button class="primary" type="submit" :disabled="!canRun">{{ running ? '分析运行中…' : '运行分析' }}</button>
                  <span class="muted">{{ goal.trim() ? '将自动选择统计方法并生成结果表格。' : '请先填写研究目的。' }}</span>
                </div>
              </form>
            </section>

            <section class="panel run-history-panel">
              <div class="panel-head">
                <h2>运行历史</h2>
                <span>{{ runHistoryLoading ? '加载中…' : runHistoryTotal + ' 次' }}</span>
              </div>
              <p v-if="runHistoryError" class="inline-error" role="alert">
                {{ runHistoryError }}
                <button type="button" class="inline-action" @click="reloadRunHistory">重试</button>
              </p>
              <p v-else-if="runHistoryLoading" class="state-line" role="status">正在加载运行历史…</p>
              <p v-else-if="!runHistory.length" class="empty">还没有分析记录。填写研究目的并运行分析后，结果会保存在这里，随时可以回看。</p>
              <ul v-else class="run-history-list">
                <li v-for="item in runHistory" :key="item.id" class="run-history-item" :class="{ selected: viewedRunId === item.id }">
                  <button type="button" class="run-history-main" :disabled="openingRunId === item.id" @click="openRunHistory(item)">
                    <span class="run-history-time">{{ formatDate(item.createdAt) || '—' }}</span>
                    <span class="badge run-status" :class="item.status">{{ runStatusLabel(item.status) }}</span>
                    <span class="run-history-duration">{{ openingRunId === item.id ? '载入中…' : runDurationLabel(item) }}</span>
                  </button>
                  <p v-if="item.status === 'failed' && (item.errorMessage || item.errorCode)" class="run-history-error">
                    失败原因：{{ item.errorMessage || item.errorCode }}
                  </p>
                </li>
              </ul>
            </section>

            <section v-if="running" class="panel state-line" role="status">正在执行统计分析与 AI 解读，通常需要 10–60 秒…</section>
            <section v-else-if="runError" class="panel state-line error" role="alert">
              {{ runError }}
              <button type="button" class="inline-action" :disabled="!canRun" @click="runAnalysis">重试</button>
            </section>
            <section v-else-if="runView" class="panel result-panel">
              <div class="panel-head">
                <h2>分析结果</h2>
                <div class="result-actions">
                  <span v-if="runView.durationMs" class="muted">耗时 {{ formatDuration(runView.durationMs) }}</span>
                  <button v-if="runView.status !== 'failed'" class="ghost export-report" type="button" :disabled="exporting" @click="exportReport">{{ exporting ? '生成中…' : '导出 Word 报告' }}</button>
                </div>
              </div>
              <p v-if="runView.status === 'failed'" class="state-line error" role="alert">
                运行失败：{{ runView.errorMessage || runView.errorCode || '未知原因' }}
              </p>
              <template v-else>
                <div v-if="resultSummary" class="summary-card">
                  <h3>{{ resultSummary.title || '分析摘要' }}</h3>
                  <p class="muted">共 {{ resultSummary.n_analyses ?? resultItems.length }} 个分析 · {{ resultSummary.n_tables ?? totalTables }} 张表</p>
                  <ul v-if="summaryFindings.length" class="findings">
                    <li v-for="(finding, index) in summaryFindings" :key="index">{{ finding }}</li>
                  </ul>
                </div>

                <dl v-if="resultDataset" class="meta-grid overview-grid">
                  <div><dt>样本行数</dt><dd>{{ resultDataset.n_rows ?? '—' }}</dd></div>
                  <div><dt>变量数</dt><dd>{{ resultDataset.n_columns ?? '—' }}</dd></div>
                  <div><dt title="按全部变量计算的完整案例数；各统计表使用各自可用样本">全变量完整样本</dt><dd>{{ resultDataset.n_complete_rows ?? '—' }}</dd></div>
                  <div><dt>缺失率</dt><dd>{{ percent(resultDataset.missing_rate) }}</dd></div>
                </dl>

                <p v-if="!resultItems.length" class="muted">结果文档中没有可展示的分析项。</p>
                <article v-for="(item, index) in resultItems" :key="index" class="result-item">
                  <h3 class="result-title">{{ item.method_label || item.title || '分析结果' }}</h3>
                  <p v-if="item.title && item.method_label && item.title !== item.method_label" class="result-subtitle">{{ item.title }}</p>
                  <div v-for="(table, tableIndex) in itemTables(item)" :key="tableIndex" class="table-block">
                    <p v-if="table.caption" class="table-caption">{{ table.caption }}</p>
                    <div class="table-wrap">
                      <table class="data-table result-table">
                        <thead><tr><th v-for="(column, columnIndex) in tableColumns(table)" :key="columnIndex">{{ column }}</th></tr></thead>
                        <tbody>
                          <tr v-for="(row, rowIndex) in tableRows(table)" :key="rowIndex">
                            <td v-for="(cell, cellIndex) in row" :key="cellIndex">{{ cell ?? '—' }}</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                    <p v-if="table.note" class="table-note">{{ table.note }}</p>
                  </div>
                  <p v-if="item.conclusion" class="result-conclusion">{{ item.conclusion }}</p>
                  <p v-if="item.assumption_note" class="result-assumption">前提检查：{{ item.assumption_note }}</p>
                  <ul v-if="itemWarnings(item).length" class="warnings">
                    <li v-for="(warning, warningIndex) in itemWarnings(item)" :key="warningIndex">{{ warning }}</li>
                  </ul>
                </article>

                <section class="interpretation">
                  <div class="interpretation-head">
                    <h3 class="subtitle">AI 解读</h3>
                    <small v-if="runView.modelName" class="muted">模型：{{ runView.modelName }}</small>
                  </div>
                  <div v-if="interpretationHtml" class="answer-body" v-html="interpretationHtml"></div>
                  <p v-else class="muted">AI 解读暂不可用，统计结果不受影响。</p>
                </section>
              </template>
            </section>
          </template>
          <p v-else class="panel state-line">从左侧选择一个数据集，查看变量画像并运行分析。</p>
        </section>
      </div>
    </main>
  </div>
</template>

<style scoped>
.analysis-shell{min-height:100vh;background:var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.analysis-page{max-width:1180px;margin:0 auto;padding:28px 24px 72px}
.head{margin-bottom:18px}
.kicker{font-size:10px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
.head h1{margin:8px 0 6px;font-size:clamp(22px,3vw,28px)}
.head p{margin:0;max-width:760px;color:var(--mh-muted,#85889b);font-size:13px;line-height:1.75}
.notice{margin:0 0 16px;padding:11px 13px;border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-muted,#85889b);font-size:13px}
.notice.ok{border-color:#d6ecd9;color:var(--mh-ok-fg,#2f7d4f)}
.notice.error{border-color:#f3d6da;color:var(--mh-error-fg,#b33c4a)}
.analysis-grid{display:grid;grid-template-columns:minmax(0,340px) minmax(0,1fr);gap:18px;align-items:start}
.side-column,.workspace{display:grid;gap:18px;min-width:0}
.panel{padding:20px 22px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px)}
.panel-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px;flex-wrap:wrap}
.panel-head h2{margin:0;font-size:var(--mh-text-xl,17px);word-break:break-word}
.panel-head span{font-size:12px;color:var(--mh-muted,#85889b)}
.upload-form{display:grid;gap:12px}
.upload-form label{display:grid;gap:6px;font-size:12px;color:var(--mh-ink-soft,#55566a)}
.upload-form input:not([type=file]){padding:9px 10px;border:1px solid #e4e4ed;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);font:inherit;font-size:13px;color:var(--mh-ink,#202238);min-width:0}
.dropzone{position:relative;display:flex;flex-direction:column;align-items:center;gap:4px;padding:18px 14px;border:1.5px dashed #d9d7ea;border-radius:var(--mh-radius-sm,10px);background:#fbfbff;text-align:center;cursor:pointer;transition:border-color var(--mh-motion-fast,180ms),background var(--mh-motion-fast,180ms)}
.dropzone:hover{border-color:var(--mh-accent,#6d64c8);background:var(--mh-accent-soft,#f8f7ff)}
.dropzone.dragging{border-color:var(--mh-accent,#6d64c8);background:var(--mh-accent-soft,#f1efff);box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 24%))}
.dropzone.filled{border-style:solid;border-color:#c9c2f2}
.file-input{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);border:0}
.dropzone-mark{font-size:10px;letter-spacing:.12em;color:var(--mh-accent-ink,#8178ca)}
.dropzone strong{font-size:13px;color:var(--mh-ink,#202238);word-break:break-all;max-width:100%}
.dropzone small{color:var(--mh-muted,#85889b);font-size:11px;line-height:1.5}
.form-actions{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
.primary{display:inline-flex;align-items:center;justify-content:center;padding:9px 15px;border:0;border-radius:var(--mh-radius-xs,8px);background:var(--mh-accent,#6d64c8);color:#fff;font:inherit;font-size:13px;cursor:pointer}
.primary:hover:not(:disabled){background:var(--mh-accent-ink,#5e56bb)}
.primary:disabled{opacity:.55;cursor:default}
.ghost{padding:7px 12px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);font:inherit;font-size:12px;cursor:pointer}
.ghost:hover:not(:disabled){border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.ghost:disabled{opacity:.55;cursor:default}
.danger{padding:6px 11px;border:1px solid #efd9dc;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-error-fg,#b33c4a);font:inherit;font-size:12px;cursor:pointer}
.danger:hover:not(:disabled){background:var(--mh-error-bg,#fbeced)}
.danger:disabled{opacity:.55;cursor:default}
.muted{color:var(--mh-muted,#85889b);font-size:12px;line-height:1.6}
.empty{margin:0;padding:14px;border:1px dashed var(--mh-line,#e3e1ee);border-radius:var(--mh-radius-xs,8px);color:var(--mh-muted,#85889b);font-size:13px;line-height:1.7}
.state-line{margin:0;color:var(--mh-muted,#85889b);font-size:13px;line-height:1.7}
.state-line.error{color:var(--mh-error-fg,#b33c4a);border-color:#f3d6da}
.inline-error{display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin:0;color:var(--mh-error-fg,#b33c4a);font-size:13px}
.inline-action{border:0;background:transparent;color:var(--mh-accent,#6d64c8);font:inherit;font-size:13px;cursor:pointer;padding:0}
.dataset-list{list-style:none;margin:0;padding:0}
.dataset-item{padding:12px 0;border-top:1px solid #f1f0f7}
.dataset-item:first-child{border-top:0;padding-top:0}
.dataset-item:last-child{padding-bottom:0}
.dataset-item.selected .dataset-main{background:var(--mh-accent-soft,#f1efff);border-color:#e5e2fa}
.dataset-row{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
.dataset-main{display:flex;flex-direction:column;align-items:flex-start;gap:5px;min-width:0;padding:8px 10px;border:1px solid transparent;border-radius:var(--mh-radius-xs,8px);background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer}
.dataset-main:hover{background:var(--mh-fog,#f4f6fb)}
.dataset-title{font-size:13px;font-weight:600;color:var(--mh-ink,#202238);word-break:break-word}
.dataset-main small{color:var(--mh-muted,#9a9aac);font-size:11px;line-height:1.5}
.dataset-actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px;flex-shrink:0;padding-top:5px}
.dataset-actions a{color:var(--mh-accent,#6d64c8);font-size:12px;text-decoration:none;white-space:nowrap}
.dataset-actions a:hover{text-decoration:underline}
.dataset-actions button{padding:5px 9px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);font:inherit;font-size:11px;cursor:pointer;white-space:nowrap}
.dataset-actions button:hover:not(:disabled){border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.dataset-actions button:disabled{opacity:.55;cursor:default}
.dataset-actions .retry-profile{border-color:var(--mh-accent,#6d64c8);background:var(--mh-accent,#6d64c8);color:#fff}
.dataset-actions .retry-profile:hover:not(:disabled){background:var(--mh-accent-ink,#5e56bb);color:#fff}
.dataset-actions .danger{border-color:#efd9dc;color:var(--mh-error-fg,#b33c4a);background:transparent}
.dataset-actions .danger:hover:not(:disabled){background:var(--mh-error-bg,#fbeced);border-color:#efd9dc;color:var(--mh-error-fg,#b33c4a)}
.badge{display:inline-flex;align-items:center;padding:2px 8px;border-radius:var(--mh-radius-pill,999px);background:#f1f0f6;color:#68687c;font-size:11px;white-space:nowrap}
.badge.ready{background:var(--mh-ok-bg,#e8f6ec);color:var(--mh-ok-fg,#2f7d4f)}
.badge.failed{background:var(--mh-error-bg,#fbeced);color:var(--mh-error-fg,#b33c4a)}
.badge.probing{background:var(--mh-warn-bg,#fdf3e3);color:var(--mh-warn-fg,#a8722a)}
.dataset-error{margin:8px 0 0;padding:8px 10px;border:1px solid #f3d6da;border-radius:var(--mh-radius-xs,8px);background:var(--mh-error-bg,#fbeced);color:var(--mh-error-fg,#b33c4a);font-size:12px;line-height:1.6;word-break:break-word}
.meta-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px 18px;margin:0 0 14px;padding:12px 14px;background:var(--mh-fog,#f8f9fc);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-sm,10px)}
.meta-grid dt{font-size:11px;color:var(--mh-muted,#85889b)}
.meta-grid dd{margin:3px 0 0;font-size:13px;color:var(--mh-ink,#202238);word-break:break-word}
.meta-grid .wide{grid-column:1 / -1}
.mono{font-family:"JetBrains Mono",Consolas,monospace;font-size:11px;color:var(--mh-ink-soft,#55566a)}
.detail-actions{margin-bottom:18px}
.detail-actions .ghost-link{padding:7px 12px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);color:var(--mh-accent,#6d64c8);text-decoration:none;font-size:12px;background:var(--mh-surface,#fff)}
.detail-actions .ghost-link:hover{background:var(--mh-accent-soft,#f1efff)}
.subtitle{margin:0 0 10px;font-size:14px;color:var(--mh-ink,#202238)}
.table-wrap{max-width:100%;overflow:auto;margin-bottom:6px}
.data-table{width:100%;border-collapse:collapse;font-size:12px}
.data-table thead th{padding:8px 10px;border-top:1.5px solid var(--mh-ink,#202238);border-bottom:1px solid var(--mh-ink,#202238);color:var(--mh-ink,#202238);font-weight:600;text-align:left;white-space:nowrap}
.data-table tbody td{padding:7px 10px;color:#3b3b53;line-height:1.5;vertical-align:top}
.data-table tbody tr:last-child td{border-bottom:1.5px solid var(--mh-ink,#202238)}
.data-table .levels{color:var(--mh-muted,#78839e);max-width:220px}
.run-form{display:grid;gap:12px;margin-top:20px;padding-top:18px;border-top:1px solid var(--mh-line,#ececf3)}
.run-form label{display:grid;gap:6px;font-size:12px;color:var(--mh-ink-soft,#55566a)}
.run-form textarea{padding:10px;border:1px solid #e4e4ed;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);font:inherit;font-size:13px;color:var(--mh-ink,#202238);resize:vertical;outline:0;min-height:76px}
.run-form textarea:focus{border-color:var(--mh-accent,#6d64c8);box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 24%))}
.run-form textarea:disabled{opacity:.6}
.run-options{display:flex;align-items:center;flex-wrap:wrap;gap:16px}
.inline-field{display:flex!important;align-items:center;gap:8px;font-size:12px}
.inline-field select{padding:7px 9px;border:1px solid #e4e4ed;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);font:inherit;font-size:12px;color:var(--mh-ink,#202238)}
.check{display:flex!important;align-items:center;gap:7px;font-size:12px;color:var(--mh-ink-soft,#55566a);cursor:pointer}
.check input{width:15px;height:15px;accent-color:var(--mh-accent,#6d64c8)}
.result-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.export-report{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent-ink,#5e56bb)}
.run-history-list{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.run-history-item{padding:10px 12px;border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-sm,10px);background:var(--mh-surface,#fff)}
.run-history-item.selected{border-color:#c9c2f2;background:var(--mh-accent-soft,#f8f7ff)}
.run-history-main{display:flex;align-items:center;flex-wrap:wrap;gap:10px;width:100%;padding:0;border:0;background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer}
.run-history-main:disabled{opacity:.6;cursor:default}
.run-history-time{font-size:12px;color:var(--mh-ink-soft,#55566a);min-width:104px}
.run-history-duration{margin-left:auto;font-size:12px;color:var(--mh-muted,#85889b)}
.run-history-error{margin:6px 0 0;font-size:12px;line-height:1.6;color:var(--mh-error-fg,#b33c4a);word-break:break-word}
.badge.running{background:var(--mh-warn-bg,#fdf3e3);color:var(--mh-warn-fg,#a8722a)}
.badge.succeeded{background:var(--mh-ok-bg,#e8f6ec);color:var(--mh-ok-fg,#2f7d4f)}
.summary-card{margin-bottom:16px;padding:14px 16px;border:1px solid #e5e2fa;border-radius:var(--mh-radius-sm,10px);background:var(--mh-accent-soft,#f8f7ff)}
.summary-card h3{margin:0 0 4px;font-size:15px;color:var(--mh-ink,#202238)}
.summary-card .muted{margin:0}
.findings{margin:10px 0 0;padding-left:20px;color:var(--mh-ink-soft,#44516f);font-size:12px;line-height:1.8}
.overview-grid{margin-top:0}
.result-item{padding:18px 0;border-top:1px solid var(--mh-line,#ececf3)}
.result-item:first-of-type{border-top:0;padding-top:4px}
.result-title{margin:0;font-size:15px;color:var(--mh-ink,#202238)}
.result-subtitle{margin:4px 0 0;font-size:12px;color:var(--mh-muted,#85889b)}
.table-block{margin-top:14px}
.table-caption{margin:0 0 6px;text-align:center;font-size:12px;font-weight:600;color:var(--mh-ink,#202238)}
.table-note{margin:5px 0 0;font-size:11px;line-height:1.6;color:var(--mh-muted,#85889b)}
.result-conclusion{margin:12px 0 0;font-size:13px;line-height:1.8;color:var(--mh-ink-soft,#44516f)}
.result-assumption{margin:8px 0 0;font-size:12px;line-height:1.7;color:var(--mh-muted,#78839e)}
.warnings{margin:10px 0 0;padding:9px 12px 9px 28px;border-radius:var(--mh-radius-xs,8px);background:var(--mh-warn-bg,#fdf3e3);color:var(--mh-warn-fg,#a8722a);font-size:12px;line-height:1.7}
.interpretation{margin-top:20px;padding-top:18px;border-top:1px solid var(--mh-line,#ececf3)}
.interpretation-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap}
.answer-body{font-size:13px;line-height:1.85;color:var(--mh-ink,#202238);word-break:break-word}
.answer-body :deep(p){margin:0 0 10px}
.answer-body :deep(p:last-child){margin-bottom:0}
.answer-body :deep(strong){font-weight:600}
.answer-body :deep(ol),.answer-body :deep(ul){margin:0 0 10px 22px;padding:0}
.answer-body :deep(li){margin:4px 0}
.answer-body :deep(h1),.answer-body :deep(h2),.answer-body :deep(h3),.answer-body :deep(h4){margin:14px 0 8px;font-size:14px;font-weight:600}
.answer-body :deep(code){background:#f3f2f8;border-radius:4px;padding:1px 5px;font-size:12px}
.answer-body :deep(pre){background:#f7f8fc;border-radius:8px;padding:10px;overflow:auto}
.answer-body :deep(pre code){background:transparent;padding:0}
.answer-body :deep(a){color:var(--mh-accent-ink,#5e56bb);text-decoration:underline}
.answer-body :deep(.katex-display){overflow-x:auto;overflow-y:hidden;padding:6px 0;margin:8px 0}
.answer-body :deep(.math-fallback){font-family:ui-monospace,monospace;font-size:12px;background:#f7f8fc;padding:1px 4px;border-radius:4px}
@media(max-width:980px){
  .analysis-grid{grid-template-columns:minmax(0,1fr)}
  .analysis-page{padding:22px 16px 56px}
}
@media(max-width:640px){
  .panel{padding:16px}
  .dataset-row{flex-direction:column;gap:4px}
  .dataset-actions{padding-top:0}
  .panel-head{align-items:flex-start}
}
</style>
