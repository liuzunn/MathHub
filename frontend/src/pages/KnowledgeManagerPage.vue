<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import type { Course, GraphData, GraphNode, ResourceItem } from '../components/knowledge/graph'
import { fetchAllPages } from '../api/pagination'
import type { PageEnvelope } from '../composables/usePagination'
import {
  fetchJson,
  mutate,
  NODE_TYPE_LABELS,
  NODE_TYPES,
  nodeTypeLabel,
  RELATION_TYPE_LABELS,
  RELATION_TYPES,
  relationTypeLabel,
  responseMessage,
  statusLabel,
} from '../components/knowledge/graph'

type Tone = 'success' | 'error'

const courses = ref<Course[]>([])
const courseId = ref('')
const graph = ref<GraphData | null>(null)
const resources = ref<ResourceItem[]>([])
const loading = ref(true)
const error = ref('')
const busy = ref(false)
const notice = ref('')
const noticeTone = ref<Tone>('success')

const nodeForm = reactive({ nodeType: 'concept', name: '', description: '' })
const edgeForm = reactive({ sourceNodeId: '', targetNodeId: '', relationType: 'prerequisite' })
const linkForm = reactive({ nodeId: '', resourceId: '' })
const editForm = reactive({ id: null as number | null, name: '', description: '', status: 'published' })

const nodes = computed(() => graph.value?.nodes ?? [])
const edges = computed(() => graph.value?.edges ?? [])
const editing = computed(() => editForm.id !== null)
const linkNode = computed(() => nodes.value.find((node) => String(node.id) === linkForm.nodeId) ?? null)

function nodeName(id: number): string {
  return nodes.value.find((node) => node.id === id)?.name ?? '#' + id
}

function setNotice(message: string, tone: Tone) {
  notice.value = message
  noticeTone.value = tone
}

async function bootstrap() {
  loading.value = true
  error.value = ''
  try {
    courses.value = await fetchAllPages((page, size) => fetchJson<PageEnvelope<Course>>(`/courses?page=${page}&size=${size}`))
    if (courses.value.length) courseId.value = String(courses.value[0].id)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '课程列表加载失败。'
  } finally {
    loading.value = false
  }
}

async function loadGraph() {
  if (!courseId.value) {
    graph.value = null
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    graph.value = await fetchJson<GraphData>('/graph?courseId=' + encodeURIComponent(courseId.value))
    syncSelections()
  } catch (cause) {
    graph.value = null
    error.value = cause instanceof Error ? cause.message : '知识图谱加载失败。'
  } finally {
    loading.value = false
  }
}

async function loadResources() {
  if (!courseId.value) {
    resources.value = []
    return
  }
  try {
    resources.value = await fetchAllPages((page, size) => fetchJson<PageEnvelope<ResourceItem>>(
      `/courses/${encodeURIComponent(courseId.value)}/resources?page=${page}&size=${size}`,
    ))
    syncSelections()
  } catch {
    resources.value = []
  }
}

function syncSelections() {
  const nodeIds = new Set(nodes.value.map((node) => String(node.id)))
  if (!nodeIds.has(edgeForm.sourceNodeId)) edgeForm.sourceNodeId = ''
  if (!nodeIds.has(edgeForm.targetNodeId)) edgeForm.targetNodeId = ''
  if (!nodeIds.has(linkForm.nodeId)) linkForm.nodeId = ''
  const resourceIds = new Set(resources.value.map((resource) => String(resource.id)))
  if (!resourceIds.has(linkForm.resourceId)) {
    linkForm.resourceId = resources.value.length ? String(resources.value[0].id) : ''
  }
  if (editForm.id !== null && !nodeIds.has(String(editForm.id))) cancelEdit()
}

function resetForms() {
  edgeForm.sourceNodeId = ''
  edgeForm.targetNodeId = ''
  linkForm.nodeId = ''
  linkForm.resourceId = ''
  editForm.id = null
  notice.value = ''
}

watch(courseId, () => {
  resetForms()
  void loadGraph()
  void loadResources()
})

async function perform(
  method: 'POST' | 'PUT' | 'DELETE',
  path: string,
  body: unknown,
  successMessage: string,
  onSuccess?: () => void,
) {
  if (busy.value) return
  busy.value = true
  try {
    const response = await mutate(method, path, body)
    if (!response.ok) throw new Error(await responseMessage(response, '操作失败，请稍后重试。'))
    onSuccess?.()
    setNotice(successMessage, 'success')
    await loadGraph()
  } catch (cause) {
    setNotice(cause instanceof Error ? cause.message : '操作失败，请稍后重试。', 'error')
  } finally {
    busy.value = false
  }
}

async function createNode() {
  if (!courseId.value) {
    setNotice('请先选择课程。', 'error')
    return
  }
  if (!nodeForm.name.trim()) {
    setNotice('请填写节点名称。', 'error')
    return
  }
  const body = {
    nodeType: nodeForm.nodeType,
    name: nodeForm.name.trim(),
    description: nodeForm.description.trim(),
    courseId: Number(courseId.value),
  }
  await perform('POST', '/knowledge-nodes', body, '节点已创建。', () => {
    nodeForm.name = ''
    nodeForm.description = ''
  })
}

async function createEdge() {
  if (!edgeForm.sourceNodeId || !edgeForm.targetNodeId) {
    setNotice('请选择源节点和目标节点。', 'error')
    return
  }
  if (edgeForm.sourceNodeId === edgeForm.targetNodeId) {
    setNotice('源节点和目标节点不能相同。', 'error')
    return
  }
  const body = {
    sourceNodeId: Number(edgeForm.sourceNodeId),
    targetNodeId: Number(edgeForm.targetNodeId),
    relationType: edgeForm.relationType,
  }
  await perform('POST', '/knowledge-edges', body, '关系已创建。')
}

async function linkResource() {
  if (!linkForm.nodeId || !linkForm.resourceId) {
    setNotice('请选择节点和资源。', 'error')
    return
  }
  const body = { resourceId: Number(linkForm.resourceId) }
  await perform('POST', '/knowledge-nodes/' + linkForm.nodeId + '/resources', body, '资源已关联。')
}

async function unlinkResource(resourceId: number) {
  const target = linkNode.value
  if (!target) return
  await perform('DELETE', '/knowledge-nodes/' + target.id + '/resources/' + resourceId, undefined, '资源关联已解除。')
}

function startEdit(node: GraphNode) {
  editForm.id = node.id
  editForm.name = node.name
  editForm.description = node.description ?? ''
  editForm.status = node.status === 'published' ? 'published' : 'draft'
}

function cancelEdit() {
  editForm.id = null
  editForm.name = ''
  editForm.description = ''
  editForm.status = 'published'
}

async function saveEdit() {
  if (editForm.id === null) return
  if (!editForm.name.trim()) {
    setNotice('请填写节点名称。', 'error')
    return
  }
  const body = {
    name: editForm.name.trim(),
    description: editForm.description.trim(),
    status: editForm.status,
  }
  const id = editForm.id
  await perform('PUT', '/knowledge-nodes/' + id, body, '节点已更新。', () => {
    cancelEdit()
  })
}

async function removeNode(node: GraphNode) {
  if (!window.confirm('确定删除节点「' + node.name + '」？与它相连的关系和资源关联会一并清理。')) return
  await perform('DELETE', '/knowledge-nodes/' + node.id, undefined, '节点已删除。')
}

async function removeEdge(edge: { id: number; sourceNodeId: number; targetNodeId: number; relationType: string }) {
  const label = nodeName(edge.sourceNodeId) + ' —' + relationTypeLabel(edge.relationType) + '→ ' + nodeName(edge.targetNodeId)
  if (!window.confirm('确定删除关系「' + label + '」？')) return
  await perform('DELETE', '/knowledge-edges/' + edge.id, undefined, '关系已删除。')
}

onMounted(() => {
  void bootstrap()
})
</script>

<template>
  <main class="manager-page">
    <RouterLink class="back" to="/teacher">← 教师工作台</RouterLink>
    <header class="page-head">
      <span class="section-kicker">KNOWLEDGE ADMIN</span>
      <h1>知识管理</h1>
      <p class="sub">维护课程知识节点、节点之间的关系，以及节点关联的课程资源。所有改动保存后会重新拉取图谱数据。</p>
    </header>

    <div class="toolbar">
      <label class="field">课程
        <select v-model="courseId" :disabled="!courses.length || busy">
          <option v-for="course in courses" :key="course.id" :value="String(course.id)">{{ course.code }} · {{ course.title }}</option>
        </select>
      </label>
      <span v-if="graph" class="counts">节点 {{ nodes.length }} · 关系 {{ edges.length }} · 课程资源 {{ resources.length }}</span>
    </div>

    <p v-if="notice" class="notice" :class="noticeTone" role="status">{{ notice }}</p>
    <div v-if="error" class="notice error" role="alert"><span>{{ error }}</span><button class="retry" type="button" :disabled="busy" @click="loadGraph">重试</button></div>
    <p v-if="loading" class="loading" role="status">正在加载图谱数据…</p>

    <p v-if="!courses.length && !loading && !error" class="empty">暂无可管理课程，请先在课程资源管理页创建课程。</p>

    <template v-if="courses.length">
      <div class="grid">
        <section class="card">
          <h2>新建节点</h2>
          <form @submit.prevent="createNode">
            <label class="field">类型
              <select v-model="nodeForm.nodeType" :disabled="busy">
                <option v-for="type in NODE_TYPES" :key="type" :value="type">{{ NODE_TYPE_LABELS[type] }}</option>
              </select>
            </label>
            <label class="field">名称<input v-model="nodeForm.name" required maxlength="120" :disabled="busy" /></label>
            <label class="field">描述<textarea v-model="nodeForm.description" rows="3" maxlength="1000" :disabled="busy"></textarea></label>
            <button class="primary" type="submit" :disabled="busy || !courseId">创建节点</button>
          </form>
        </section>

        <section class="card">
          <h2>新建关系</h2>
          <form @submit.prevent="createEdge">
            <label class="field">源节点
              <select v-model="edgeForm.sourceNodeId" :disabled="busy || !nodes.length">
                <option value="" disabled>选择源节点</option>
                <option v-for="node in nodes" :key="node.id" :value="String(node.id)">{{ node.name }}</option>
              </select>
            </label>
            <label class="field">关系类型
              <select v-model="edgeForm.relationType" :disabled="busy">
                <option v-for="type in RELATION_TYPES" :key="type" :value="type">{{ RELATION_TYPE_LABELS[type] }}</option>
              </select>
            </label>
            <label class="field">目标节点
              <select v-model="edgeForm.targetNodeId" :disabled="busy || !nodes.length">
                <option value="" disabled>选择目标节点</option>
                <option v-for="node in nodes" :key="node.id" :value="String(node.id)">{{ node.name }}</option>
              </select>
            </label>
            <button class="primary" type="submit" :disabled="busy || nodes.length < 2">创建关系</button>
          </form>
          <p v-if="nodes.length < 2" class="hint">至少需要两个节点才能建立关系。</p>
        </section>

        <section class="card">
          <h2>节点关联资源</h2>
          <form @submit.prevent="linkResource">
            <label class="field">节点
              <select v-model="linkForm.nodeId" :disabled="busy || !nodes.length">
                <option value="" disabled>选择节点</option>
                <option v-for="node in nodes" :key="node.id" :value="String(node.id)">{{ node.name }}</option>
              </select>
            </label>
            <label class="field">资源
              <select v-model="linkForm.resourceId" :disabled="busy || !resources.length">
                <option value="" disabled>选择课程资源</option>
                <option v-for="resource in resources" :key="resource.id" :value="String(resource.id)">{{ resource.title }} · {{ statusLabel(resource.status) }}</option>
              </select>
            </label>
            <button class="primary" type="submit" :disabled="busy || !linkForm.nodeId || !linkForm.resourceId">关联资源</button>
          </form>
          <div v-if="linkNode" class="linked">
            <h3>已关联资源</h3>
            <ul v-if="linkNode.resources?.length">
              <li v-for="resource in linkNode.resources" :key="resource.id">
                <a :href="'/api/v1/resources/' + resource.id + '/download'" target="_blank" rel="noopener">{{ resource.title }}</a>
                <button class="link-button" type="button" :disabled="busy" @click="unlinkResource(resource.id)">解除</button>
              </li>
            </ul>
            <p v-else class="hint">该节点暂无关联资源。</p>
          </div>
          <p v-if="!resources.length" class="hint">当前课程还没有可关联的资源。</p>
        </section>
      </div>

      <section v-if="editing" class="card edit-card">
        <h2>编辑节点 #{{ editForm.id }}</h2>
        <form @submit.prevent="saveEdit">
          <label class="field">名称<input v-model="editForm.name" required maxlength="120" :disabled="busy" /></label>
          <label class="field">描述<textarea v-model="editForm.description" rows="3" maxlength="1000" :disabled="busy"></textarea></label>
          <label class="field">状态
            <select v-model="editForm.status" :disabled="busy">
              <option value="published">已发布</option>
              <option value="draft">草稿</option>
            </select>
          </label>
          <div class="actions">
            <button class="primary" type="submit" :disabled="busy">保存修改</button>
            <button class="ghost" type="button" :disabled="busy" @click="cancelEdit">取消</button>
          </div>
        </form>
      </section>

      <section class="card table-card">
        <h2>节点 <span>{{ nodes.length }}</span></h2>
        <table>
          <thead><tr><th>名称</th><th>类型</th><th>状态</th><th>资源</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="node in nodes" :key="node.id">
              <td>{{ node.name }}</td>
              <td>{{ nodeTypeLabel(node.nodeType) }}</td>
              <td>{{ statusLabel(node.status) }}</td>
              <td>{{ node.resources?.length ?? 0 }}</td>
              <td class="actions-cell">
                <button class="link-button" type="button" :disabled="busy" @click="startEdit(node)">编辑</button>
                <button class="link-button danger" type="button" :disabled="busy" @click="removeNode(node)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="!nodes.length" class="hint">当前课程还没有知识节点。</p>
      </section>

      <section class="card table-card">
        <h2>关系 <span>{{ edges.length }}</span></h2>
        <table>
          <thead><tr><th>源节点</th><th>关系</th><th>目标节点</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="edge in edges" :key="edge.id">
              <td>{{ nodeName(edge.sourceNodeId) }}</td>
              <td>{{ relationTypeLabel(edge.relationType) }}</td>
              <td>{{ nodeName(edge.targetNodeId) }}</td>
              <td class="actions-cell"><button class="link-button danger" type="button" :disabled="busy" @click="removeEdge(edge)">删除</button></td>
            </tr>
          </tbody>
        </table>
        <p v-if="!edges.length" class="hint">当前课程还没有知识关系。</p>
      </section>
    </template>
  </main>
</template>

<style scoped>
.manager-page{max-width:1240px;margin:0 auto;padding:34px clamp(18px,4vw,40px) 76px;color:var(--mh-ink)}
.back{display:inline-block;font-size:12px;font-weight:500;color:#536bb7;text-decoration:none}
.back:hover{color:#765bea}
.page-head{margin:22px 0 20px}
.page-head h1{margin:6px 0 8px;font-size:clamp(26px,3vw,34px);letter-spacing:-1px}
.sub{margin:0;color:var(--mh-muted);font-size:13px;line-height:1.7}
.toolbar{display:flex;align-items:flex-end;gap:16px;flex-wrap:wrap;padding:16px 18px;background:#fff;border:1px solid var(--mh-line);border-radius:14px;box-shadow:var(--mh-shadow-sm)}
.counts{color:var(--mh-muted);font-size:11px;padding-bottom:10px}
.field{display:grid;gap:6px;font-size:11px;color:var(--mh-muted)}
.field select,.field input,.field textarea{padding:9px 10px;border:1px solid #e3e7f0;border-radius:8px;background:#fff;color:var(--mh-ink);font:13px inherit;min-width:170px}
.field textarea{resize:vertical;min-height:72px}
.notice{margin:16px 0 0;padding:11px 14px;border-radius:9px;font-size:12px;border:1px solid transparent}
.notice.success{background:#eaf7ef;border-color:#cfeada;color:#2b7a52}
.notice.error{background:#fdecec;border-color:#f4d2d2;color:#b33c4a}
.notice.error{display:flex;align-items:center;justify-content:space-between;gap:12px}
.retry{border:1px solid #e6b8b8;background:#fff;color:#b33c4a;border-radius:7px;padding:5px 12px;font:11px inherit;cursor:pointer}
.loading{margin:16px 0 0;color:var(--mh-muted);font-size:12px}
.empty{margin:18px 0 0;padding:18px;border:1px dashed #e2e7f1;border-radius:9px;color:#8b96ad;font-size:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-top:18px}
.card{padding:18px 20px;background:#fff;border:1px solid var(--mh-line);border-radius:14px;box-shadow:var(--mh-shadow-sm)}
.card h2{margin:0 0 12px;font-size:14px;display:flex;align-items:center;gap:8px}
.card h2 span{font-size:10px;color:var(--mh-muted);font-weight:500;background:#f2f5fb;padding:2px 8px;border-radius:99px}
.card form{display:grid;gap:12px}
.card h3{margin:16px 0 8px;font-size:12px;color:#44516f}
.primary,.ghost{height:38px;padding:0 16px;border-radius:8px;border:1px solid transparent;font:12px inherit;cursor:pointer}
.primary{background:#5b66d6;color:#fff}
.primary:hover{background:#4b56c6}
.ghost{background:#fff;border-color:#dfe4f0;color:#55617d}
.primary:disabled,.ghost:disabled,.link-button:disabled{opacity:.55;cursor:not-allowed}
.hint{margin:10px 0 0;color:#8b96ad;font-size:11px;line-height:1.7}
.edit-card{margin-top:16px;max-width:460px}
.actions{display:flex;gap:10px}
.linked ul{margin:0;padding:0;list-style:none;display:grid;gap:8px}
.linked li{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;background:#f7f9fd;border:1px solid #eef1f7;border-radius:8px;font-size:11px}
.linked a{color:#405cc1;text-decoration:none;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.link-button{border:0;background:transparent;color:#536bb7;font:11px inherit;cursor:pointer;padding:3px 4px}
.link-button.danger{color:#b33c4a}
.link-button:hover{text-decoration:underline}
.table-card{margin-top:16px;overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:12px}
th{text-align:left;font-size:10px;letter-spacing:.4px;color:#8b96ad;font-weight:600;padding:8px;border-bottom:1px solid #eef1f7;white-space:nowrap}
td{text-align:left;padding:9px 8px;border-bottom:1px solid #f4f6fa;color:#44516f}
.actions-cell{display:flex;gap:6px;white-space:nowrap}
@media(max-width:640px){.field select,.field input,.field textarea{min-width:0;width:100%}}
@media(prefers-reduced-motion:reduce){.link-button{transition:none}}
</style>