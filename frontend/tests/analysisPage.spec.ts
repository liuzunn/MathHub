import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import AnalysisPage from '../src/pages/AnalysisPage.vue'

type DatasetVariable = {
  name: string
  label?: string
  type?: string
  type_label?: string
  role?: string
  role_label?: string
  n_valid?: number
  n_missing?: number
  missing_rate?: number
  unique?: number
  levels?: Array<{ value: string; count: number }>
  warnings?: string[]
}
type Dataset = {
  id: number
  title: string
  courseId: number | null
  rowCount: number | null
  columnCount: number | null
  sha256: string
  status: string
  errorCode: string | null
  errorMessage: string | null
  createdAt: string
  variables: DatasetVariable[]
}
type ResultTable = { caption?: string; columns: string[]; rows: string[][]; note?: string }
type ResultItem = {
  id: string
  method?: string
  method_label?: string
  title?: string
  tables?: ResultTable[]
  conclusion?: string
  assumption_note?: string
  warnings?: string[]
}
type RunView = {
  id: number
  datasetId: number
  mode?: string
  status: string
  result: unknown
  interpretation?: string | null
  modelName?: string | null
  warnings?: string[]
  durationMs?: number | null
  errorCode?: string | null
  errorMessage?: string | null
}

const readyDataset: Dataset = {
  id: 7,
  title: '问卷数据',
  courseId: null,
  rowCount: 120,
  columnCount: 8,
  sha256: 'a1b2c3d4e5f60718293a4b5c6d7e8f901234567890abcdef1234567890abcdef',
  status: 'ready',
  errorCode: null,
  errorMessage: null,
  createdAt: '2026-12-01T03:20:00Z',
  variables: [
    {
      name: '性别',
      label: '性别',
      type: 'nominal',
      type_label: '名义',
      role: 'group',
      role_label: '分组变量',
      n_valid: 120,
      n_missing: 0,
      missing_rate: 0,
      unique: 2,
      levels: [{ value: '男', count: 60 }, { value: '女', count: 60 }],
    },
    {
      name: '满意度',
      label: '满意度',
      type: 'continuous',
      type_label: '连续',
      role: 'dv',
      role_label: '因变量',
      n_valid: 118,
      n_missing: 2,
      missing_rate: 0.0167,
      unique: 42,
    },
  ],
}

const failedDataset: Dataset = {
  ...readyDataset,
  id: 8,
  title: '待修复数据',
  status: 'failed',
  rowCount: null,
  columnCount: null,
  errorCode: 'ANALYSIS_FILE_INVALID',
  errorMessage: 'CSV 文件编码无法解析',
  variables: [],
}

const recoveredDataset: Dataset = { ...readyDataset, id: 8, title: '待修复数据' }

const uploadedDataset: Dataset = { ...readyDataset, id: 11, title: '新问卷数据' }

const resultItems: ResultItem[] = [
  {
    id: 'A1',
    method: 'ttest.independent',
    method_label: '独立样本 t 检验',
    title: '不同性别的满意度差异',
    tables: [
      {
        caption: '表 1 不同性别的满意度描述统计',
        columns: ['组别', 'N', '均值', '标准差'],
        rows: [['男', '60', '3.850', '0.610'], ['女', '60', '3.520', '0.740']],
        note: '注：显著性水平 α=0.05。',
      },
    ],
    conclusion: '男性满意度均值高于女性，差异具有统计学意义。',
    assumption_note: '方差齐性 Levene 检验 p=0.42，满足方差齐性假设。',
    warnings: ['样本量偏小，解读需谨慎。'],
  },
  {
    id: 'A2',
    method: 'corr.pearson',
    method_label: '相关分析',
    title: '学习动机与成绩的关系',
    tables: [{ caption: '表 2 相关矩阵', columns: ['变量', 'r', 'p'], rows: [['学习动机', '0.412', '0.001***']], note: '' }],
    conclusion: '学习动机与成绩显著正相关。',
    assumption_note: '',
    warnings: [],
  },
]

const resultDocument = {
  schema_version: 'mathhub.analysis.result/1.0',
  summary: {
    title: '问卷数据分析摘要',
    n_analyses: 2,
    n_tables: 2,
    significant_findings: ['性别对满意度差异显著（p=0.007**）。'],
  },
  dataset: { n_rows: 120, n_columns: 8, n_complete_rows: 112, missing_rate: 0.0167 },
  results: resultItems,
}

const runView: RunView = {
  id: 21,
  datasetId: 7,
  mode: 'auto',
  status: 'succeeded',
  result: resultDocument,
  interpretation: '**结论**：男性满意度略高，统计结果不受影响时可以放心引用表格。',
  modelName: 'qwen2.5',
  warnings: [],
  durationMs: 1234,
  errorCode: null,
  errorMessage: null,
}

const historicalRun: RunView = {
  id: 19,
  datasetId: 7,
  mode: 'auto',
  status: 'succeeded',
  result: {
    schema_version: 'mathhub.analysis.result/1.0',
    summary: {
      title: '历史问卷分析摘要',
      n_analyses: 1,
      n_tables: 1,
      significant_findings: ['历史发现：性别差异显著。'],
    },
    dataset: { n_rows: 120, n_columns: 8, n_complete_rows: 112, missing_rate: 0.0167 },
    results: [
      {
        id: 'H1',
        method: 'ttest.independent',
        method_label: '独立样本 t 检验',
        title: '历史分析项',
        tables: [{ caption: '历史表 1', columns: ['组别', 'N'], rows: [['男', '60'], ['女', '60']], note: '' }],
        conclusion: '历史结论文本。',
        assumption_note: '',
        warnings: [],
      },
    ],
  },
  interpretation: '历史解读：男性满意度略高。',
  modelName: 'qwen2.5',
  warnings: [],
  durationMs: 2400,
  createdAt: '2026-11-30T02:00:00Z',
  errorCode: null,
  errorMessage: null,
}

const failedRun: RunView = {
  id: 18,
  datasetId: 7,
  mode: 'auto',
  status: 'failed',
  result: null,
  interpretation: null,
  modelName: null,
  warnings: [],
  durationMs: 800,
  createdAt: '2026-11-29T02:00:00Z',
  errorCode: 'AI_ANALYSIS_UNAVAILABLE',
  errorMessage: '分析服务暂不可用，请稍后重试',
}

const otherDataset: Dataset = { ...readyDataset, id: 9, title: '第二份问卷' }
const otherDatasetRun: RunView = { ...historicalRun, id: 30, datasetId: 9, durationMs: 900 }

type StubState = {
  datasets: Dataset[]
  listAsArray: boolean
  uploadResult: Dataset | null
  uploadError: { status: number; message: string } | null
  profileResult: Dataset | null
  runResult: RunView | null
  runFailure: string | null
  reportOk: boolean
  runHistory: RunView[]
  historyAsArray: boolean
  historyFailure: string | null
}
let state: StubState
let fetchMock: ReturnType<typeof vi.fn>

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}
function noContent() {
  return new Response(null, { status: 204 })
}

function installFetch() {
  fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method || 'GET').toUpperCase()

    if (url === '/api/v1/auth/csrf') return noContent()

    if (url.startsWith('/api/v1/analysis/datasets?') && method === 'GET') {
      return json(state.listAsArray ? state.datasets : { items: state.datasets, total: state.datasets.length, page: 0, size: 50 })
    }
    if (url === '/api/v1/analysis/datasets' && method === 'POST') {
      if (state.uploadError) return json({ code: 'REQUEST_FAILED', message: state.uploadError.message }, state.uploadError.status)
      if (!state.uploadResult) return new Response(null, { status: 500 })
      state.datasets = [state.uploadResult, ...state.datasets]
      return json(state.uploadResult)
    }
    if (/^\/api\/v1\/analysis\/datasets\/\d+\/profile$/.test(url) && method === 'POST') {
      if (!state.profileResult) return json({ message: '重新画像失败' }, 422)
      const recovered = state.profileResult
      state.datasets = state.datasets.map((dataset) => (dataset.id === recovered.id ? recovered : dataset))
      return json(recovered)
    }
    if (/^\/api\/v1\/analysis\/datasets\/\d+\/runs$/.test(url) && method === 'POST') {
      if (state.runFailure) return json({ code: 'REQUEST_FAILED', message: state.runFailure }, 502)
      if (!state.runResult) return new Response(null, { status: 500 })
      state.runHistory = [state.runResult, ...state.runHistory]
      return json(state.runResult)
    }
    if (/^\/api\/v1\/analysis\/datasets\/\d+\/runs\?page=0&size=20$/.test(url) && method === 'GET') {
      if (state.historyFailure) return json({ code: 'REQUEST_FAILED', message: state.historyFailure }, 502)
      const datasetId = Number(url.split('/')[5])
      const items = state.runHistory.filter((run) => run.datasetId === datasetId)
      return json(state.historyAsArray ? items : { items, total: items.length, page: 0, size: 20 })
    }
    if (/^\/api\/v1\/analysis\/runs\/\d+$/.test(url) && method === 'GET') {
      const id = Number(url.split('/').pop())
      const run = state.runHistory.find((row) => row.id === id)
      return run ? json(run) : new Response(null, { status: 404 })
    }
    if (/^\/api\/v1\/analysis\/datasets\/\d+$/.test(url) && method === 'GET') {
      const id = Number(url.split('/').pop())
      const dataset = state.datasets.find((row) => row.id === id)
      return dataset ? json(dataset) : new Response(null, { status: 404 })
    }
    if (/^\/api\/v1\/analysis\/datasets\/\d+$/.test(url) && method === 'DELETE') {
      const id = Number(url.split('/').pop())
      state.datasets = state.datasets.filter((dataset) => dataset.id !== id)
      return noContent()
    }
    if (/^\/api\/v1\/analysis\/runs\/\d+\/report\?format=docx$/.test(url)) {
      if (!state.reportOk) return json({ code: 'REQUEST_FAILED', message: '报告生成失败，请稍后重试。' }, 502)
      return new Response(new Uint8Array([80, 75, 3, 4]), {
        status: 200,
        headers: {
          'Content-Type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
          'Content-Disposition': "attachment; filename*=UTF-8''" + encodeURIComponent('分析报告-问卷数据-2026-12-01.docx'),
        },
      })
    }
    return new Response(null, { status: 404 })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function mountPage() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/analysis', component: AnalysisPage },
    ],
  })
  await router.push('/analysis')
  await router.isReady()
  const wrapper = mount(AnalysisPage, { global: { plugins: [router], stubs: { AppHeader: true } } })
  await flushPromises()
  return wrapper
}

async function openFirstDataset(wrapper: VueWrapper) {
  await wrapper.get('.dataset-main').trigger('click')
  await flushPromises()
}

async function attachFile(wrapper: VueWrapper, file: File) {
  const input = wrapper.get('input[type="file"]')
  Object.defineProperty(input.element, 'files', { configurable: true, value: [file] })
  await input.trigger('change')
}

async function runAnalysis(wrapper: VueWrapper, goal = '比较不同性别的满意度差异') {
  await wrapper.get('.run-form textarea').setValue(goal)
  await wrapper.get('.run-form').trigger('submit')
  await flushPromises()
}

beforeEach(() => {
  state = {
    datasets: [],
    listAsArray: false,
    uploadResult: null,
    uploadError: null,
    profileResult: null,
    runResult: null,
    runFailure: null,
    reportOk: true,
    runHistory: [],
    historyAsArray: false,
    historyFailure: null,
  }
  Object.defineProperty(URL, 'createObjectURL', { configurable: true, writable: true, value: vi.fn(() => 'blob:mathhub-report') })
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, writable: true, value: vi.fn() })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('AnalysisPage dataset management', () => {
  it('renders the dataset list from the envelope payload and loads variables on selection', async () => {
    state.datasets = [readyDataset]
    installFetch()
    const wrapper = await mountPage()

    expect(wrapper.findAll('.dataset-item')).toHaveLength(1)
    expect(wrapper.text()).toContain('问卷数据')
    expect(wrapper.text()).toContain('120 行')
    expect(wrapper.text()).toContain('1 个')
    expect(wrapper.get('.dataset-item .badge').text()).toBe('已就绪')

    await openFirstDataset(wrapper)

    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/v1/analysis/datasets/7')).toBe(true)
    expect(wrapper.find('.variables-table').exists()).toBe(true)
    expect(wrapper.get('.variables-table tbody').text()).toContain('分组变量')
    expect(wrapper.get('.variables-table tbody').text()).toContain('1.7%')
    expect(wrapper.get('.run-form .primary').attributes('disabled')).toBeDefined()
  })

  it('accepts the legacy array payload for the dataset list', async () => {
    state.datasets = [readyDataset]
    state.listAsArray = true
    installFetch()
    const wrapper = await mountPage()

    expect(wrapper.findAll('.dataset-item')).toHaveLength(1)
    expect(wrapper.text()).toContain('问卷数据')
  })

  it('uploads a CSV with a title and selects the created dataset', async () => {
    state.uploadResult = uploadedDataset
    installFetch()
    const wrapper = await mountPage()
    expect(wrapper.text()).toContain('还没有数据集')

    await attachFile(wrapper, new File(['性别,满意度\n男,4'], 'survey.csv', { type: 'text/csv' }))
    await wrapper.get('.title-input').setValue('新问卷数据')
    await wrapper.get('.upload-panel form').trigger('submit')
    await flushPromises()

    const uploadCall = fetchMock.mock.calls.find(([url, init]) => String(url) === '/api/v1/analysis/datasets' && init?.method === 'POST')
    expect(uploadCall).toBeTruthy()
    const body = uploadCall![1]!.body as FormData
    expect(body.get('title')).toBe('新问卷数据')
    expect((body.get('file') as File).name).toBe('survey.csv')
    expect(wrapper.text()).toContain('上传完成，数据画像已生成。')
    expect(wrapper.findAll('.dataset-item')).toHaveLength(1)
    expect(wrapper.get('.dataset-panel .panel-head').text()).toContain('新问卷数据')
    expect(wrapper.find('.variables-table').exists()).toBe(true)
  })

  it('reports an upload failure and retries profiling from the dataset row', async () => {
    state.datasets = [failedDataset]
    state.uploadError = { status: 422, message: 'CSV 文件编码无法解析' }
    state.profileResult = recoveredDataset
    installFetch()
    const wrapper = await mountPage()
    expect(wrapper.get('.dataset-item .badge').text()).toBe('画像失败')

    await attachFile(wrapper, new File(['bad'], 'broken.csv', { type: 'text/csv' }))
    await wrapper.get('.upload-panel form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('.notice.error').text()).toContain('CSV 文件编码无法解析')
    expect(wrapper.findAll('.dataset-item')).toHaveLength(1)

    await wrapper.get('.retry-profile').trigger('click')
    await flushPromises()

    const profileCall = fetchMock.mock.calls.find(([url, init]) => /\/api\/v1\/analysis\/datasets\/8\/profile$/.test(String(url)) && init?.method === 'POST')
    expect(profileCall).toBeTruthy()
    expect(wrapper.text()).toContain('数据画像已重新生成。')
    expect(wrapper.get('.dataset-item .badge').text()).toBe('已就绪')
  })
})

describe('AnalysisPage run form and result rendering', () => {
  it('posts goal and options, then renders summary, tables, conclusions and AI interpretation', async () => {
    state.datasets = [readyDataset]
    state.runResult = runView
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)

    const runForm = wrapper.get('.run-form')
    expect(runForm.get('.primary').attributes('disabled')).toBeDefined()
    await runForm.get('textarea').setValue('比较不同性别的满意度差异')
    expect(runForm.get('.primary').attributes('disabled')).toBeUndefined()
    await runForm.trigger('submit')
    await flushPromises()

    const runCall = fetchMock.mock.calls.find(([url, init]) => String(url) === '/api/v1/analysis/datasets/7/runs' && init?.method === 'POST')
    expect(runCall).toBeTruthy()
    expect(JSON.parse(runCall![1]!.body as string)).toEqual({
      mode: 'auto',
      goal: '比较不同性别的满意度差异',
      options: { alpha: 0.05, includeInterpretation: true },
    })

    const resultPanel = wrapper.get('.result-panel')
    expect(resultPanel.get('.summary-card').text()).toContain('问卷数据分析摘要')
    expect(resultPanel.get('.summary-card').text()).toContain('共 2 个分析 · 2 张表')
    expect(resultPanel.get('.summary-card').text()).toContain('性别对满意度差异显著')
    expect(resultPanel.get('.overview-grid').text()).toContain('完整样本')

    const firstTable = resultPanel.findAll('.result-table')[0]
    expect(firstTable.get('thead').text()).toContain('均值')
    expect(firstTable.get('tbody').text()).toContain('3.850')
    expect(firstTable.get('tbody').text()).toContain('3.520')
    expect(resultPanel.text()).toContain('表 1 不同性别的满意度描述统计')
    expect(resultPanel.text()).toContain('注：显著性水平 α=0.05。')
    expect(resultPanel.text()).toContain('男性满意度均值高于女性，差异具有统计学意义。')
    expect(resultPanel.text()).toContain('方差齐性 Levene 检验 p=0.42')
    expect(resultPanel.text()).toContain('样本量偏小，解读需谨慎。')
    expect(resultPanel.text()).toContain('相关分析')
    expect(resultPanel.get('.interpretation .answer-body').text()).toContain('男性满意度略高')
    expect(resultPanel.text()).toContain('耗时 1.2 秒')
  })

  it('shows the interpretation fallback when the run has no AI text', async () => {
    state.datasets = [readyDataset]
    state.runResult = { ...runView, interpretation: null }
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)
    await runAnalysis(wrapper)

    expect(wrapper.get('.interpretation').text()).toContain('AI 解读暂不可用')
  })

  it('surfaces a run failure without rendering a result document', async () => {
    state.datasets = [readyDataset]
    state.runFailure = '分析服务暂不可用，请稍后重试'
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)
    await runAnalysis(wrapper)

    expect(wrapper.text()).toContain('分析服务暂不可用，请稍后重试')
    expect(wrapper.find('.result-panel').exists()).toBe(false)
  })
})

describe('AnalysisPage Word report export', () => {
  it('downloads the report blob from the documented endpoint', async () => {
    state.datasets = [readyDataset]
    state.runResult = runView
    installFetch()
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)
    await runAnalysis(wrapper)

    await wrapper.get('.export-report').trigger('click')
    await flushPromises()

    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/v1/analysis/runs/21/report?format=docx')).toBe(true)
    expect(clickSpy).toHaveBeenCalled()
    expect(wrapper.get('.notice').text()).toContain('Word 报告已开始下载')
  })

  it('shows an error notice when report generation fails', async () => {
    state.datasets = [readyDataset]
    state.runResult = runView
    state.reportOk = false
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)
    await runAnalysis(wrapper)

    await wrapper.get('.export-report').trigger('click')
    await flushPromises()

    expect(wrapper.get('.notice.error').text()).toContain('报告生成失败')
  })
})

describe('AnalysisPage run history', () => {
  it('renders the run history envelope with time, status, duration and failure message', async () => {
    state.datasets = [readyDataset]
    state.runHistory = [historicalRun, failedRun]
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)

    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/v1/analysis/datasets/7/runs?page=0&size=20')).toBe(true)
    const items = wrapper.findAll('.run-history-item')
    expect(items).toHaveLength(2)
    expect(wrapper.get('.run-history-panel .panel-head').text()).toContain('2 次')
    expect(items[0].get('.run-history-time').text()).not.toBe('')
    expect(items[0].get('.run-history-time').text()).not.toBe('—')
    expect(items[0].get('.run-status').text()).toBe('成功')
    expect(items[0].get('.run-history-duration').text()).toBe('2.4 秒')
    expect(items[1].get('.run-status').text()).toBe('失败')
    expect(items[1].get('.run-history-duration').text()).toBe('800 毫秒')
    expect(items[1].get('.run-history-error').text()).toContain('分析服务暂不可用，请稍后重试')
  })

  it('accepts the legacy array payload for the run history', async () => {
    state.datasets = [readyDataset]
    state.runHistory = [historicalRun]
    state.historyAsArray = true
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)

    expect(wrapper.findAll('.run-history-item')).toHaveLength(1)
    expect(wrapper.get('.run-history-item').text()).toContain('成功')
  })

  it('loads a historical run and re-exports its report when a history entry is clicked', async () => {
    state.datasets = [readyDataset]
    state.runHistory = [historicalRun]
    installFetch()
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)

    await wrapper.get('.run-history-main').trigger('click')
    await flushPromises()

    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/v1/analysis/runs/19')).toBe(true)
    const resultPanel = wrapper.get('.result-panel')
    expect(resultPanel.get('.summary-card').text()).toContain('历史问卷分析摘要')
    expect(resultPanel.text()).toContain('历史结论文本。')
    expect(resultPanel.get('.interpretation .answer-body').text()).toContain('历史解读：男性满意度略高。')
    expect(wrapper.get('.run-history-item').classes()).toContain('selected')

    await wrapper.get('.export-report').trigger('click')
    await flushPromises()

    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/v1/analysis/runs/19/report?format=docx')).toBe(true)
    expect(clickSpy).toHaveBeenCalled()
    expect(wrapper.get('.notice').text()).toContain('Word 报告已开始下载')
  })

  it('refreshes the run history after a new run succeeds', async () => {
    state.datasets = [readyDataset]
    state.runResult = runView
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)
    expect(wrapper.findAll('.run-history-item')).toHaveLength(0)
    expect(wrapper.find('.run-history-panel .empty').exists()).toBe(true)

    await runAnalysis(wrapper)

    const historyCalls = fetchMock.mock.calls.filter(([url]) => String(url) === '/api/v1/analysis/datasets/7/runs?page=0&size=20')
    expect(historyCalls.length).toBeGreaterThanOrEqual(2)
    const items = wrapper.findAll('.run-history-item')
    expect(items).toHaveLength(1)
    expect(items[0].get('.run-status').text()).toBe('成功')
    expect(items[0].get('.run-history-duration').text()).toBe('1.2 秒')
    expect(wrapper.find('.run-history-item.selected').exists()).toBe(true)
  })

  it('surfaces a run history error and retries the load', async () => {
    state.datasets = [readyDataset]
    state.historyFailure = '运行历史加载失败，请稍后重试。'
    installFetch()
    const wrapper = await mountPage()
    await openFirstDataset(wrapper)

    expect(wrapper.get('.run-history-panel .inline-error').text()).toContain('运行历史加载失败')

    state.historyFailure = null
    state.runHistory = [historicalRun]
    await wrapper.get('.run-history-panel .inline-action').trigger('click')
    await flushPromises()

    expect(wrapper.find('.run-history-panel .inline-error').exists()).toBe(false)
    expect(wrapper.findAll('.run-history-item')).toHaveLength(1)
  })

  it('clears and reloads the run history when another dataset is selected', async () => {
    state.datasets = [readyDataset, otherDataset]
    state.runHistory = [historicalRun, otherDatasetRun]
    installFetch()
    const wrapper = await mountPage()

    await wrapper.findAll('.dataset-main')[0].trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.run-history-item')).toHaveLength(1)
    expect(wrapper.get('.run-history-item').text()).toContain('2.4 秒')

    await wrapper.findAll('.dataset-main')[1].trigger('click')
    await flushPromises()
    const items = wrapper.findAll('.run-history-item')
    expect(items).toHaveLength(1)
    expect(items[0].text()).toContain('900 毫秒')
    expect(wrapper.find('.result-panel').exists()).toBe(false)
  })
})
