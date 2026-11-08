<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import cytoscape from 'cytoscape'
import type { Core, StylesheetJson } from 'cytoscape'
import type { Course, GraphData } from '../components/knowledge/graph'
import { pageItems, pageQuery } from '../api/pagination'
import {
  fetchJson,
  NODE_TYPE_COLORS,
  NODE_TYPE_LABELS,
  NODE_TYPES,
  nodeTypeLabel,
  relationTypeLabel,
  statusLabel,
} from '../components/knowledge/graph'

type ViewMode = 'graph' | 'table'

type NodeShape = 'ellipse' | 'round-rectangle' | 'diamond' | 'hexagon' | 'rectangle' | 'tag'

const NODE_TYPE_SHAPES: Record<string, NodeShape> = {
  concept: 'ellipse',
  algorithm: 'round-rectangle',
  tool: 'diamond',
  competition: 'hexagon',
  course: 'rectangle',
  resource: 'tag',
}

const baseStyles: StylesheetJson = [
  {
    selector: 'node',
    style: {
      label: 'data(label)',
      'font-size': 11,
      'font-weight': 600,
      color: '#ffffff',
      'text-valign': 'center',
      'text-halign': 'center',
      'text-wrap': 'wrap',
      'text-max-width': '88px',
      width: 52,
      height: 52,
      'border-width': 2,
      'border-color': '#ffffff',
      'background-color': '#4976ef',
    },
  },
  {
    selector: 'node:selected',
    style: {
      'border-width': 4,
      'border-color': '#17213d',
    },
  },
  {
    selector: 'edge',
    style: {
      width: 1.4,
      'line-color': '#c8d0e2',
      'target-arrow-color': '#c8d0e2',
      'target-arrow-shape': 'triangle',
      'arrow-scale': 0.8,
      'curve-style': 'bezier',
      label: 'data(label)',
      'font-size': 9,
      color: '#6f7b96',
      'text-rotation': 'autorotate',
      'text-margin-y': -4,
      'text-background-color': '#ffffff',
      'text-background-opacity': 0.88,
      'text-background-padding': '2px',
    },
  },
  {
    selector: 'edge:selected',
    style: {
      width: 2.2,
      'line-color': '#7059e8',
      'target-arrow-color': '#7059e8',
    },
  },
]

const typeStyles: StylesheetJson = NODE_TYPES.map((type) => ({
  selector: 'node[type = "' + type + '"]',
  style: {
    shape: NODE_TYPE_SHAPES[type],
    'background-color': NODE_TYPE_COLORS[type],
  },
}))

const GRAPH_STYLE: StylesheetJson = [...baseStyles, ...typeStyles]

const courses = ref<Course[]>([])
const courseId = ref('')
const graph = ref<GraphData | null>(null)
const selectedNodeId = ref<number | null>(null)
const loading = ref(true)
const error = ref('')
const keywordInput = ref('')
const keyword = ref('')
const viewMode = ref<ViewMode>('graph')
const roles = ref<string[]>([])
const prefersReducedMotion = ref(false)
const canvasHost = ref<HTMLElement | null>(null)

let cy: Core | null = null
let motionQuery: MediaQueryList | undefined
let loadToken = 0

const canManage = computed(() => roles.value.includes('teacher') || roles.value.includes('admin'))
const selectedNode = computed(() => graph.value?.nodes.find((node) => node.id === selectedNodeId.value) ?? null)
const nodeRows = computed(() => graph.value?.nodes ?? [])
const edgeRows = computed(() =>
  (graph.value?.edges ?? []).map((edge) => ({
    id: edge.id,
    sourceName: nodeName(edge.sourceNodeId),
    targetName: nodeName(edge.targetNodeId),
    relation: relationTypeLabel(edge.relationType),
  })),
)
const hasGraph = computed(() => {
  const data = graph.value
  return Boolean(data && (data.nodes.length || data.edges.length))
})

function nodeName(id: number): string {
  return graph.value?.nodes.find((node) => node.id === id)?.name ?? '#' + id
}

function courseTitle(id: number | null): string {
  if (id === null) return '全局节点'
  return courses.value.find((course) => course.id === id)?.title ?? '课程 #' + id
}

function syncMotionPreference(event: MediaQueryListEvent) {
  prefersReducedMotion.value = event.matches
}

function handleResize() {
  cy?.resize()
}

function destroyGraph() {
  cy?.destroy()
  cy = null
}

function applySelection() {
  if (!cy) return
  cy.nodes().unselect()
  if (selectedNodeId.value === null) return
  const element = cy.getElementById(String(selectedNodeId.value))
  if (element.nonempty()) element.select()
}

function renderGraph() {
  destroyGraph()
  if (viewMode.value !== 'graph') return
  const host = canvasHost.value
  const data = graph.value
  if (!host || !data || data.nodes.length === 0) return
  cy = cytoscape({
    container: host,
    minZoom: 0.3,
    maxZoom: 2.4,
    boxSelectionEnabled: false,
    style: GRAPH_STYLE,
    elements: [
      ...data.nodes.map((node) => ({
        data: { id: String(node.id), label: node.name, type: node.nodeType, status: node.status },
      })),
      ...data.edges.map((edge) => ({
        data: {
          id: 'edge-' + edge.id,
          source: String(edge.sourceNodeId),
          target: String(edge.targetNodeId),
          label: relationTypeLabel(edge.relationType),
        },
      })),
    ],
    layout: {
      name: 'cose',
      animate: !prefersReducedMotion.value,
      animationDuration: 460,
      padding: 42,
      nodeRepulsion: 9000,
      idealEdgeLength: 110,
      fit: true,
    },
  })
  cy.on('tap', 'node', (event) => {
    const id = Number(event.target.id())
    if (Number.isFinite(id)) selectedNodeId.value = id
  })
  cy.on('tap', (event) => {
    if (event.target === cy) selectedNodeId.value = null
  })
  applySelection()
}

watch(selectedNodeId, applySelection)

watch(viewMode, async (mode) => {
  if (mode === 'table') {
    destroyGraph()
    return
  }
  await nextTick()
  renderGraph()
})

watch(courseId, () => {
  void loadGraph()
})

async function bootstrap() {
  loading.value = true
  error.value = ''
  try {
    const [list, me] = await Promise.all([
      fetchJson<Course[] | { items: Course[] }>('/courses?' + pageQuery(0, 100)).then(pageItems),
      fetchJson<{ roles?: string[] }>('/me').catch(() => ({ roles: [] as string[] })),
    ])
    courses.value = list
    roles.value = me.roles ?? []
    if (list.length) {
      courseId.value = String(list[0].id)
    } else {
      loading.value = false
    }
  } catch (cause) {
    loading.value = false
    error.value = cause instanceof Error ? cause.message : '课程列表加载失败。'
  }
}

async function loadGraph() {
  if (!courseId.value) {
    loading.value = false
    return
  }
  const token = ++loadToken
  loading.value = true
  error.value = ''
  selectedNodeId.value = null
  destroyGraph()
  const params = new URLSearchParams({ courseId: courseId.value })
  if (keyword.value) params.set('keyword', keyword.value)
  try {
    const data = await fetchJson<GraphData>('/graph?' + params.toString())
    if (token !== loadToken) return
    graph.value = data
  } catch (cause) {
    if (token !== loadToken) return
    graph.value = null
    error.value = cause instanceof Error ? cause.message : '知识图谱加载失败。'
  } finally {
    if (token === loadToken) loading.value = false
  }
  if (token !== loadToken) return
  await nextTick()
  renderGraph()
}

function retry() {
  if (!courses.value.length) {
    void bootstrap()
    return
  }
  void loadGraph()
}

function applyKeyword() {
  keyword.value = keywordInput.value.trim()
  void loadGraph()
}

function clearKeyword() {
  keywordInput.value = ''
  keyword.value = ''
  void loadGraph()
}

onMounted(() => {
  motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
  prefersReducedMotion.value = motionQuery.matches
  motionQuery.addEventListener('change', syncMotionPreference)
  window.addEventListener('resize', handleResize)
  void bootstrap()
})

onBeforeUnmount(() => {
  destroyGraph()
  motionQuery?.removeEventListener('change', syncMotionPreference)
  window.removeEventListener('resize', handleResize)
})
</script>

<template>
  <main class="graph-page">
    <RouterLink class="back" to="/">← 返回首页</RouterLink>
    <header class="page-head">
      <div class="title-row">
        <div>
          <span class="section-kicker">CONNECTED KNOWLEDGE</span>
          <h1>知识图谱</h1>
          <p class="sub">按课程浏览知识点、算法、工具与竞赛之间的关系；滚轮缩放、拖拽平移，点击节点查看详情。</p>
        </div>
        <div class="view-switch" role="group" aria-label="切换视图">
          <button type="button" :class="{ active: viewMode === 'graph' }" :aria-pressed="viewMode === 'graph'" @click="viewMode = 'graph'">图视图</button>
          <button type="button" :class="{ active: viewMode === 'table' }" :aria-pressed="viewMode === 'table'" @click="viewMode = 'table'">表格视图</button>
        </div>
      </div>
      <form class="toolbar" @submit.prevent="applyKeyword">
        <label class="field">课程
          <select v-model="courseId" :disabled="!courses.length">
            <option v-for="course in courses" :key="course.id" :value="String(course.id)">{{ course.code }} · {{ course.title }}</option>
          </select>
        </label>
        <label class="field keyword">关键词
          <input v-model="keywordInput" maxlength="120" placeholder="按节点名称筛选" />
        </label>
        <button class="primary" type="submit" :disabled="!courseId || loading">搜索</button>
        <button v-if="keyword" class="ghost" type="button" @click="clearKeyword">清除筛选</button>
        <div class="legend" aria-label="节点类型图例">
          <span v-for="type in NODE_TYPES" :key="type"><i :style="{ background: NODE_TYPE_COLORS[type] }"></i>{{ NODE_TYPE_LABELS[type] }}</span>
        </div>
      </form>
    </header>

    <div class="body">
      <section class="canvas-card" aria-label="知识图谱画布">
        <div v-if="loading" class="state" role="status">正在加载知识图谱…</div>
        <div v-else-if="error" class="state error" role="alert">
          <p>{{ error }}</p>
          <button class="primary" type="button" @click="retry">重试</button>
        </div>
        <div v-else-if="!courses.length" class="state">
          <p>暂无可访问课程，无法展示知识图谱。</p>
          <RouterLink to="/courses">前往课程目录</RouterLink>
        </div>
        <template v-else-if="hasGraph">
          <div ref="canvasHost" v-show="viewMode === 'graph'" class="canvas"></div>
          <div v-show="viewMode === 'table'" class="tables">
            <section>
              <h2>节点 <span>{{ nodeRows.length }}</span></h2>
              <table>
                <thead><tr><th>名称</th><th>类型</th><th>状态</th><th>课程</th><th>资源</th></tr></thead>
                <tbody>
                  <tr v-for="node in nodeRows" :key="node.id" :class="{ active: node.id === selectedNodeId }" @click="selectedNodeId = node.id">
                    <td>{{ node.name }}</td>
                    <td>{{ nodeTypeLabel(node.nodeType) }}</td>
                    <td>{{ statusLabel(node.status) }}</td>
                    <td>{{ courseTitle(node.courseId) }}</td>
                    <td>{{ node.resources?.length ?? 0 }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-if="!nodeRows.length" class="muted">没有节点。</p>
            </section>
            <section>
              <h2>关系 <span>{{ edgeRows.length }}</span></h2>
              <table>
                <thead><tr><th>源节点</th><th>关系</th><th>目标节点</th></tr></thead>
                <tbody>
                  <tr v-for="edge in edgeRows" :key="edge.id">
                    <td>{{ edge.sourceName }}</td>
                    <td>{{ edge.relation }}</td>
                    <td>{{ edge.targetName }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-if="!edgeRows.length" class="muted">没有关系。</p>
            </section>
          </div>
        </template>
        <div v-else class="state">
          <p>{{ keyword ? '没有匹配当前关键词的知识节点。' : '当前课程还没有知识节点。' }}</p>
          <RouterLink v-if="!keyword && canManage" to="/teacher/knowledge">前往知识管理创建节点 ↗</RouterLink>
        </div>
      </section>

      <aside class="detail" aria-label="节点详情">
        <template v-if="selectedNode">
          <div class="detail-head">
            <span class="badge" :style="{ background: NODE_TYPE_COLORS[selectedNode.nodeType] ?? '#4976ef' }">{{ nodeTypeLabel(selectedNode.nodeType) }}</span>
            <span class="status" :class="selectedNode.status">{{ statusLabel(selectedNode.status) }}</span>
          </div>
          <h2>{{ selectedNode.name }}</h2>
          <p class="desc">{{ selectedNode.description || '暂无描述。' }}</p>
          <dl class="meta">
            <div><dt>所属课程</dt><dd>{{ courseTitle(selectedNode.courseId) }}</dd></div>
            <div><dt>节点编号</dt><dd>#{{ selectedNode.id }}</dd></div>
          </dl>
          <section class="resources">
            <h3>关联资源</h3>
            <ul v-if="selectedNode.resources?.length">
              <li v-for="resource in selectedNode.resources" :key="resource.id">
                <a :href="'/api/v1/resources/' + resource.id + '/download'" target="_blank" rel="noopener">{{ resource.title }}</a>
                <small>{{ statusLabel(resource.status) }}</small>
              </li>
            </ul>
            <p v-else class="muted">暂无关联资源。</p>
          </section>
          <button class="ghost" type="button" @click="selectedNodeId = null">取消选中</button>
        </template>
        <div v-else class="detail-empty">
          <span class="glyph">⌁</span>
          <p>点击图中节点查看名称、类型、状态、描述与关联资源。</p>
        </div>
      </aside>
    </div>
  </main>
</template>

<style scoped>
.graph-page{max-width:1240px;margin:0 auto;padding:34px clamp(18px,4vw,40px) 76px;color:var(--mh-ink)}
.back{display:inline-block;font-size:12px;font-weight:500;color:#536bb7;text-decoration:none}
.back:hover{color:#765bea}
.page-head{margin:22px 0 18px}
.title-row{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;flex-wrap:wrap}
.title-row h1{margin:6px 0 8px;font-size:clamp(26px,3vw,34px);letter-spacing:-1px}
.sub{margin:0;color:var(--mh-muted);font-size:13px;line-height:1.7}
.view-switch{display:inline-flex;gap:2px;padding:3px;background:#eef1f8;border:1px solid var(--mh-line);border-radius:10px}
.view-switch button{border:0;background:transparent;color:#64708c;font:12px inherit;padding:8px 14px;border-radius:7px;cursor:pointer;transition:background var(--mh-motion-fast),color var(--mh-motion-fast)}
.view-switch button.active{background:#fff;color:#405cc1;box-shadow:0 2px 8px rgb(32 49 91 / 10%)}
.toolbar{display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap;margin-top:18px;padding:16px 18px;background:#fff;border:1px solid var(--mh-line);border-radius:14px;box-shadow:var(--mh-shadow-sm)}
.field{display:grid;gap:6px;font-size:11px;color:var(--mh-muted)}
.field select,.field input{height:38px;min-width:190px;padding:0 10px;border:1px solid #e3e7f0;border-radius:8px;background:#fff;color:var(--mh-ink);font:13px inherit}
.field.keyword input{min-width:200px}
.toolbar>button{height:38px;padding:0 16px;border:1px solid transparent;border-radius:8px;font:12px inherit;cursor:pointer}
.primary{background:#5b66d6;color:#fff}
.primary:hover{background:#4b56c6}
.primary:disabled{opacity:.55;cursor:not-allowed}
.ghost{background:#fff;border-color:#dfe4f0;color:#55617d}
.legend{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-left:auto;color:var(--mh-muted);font-size:10px}
.legend span{display:inline-flex;align-items:center;gap:5px}
.legend i{width:9px;height:9px;border-radius:3px;display:inline-block}
.body{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:16px;margin-top:16px;align-items:start}
.canvas-card{position:relative;min-height:520px;background:#fff;border:1px solid var(--mh-line);border-radius:16px;box-shadow:var(--mh-shadow-sm);overflow:hidden}
.canvas{width:100%;height:560px}
.state{display:grid;place-content:center;justify-items:center;gap:12px;min-height:420px;padding:36px;text-align:center;color:var(--mh-muted);font-size:13px;line-height:1.7}
.state p{margin:0}
.state.error p{color:#b33c4a}
.state a{color:#536bb7;font-size:12px;text-decoration:none}
.state .primary{height:34px;padding:0 16px;border-radius:8px;font:12px inherit;cursor:pointer}
.tables{max-height:560px;overflow:auto;padding:18px 20px 24px}
.tables section+section{margin-top:22px}
.tables h2{display:flex;align-items:center;gap:8px;margin:0 0 10px;font-size:13px}
.tables h2 span{font-size:10px;color:var(--mh-muted);font-weight:500;background:#f2f5fb;padding:2px 8px;border-radius:99px}
table{width:100%;border-collapse:collapse;font-size:12px}
th{text-align:left;font-size:10px;letter-spacing:.4px;color:#8b96ad;font-weight:600;padding:8px;border-bottom:1px solid #eef1f7;white-space:nowrap}
td{text-align:left;padding:9px 8px;border-bottom:1px solid #f4f6fa;color:#44516f}
tbody tr{cursor:pointer;transition:background var(--mh-motion-fast)}
tbody tr:hover{background:#f7f9ff}
tbody tr.active{background:#eef2ff;color:#3448a0}
.detail{background:#fff;border:1px solid var(--mh-line);border-radius:16px;padding:20px;box-shadow:var(--mh-shadow-sm);min-height:220px}
.detail-head{display:flex;align-items:center;justify-content:space-between;gap:10px}
.badge{padding:3px 10px;border-radius:99px;color:#fff;font-size:10px;font-weight:600}
.status{font-size:10px;padding:3px 8px;border-radius:99px;color:#8b96ad;background:#f2f5fb}
.status.published{color:#2b7a52;background:#e9f7ef}
.status.draft{color:#a76a22;background:#fdf3e5}
.detail h2{margin:14px 0 8px;font-size:18px;letter-spacing:-.3px}
.detail p{margin:0;color:#5b6780;font-size:12px;line-height:1.8}
.desc{white-space:pre-wrap}
.meta{display:grid;gap:8px;margin:16px 0 0;padding-top:14px;border-top:1px solid #f0f2f7;font-size:11px}
.meta div{display:flex;justify-content:space-between;gap:12px}
.meta dt{color:#8b96ad}
.meta dd{margin:0;color:#44516f;text-align:right}
.resources{margin-top:18px;padding-top:14px;border-top:1px solid #f0f2f7}
.resources h3{margin:0 0 10px;font-size:12px;color:#44516f}
.resources ul{margin:0;padding:0;list-style:none;display:grid;gap:8px}
.resources li{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;background:#f7f9fd;border:1px solid #eef1f7;border-radius:8px;font-size:11px}
.resources a{color:#405cc1;text-decoration:none;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.resources a:hover{text-decoration:underline}
.resources small{color:#8b96ad;font-size:10px;white-space:nowrap}
.muted{color:#8b96ad;font-size:11px}
.detail>button.ghost{margin-top:16px;height:34px;padding:0 14px;border:1px solid #dfe4f0;background:#fff;border-radius:8px;color:#55617d;font:12px inherit;cursor:pointer}
.detail-empty{display:grid;place-items:center;gap:10px;min-height:180px;text-align:center;color:#8b96ad;font-size:12px;line-height:1.8}
.detail-empty .glyph{font-size:30px;color:#b9c2d6}
@media(max-width:960px){.body{grid-template-columns:1fr}.canvas{height:440px}.canvas-card{min-height:400px}.tables{max-height:none}.legend{margin-left:0;width:100%}}
@media(prefers-reduced-motion:reduce){.view-switch button,tbody tr{transition:none}}
</style>