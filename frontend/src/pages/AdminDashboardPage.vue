<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import { pageItems, pageQuery } from '../api/pagination'

type UserRow = { id: number; username: string; email: string | null; displayName: string; status: string; roles: string[]; createdAt: string }
type RoleOption = 'student' | 'teacher' | 'admin'
type AuditRow = {
  id: number
  actorId: number | null
  actorUsername: string | null
  actorDisplayName: string | null
  action: string
  targetType: string
  targetId: number | null
  traceId: string | null
  createdAt: string
}
type AuditPage = { items: AuditRow[]; total: number; page: number; size: number }

const me = ref<{ id: number; displayName: string } | null>(null)
const users = ref<UserRow[]>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeTone = ref<'ok' | 'error'>('ok')
const creating = ref(false)
const activeTab = ref<'users' | 'audit'>('users')
const userQuery = ref('')
const roleOptions: RoleOption[] = ['student', 'teacher', 'admin']
const roleLabels: Record<string, string> = { student: '学生', teacher: '教师', admin: '管理员' }
const form = ref({ username: '', displayName: '', email: '', password: '', roles: ['student'] as RoleOption[] })

const editingUser = ref<UserRow | null>(null)
const editRoles = ref<RoleOption[]>([])
const savingRoles = ref(false)
const passwordUser = ref<UserRow | null>(null)
const newPassword = ref('')
const savingPassword = ref(false)
const togglingId = ref<number | null>(null)

const audit = ref<AuditPage>({ items: [], total: 0, page: 0, size: 20 })
const auditLoading = ref(false)
const auditError = ref('')
const auditAction = ref('')
const auditTarget = ref('')

const counts = computed(() => {
  const result = { total: users.value.length, admin: 0, teacher: 0, student: 0, disabled: 0 }
  for (const user of users.value) {
    if (user.roles.includes('admin')) result.admin += 1
    else if (user.roles.includes('teacher')) result.teacher += 1
    else if (user.roles.includes('student')) result.student += 1
    if (user.status !== 'active') result.disabled += 1
  }
  return result
})
const filteredUsers = computed(() => {
  const keyword = userQuery.value.trim().toLowerCase()
  if (!keyword) return users.value
  return users.value.filter((user) =>
    user.username.toLowerCase().includes(keyword)
    || user.displayName.toLowerCase().includes(keyword)
    || (user.email ?? '').toLowerCase().includes(keyword))
})
const auditPages = computed(() => Math.max(1, Math.ceil(audit.value.total / audit.value.size)))

onMounted(load)

function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}
async function request(path: string, init: RequestInit = {}) {
  return fetch(path, { credentials: 'include', ...init })
}
async function writeRequest(path: string, method: 'POST' | 'PATCH' | 'PUT', body?: unknown) {
  await request('/api/v1/auth/csrf')
  const headers: Record<string, string> = { 'X-XSRF-TOKEN': csrfToken() }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  return request(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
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

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [meResponse, usersResponse] = await Promise.all([
      request('/api/v1/me'),
      request('/api/v1/admin/users?' + pageQuery(0, 100)),
    ])
    if (meResponse.ok) me.value = await meResponse.json() as { id: number; displayName: string }
    if (!usersResponse.ok) throw new Error('用户列表加载失败，请确认当前账号具备管理员权限。')
    users.value = pageItems(await usersResponse.json() as UserRow[] | { items: UserRow[] })
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '页面加载失败。'
  } finally {
    loading.value = false
  }
}

async function loadAudit(page = 0) {
  auditLoading.value = true
  auditError.value = ''
  try {
    const params = new URLSearchParams({ page: String(page), size: String(audit.value.size) })
    if (auditAction.value.trim()) params.set('action', auditAction.value.trim())
    if (auditTarget.value.trim()) params.set('targetType', auditTarget.value.trim())
    const response = await request('/api/v1/admin/audit?' + params.toString())
    if (!response.ok) throw new Error('审计日志加载失败。')
    audit.value = await response.json() as AuditPage
  } catch (cause) {
    audit.value = { items: [], total: 0, page: 0, size: audit.value.size }
    auditError.value = cause instanceof Error ? cause.message : '审计日志加载失败。'
  } finally {
    auditLoading.value = false
  }
}

function switchTab(tab: 'users' | 'audit') {
  activeTab.value = tab
  if (tab === 'audit' && !audit.value.items.length && !auditLoading.value) loadAudit(0)
}

function toggleRole(role: RoleOption) {
  const index = form.value.roles.indexOf(role)
  if (index >= 0) form.value.roles = form.value.roles.filter((item) => item !== role)
  else form.value.roles = [...form.value.roles, role]
}

async function createUser() {
  if (creating.value) return
  if (!form.value.username.trim() || !form.value.displayName.trim() || form.value.password.length < 12) {
    notify('用户名、显示名必填，密码至少 12 位。', 'error')
    return
  }
  if (form.value.roles.length === 0) {
    notify('至少选择一个角色。', 'error')
    return
  }
  creating.value = true
  notice.value = ''
  try {
    const response = await writeRequest('/api/v1/admin/users', 'POST', {
      username: form.value.username.trim(),
      displayName: form.value.displayName.trim(),
      email: form.value.email.trim() || null,
      password: form.value.password,
      roles: form.value.roles,
    })
    if (!response.ok) throw new Error(await responseMessage(response, '创建用户失败。'))
    notify('用户已创建。', 'ok')
    form.value = { username: '', displayName: '', email: '', password: '', roles: ['student'] }
    await load()
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '创建用户失败。', 'error')
  } finally {
    creating.value = false
  }
}

async function toggleStatus(user: UserRow) {
  if (togglingId.value !== null) return
  const next = user.status === 'active' ? 'disabled' : 'active'
  if (next === 'disabled' && !window.confirm(`确定停用账号「${user.displayName}（@${user.username}）」吗？该账号的现有会话会在下一次请求时失效。`)) return
  togglingId.value = user.id
  notice.value = ''
  try {
    const response = await writeRequest(`/api/v1/admin/users/${user.id}/status`, 'PATCH', { status: next })
    if (!response.ok) throw new Error(await responseMessage(response, '状态更新失败。'))
    notify(next === 'disabled' ? '账号已停用。' : '账号已启用。', 'ok')
    await load()
    if (activeTab.value === 'audit') await loadAudit(audit.value.page)
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '状态更新失败。', 'error')
  } finally {
    togglingId.value = null
  }
}

function openRoleEditor(user: UserRow) {
  editingUser.value = user
  editRoles.value = user.roles.filter((role): role is RoleOption => roleOptions.includes(role as RoleOption))
}

async function saveRoles() {
  if (!editingUser.value || savingRoles.value) return
  if (!editRoles.value.length) {
    notify('至少保留一个角色。', 'error')
    return
  }
  savingRoles.value = true
  try {
    const response = await writeRequest(`/api/v1/admin/users/${editingUser.value.id}/roles`, 'PUT', { roles: editRoles.value })
    if (!response.ok) throw new Error(await responseMessage(response, '角色更新失败。'))
    notify('角色已更新。', 'ok')
    editingUser.value = null
    await load()
    if (activeTab.value === 'audit') await loadAudit(audit.value.page)
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '角色更新失败。', 'error')
  } finally {
    savingRoles.value = false
  }
}

function openPasswordEditor(user: UserRow) {
  passwordUser.value = user
  newPassword.value = ''
}

async function savePassword() {
  if (!passwordUser.value || savingPassword.value) return
  if (newPassword.value.length < 12) {
    notify('新密码至少 12 位。', 'error')
    return
  }
  savingPassword.value = true
  try {
    const response = await writeRequest(`/api/v1/admin/users/${passwordUser.value.id}/password`, 'POST', { password: newPassword.value })
    if (!response.ok) throw new Error(await responseMessage(response, '密码重置失败。'))
    notify(`已重置「${passwordUser.value.username}」的密码，请通过安全渠道告知本人。`, 'ok')
    passwordUser.value = null
    newPassword.value = ''
    if (activeTab.value === 'audit') await loadAudit(audit.value.page)
  } catch (cause) {
    notify(cause instanceof Error ? cause.message : '密码重置失败。', 'error')
  } finally {
    savingPassword.value = false
  }
}

function formatDate(value: string, withTime = false) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return withTime
    ? date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
    : date.toLocaleDateString('zh-CN')
}
function actionLabel(action: string) {
  const labels: Record<string, string> = {
    'user.created': '创建账号',
    'user.status.active': '启用账号',
    'user.status.disabled': '停用账号',
    'user.roles.updated': '调整角色',
    'user.password.reset': '重置密码',
    'user.profile.updated': '更新个人资料',
    'user.password.changed': '自助修改密码',
    'resource.uploaded': '上传资源',
    'resource.published': '发布资源',
    'resource.withdrawn': '撤回资源',
    'resource.retry': '重试解析',
    'analysis.dataset.uploaded': '上传数据集',
    'analysis.dataset.deleted': '删除数据集',
    'analysis.run.created': '运行分析',
    'course.member.added': '添加课程成员',
    'course.member.removed': '移除课程成员',
    'course.owner.changed': '变更课程负责人',
    'graph.node.created': '新建知识节点',
    'graph.node.updated': '更新知识节点',
    'graph.node.deleted': '删除知识节点',
    'graph.edge.created': '新建关系',
    'graph.edge.deleted': '删除关系',
  }
  return labels[action] || action
}
function targetLabel(type: string) {
  const labels: Record<string, string> = { user: '账号', resource: '资源', course: '课程', knowledge_node: '知识节点', knowledge_edge: '知识关系', analysis_dataset: '分析数据集', analysis_run: '分析运行' }
  return labels[type] || type
}
</script>

<template>
  <div class="dash-shell">
    <AppHeader />
    <main class="dash-page">
      <section class="dash-hero">
        <div>
          <span class="dash-kicker">ADMIN WORKSPACE</span>
          <h1>平台管理</h1>
          <p>管理账号状态与角色，按操作者和对象检索审计日志。所有危险操作都会记录操作者与追踪号。</p>
        </div>
        <div class="dash-hero-actions">
          <RouterLink class="dash-ghost" to="/admin/courses">课程授权</RouterLink>
          <RouterLink class="dash-ghost" to="/courses">课程目录</RouterLink>
          <RouterLink class="dash-ghost" to="/graph">知识图谱</RouterLink>
        </div>
      </section>

      <nav class="tabs" aria-label="管理模块">
        <button type="button" class="tab" :class="{ active: activeTab === 'users' }" :aria-current="activeTab === 'users' ? 'page' : undefined" @click="switchTab('users')">
          账号与角色 <span>{{ users.length }}</span>
        </button>
        <button type="button" class="tab" :class="{ active: activeTab === 'audit' }" :aria-current="activeTab === 'audit' ? 'page' : undefined" @click="switchTab('audit')">
          审计日志 <span>{{ audit.total || '—' }}</span>
        </button>
      </nav>

      <p v-if="error" class="dash-notice error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
      <p v-if="notice" class="dash-notice" :class="noticeTone" role="status">{{ notice }}</p>

      <template v-if="activeTab === 'users'">
        <p v-if="loading" class="dash-notice" role="status">正在加载账号列表…</p>
        <template v-else>
          <section class="dash-kpis" aria-label="账号概览">
            <article><strong>{{ counts.total }}</strong><span>账号总数</span></article>
            <article><strong>{{ counts.admin }}</strong><span>管理员</span></article>
            <article><strong>{{ counts.teacher }}</strong><span>教师</span></article>
            <article><strong>{{ counts.student }}</strong><span>学生</span></article>
            <article><strong :class="{ warn: counts.disabled > 0 }">{{ counts.disabled }}</strong><span>已停用</span></article>
          </section>

          <section class="dash-block dash-two-col">
            <div>
              <div class="dash-block-head"><h2>创建账号</h2></div>
              <form class="dash-form" @submit.prevent="createUser">
                <label>用户名<input v-model="form.username" required maxlength="64" placeholder="例如 student01" /></label>
                <label>显示名<input v-model="form.displayName" required maxlength="120" placeholder="例如 张三" /></label>
                <label>邮箱（可选）<input v-model="form.email" type="email" maxlength="255" placeholder="例如 student01@example.com" /></label>
                <label>初始密码<input v-model="form.password" type="password" required minlength="12" maxlength="256" placeholder="至少 12 位" /></label>
                <div class="role-row">
                  <span>角色</span>
                  <button v-for="role in roleOptions" :key="role" type="button" class="role-chip" :class="{ active: form.roles.includes(role) }" @click="toggleRole(role)">{{ roleLabels[role] }}</button>
                </div>
                <button class="dash-primary" type="submit" :disabled="creating">{{ creating ? '创建中…' : '创建账号' }}</button>
              </form>
            </div>
            <div>
              <div class="dash-block-head">
                <h2>账号列表</h2>
                <input v-model="userQuery" class="search-input" type="search" placeholder="搜索用户名 / 姓名 / 邮箱" aria-label="搜索账号" />
              </div>
              <div class="user-table-wrap">
                <table class="user-table">
                  <thead><tr><th>账号</th><th>角色</th><th>状态</th><th>创建时间</th><th class="actions-col">操作</th></tr></thead>
                  <tbody>
                    <tr v-for="user in filteredUsers" :key="user.id" :class="{ disabled: user.status !== 'active' }">
                      <td data-label="账号">
                        <strong>{{ user.displayName }}</strong>
                        <small>@{{ user.username }}<template v-if="user.email"> · {{ user.email }}</template></small>
                      </td>
                      <td data-label="角色"><span v-for="role in user.roles" :key="role" class="role-badge" :class="role">{{ roleLabels[role] || role }}</span></td>
                      <td data-label="状态"><span class="status-pill" :class="user.status">{{ user.status === 'active' ? '正常' : '已停用' }}</span></td>
                      <td data-label="创建时间" class="muted">{{ formatDate(user.createdAt) }}</td>
                      <td data-label="操作" class="row-actions">
                        <button type="button" :disabled="togglingId === user.id || user.id === me?.id" :title="user.id === me?.id ? '不能停用当前登录账号' : ''" @click="toggleStatus(user)">
                          {{ togglingId === user.id ? '处理中…' : user.status === 'active' ? '停用' : '启用' }}
                        </button>
                        <button type="button" @click="openRoleEditor(user)">角色</button>
                        <button type="button" @click="openPasswordEditor(user)">重置密码</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p v-if="!users.length" class="dash-empty small">暂无账号。</p>
              <p v-else-if="!filteredUsers.length" class="dash-empty small">没有匹配「{{ userQuery }}」的账号。</p>
            </div>
          </section>
        </template>
      </template>

      <template v-else>
        <section class="dash-block audit-block">
          <div class="audit-filters">
            <label>操作类型<input v-model="auditAction" list="audit-actions" placeholder="例如 user.status.disabled" /></label>
            <datalist id="audit-actions">
              <option value="user.created" /><option value="user.status.disabled" /><option value="user.status.active" />
              <option value="user.roles.updated" /><option value="user.password.reset" /><option value="resource.published" />
              <option value="resource.withdrawn" /><option value="course.member.added" /><option value="course.owner.changed" />
              <option value="user.profile.updated" /><option value="user.password.changed" /><option value="graph.edge.created" />
              <option value="analysis.dataset.uploaded" /><option value="analysis.dataset.deleted" /><option value="analysis.run.created" />
            </datalist>
            <label>对象类型
              <select v-model="auditTarget">
                <option value="">全部</option>
                <option value="user">账号</option>
                <option value="resource">资源</option>
                <option value="course">课程</option>
                <option value="knowledge_node">知识节点</option>
                <option value="knowledge_edge">知识关系</option>
                <option value="analysis_dataset">分析数据集</option>
                <option value="analysis_run">分析运行</option>
              </select>
            </label>
            <button class="dash-primary" type="button" :disabled="auditLoading" @click="loadAudit(0)">{{ auditLoading ? '查询中…' : '查询' }}</button>
            <button class="dash-ghost" type="button" @click="auditAction = ''; auditTarget = ''; loadAudit(0)">重置</button>
          </div>

          <p v-if="auditError" class="dash-notice error" role="alert">{{ auditError }} <button type="button" @click="loadAudit(audit.page)">重试</button></p>
          <p v-else-if="auditLoading" class="dash-notice" role="status">正在查询审计日志…</p>
          <p v-else-if="!audit.items.length" class="dash-empty">当前条件下没有审计记录。上传、发布、撤回资源或调整账号后，这里会留下记录。</p>

          <div v-else class="audit-table-wrap">
            <table class="audit-table">
              <thead><tr><th>时间</th><th>操作者</th><th>操作</th><th>对象</th><th>追踪号</th></tr></thead>
              <tbody>
                <tr v-for="row in audit.items" :key="row.id">
                  <td class="muted">{{ formatDate(row.createdAt, true) }}</td>
                  <td>{{ row.actorDisplayName || row.actorUsername || '系统' }}</td>
                  <td><strong>{{ actionLabel(row.action) }}</strong><small>{{ row.action }}</small></td>
                  <td>{{ targetLabel(row.targetType) }}<template v-if="row.targetId"> #{{ row.targetId }}</template></td>
                  <td class="trace">{{ row.traceId ? row.traceId.slice(0, 8) : '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div v-if="!auditLoading" class="pager">
            <span>共 {{ audit.total }} 条 · 第 {{ audit.page + 1 }} / {{ auditPages }} 页</span>
            <div>
              <button type="button" :disabled="audit.page <= 0" @click="loadAudit(audit.page - 1)">上一页</button>
              <button type="button" :disabled="audit.page + 1 >= auditPages" @click="loadAudit(audit.page + 1)">下一页</button>
            </div>
          </div>
        </section>
      </template>
    </main>

    <div v-if="editingUser" class="modal-backdrop" @click.self="editingUser = null">
      <section class="modal" role="dialog" aria-modal="true" aria-label="调整角色">
        <h2>调整角色</h2>
        <p class="modal-sub">@{{ editingUser.username }} · {{ editingUser.displayName }}</p>
        <div class="role-row">
          <button v-for="role in roleOptions" :key="role" type="button" class="role-chip" :class="{ active: editRoles.includes(role) }" @click="editRoles = editRoles.includes(role) ? editRoles.filter((item) => item !== role) : [...editRoles, role]">{{ roleLabels[role] }}</button>
        </div>
        <p class="modal-hint">至少保留一个角色；管理员不能移除自己的管理员角色。</p>
        <div class="modal-actions">
          <button type="button" class="dash-ghost" @click="editingUser = null">取消</button>
          <button type="button" class="dash-primary" :disabled="savingRoles" @click="saveRoles">{{ savingRoles ? '保存中…' : '保存角色' }}</button>
        </div>
      </section>
    </div>

    <div v-if="passwordUser" class="modal-backdrop" @click.self="passwordUser = null">
      <section class="modal" role="dialog" aria-modal="true" aria-label="重置密码">
        <h2>重置密码</h2>
        <p class="modal-sub">@{{ passwordUser.username }} · {{ passwordUser.displayName }}</p>
        <label class="modal-field">新密码
          <input v-model="newPassword" type="password" minlength="12" maxlength="256" placeholder="至少 12 位，避免与其他平台相同" />
        </label>
        <p class="modal-hint">重置后请通过安全渠道告知本人；系统不会显示或记录明文密码。</p>
        <div class="modal-actions">
          <button type="button" class="dash-ghost" @click="passwordUser = null">取消</button>
          <button type="button" class="dash-primary" :disabled="savingPassword" @click="savePassword">{{ savingPassword ? '重置中…' : '确认重置' }}</button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.dash-shell{min-height:100vh;background:#f8f9fc;color:#202238}
.dash-page{max-width:1160px;margin:0 auto;padding:32px 24px 72px}
.dash-hero{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;padding:24px 26px;background:linear-gradient(135deg,#f3f1ff,#fdfdff 62%);border:1px solid #e9e7f2;border-radius:14px}
.dash-hero h1{margin:8px 0 6px;font-size:26px;color:#202238}
.dash-hero p{margin:0;color:#85889b;font-size:13px;line-height:1.7;max-width:640px}
.dash-kicker{font-size:10px;letter-spacing:.18em;color:#8f86e8}
.dash-hero-actions{display:flex;gap:10px;flex-shrink:0}
.dash-primary{background:#6d64c8;color:#fff;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px;border:0;cursor:pointer;font-family:inherit}
.dash-primary:disabled{opacity:.6;cursor:default}
.dash-ghost{border:1px solid #e4e2f0;background:#fff;color:#55566a;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px;cursor:pointer;font-family:inherit}
.dash-notice{margin:16px 0;padding:11px 13px;border:1px solid #ececf3;background:#fff;border-radius:9px;color:#85889b;font-size:13px}
.dash-notice.error{border-color:#f3d6da;color:#b33c4a}
.dash-notice.ok{border-color:#d6ecd9;color:#2f7d4f}
.dash-notice button{margin-left:8px;border:0;background:transparent;color:#6d64c8;cursor:pointer;font-family:inherit}
.tabs{display:flex;gap:6px;margin-top:18px;border-bottom:1px solid #e9e7f2}
.tab{padding:10px 14px;border:0;border-bottom:2px solid transparent;background:transparent;color:#85889b;font:inherit;font-size:13px;cursor:pointer}
.tab span{margin-left:6px;font-size:11px;color:#9a9aac}
.tab.active{border-bottom-color:#6d64c8;color:#4c44a8}
.dash-kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:18px 0}
.dash-kpis article{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:14px 16px}
.dash-kpis strong{display:block;font-size:23px;color:#4c44a8}
.dash-kpis strong.warn{color:#a8722a}
.dash-kpis span{font-size:12px;color:#85889b}
.dash-block{margin-top:20px}
.dash-block-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px}
.dash-block-head h2{font-size:17px;margin:0}
.dash-two-col{display:grid;grid-template-columns:340px minmax(0,1fr);gap:22px;align-items:start}
.dash-two-col > *{min-width:0}
.dash-form{display:grid;gap:10px;background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px}
.dash-form label{display:grid;gap:6px;font-size:12px;color:#55566a}
.dash-form input{padding:10px;border:1px solid #e4e4ed;border-radius:8px;font:inherit;font-size:13px;min-width:0}
.dash-form button{justify-self:start}
.role-row{display:flex;align-items:center;gap:8px;font-size:12px;color:#55566a;flex-wrap:wrap}
.role-chip{border:1px solid #e4e4ed;background:#fff;border-radius:999px;padding:5px 11px;font-size:12px;color:#55566a;cursor:pointer;font-family:inherit}
.role-chip.active{border-color:#c9c2f2;background:#f1efff;color:#5e56bb}
.search-input{width:220px;max-width:100%;padding:8px 10px;border:1px solid #e4e4ed;border-radius:8px;font:inherit;font-size:12px}
.user-table-wrap,.audit-table-wrap{background:#fff;border:1px solid #ececf3;border-radius:12px;overflow:auto;max-width:100%}
.user-table,.audit-table{width:100%;border-collapse:collapse;font-size:12px}
.user-table th,.audit-table th{text-align:left;padding:10px 12px;color:#85889b;font-weight:500;border-bottom:1px solid #ececf3;white-space:nowrap}
.user-table td,.audit-table td{padding:10px 12px;border-bottom:1px solid #f3f2f8;color:#3b3b53;vertical-align:top}
.user-table tr:last-child td,.audit-table tr:last-child td{border-bottom:0}
.user-table tr.disabled{background:#fbfbfd}
.user-table td strong{display:block;font-size:12px}
.user-table td small{display:block;margin-top:3px;color:#9a9aac;font-size:11px}
.muted{color:#9a9aac}
.status-pill{padding:3px 8px;border-radius:999px;background:#e8f6ec;color:#2f7d4f;font-size:11px;white-space:nowrap}
.status-pill.disabled{background:#f1f0f6;color:#85889b}
.role-badge{display:inline-block;margin:0 6px 3px 0;padding:3px 8px;border-radius:999px;background:#f1f0f6;color:#68687c;font-size:11px;white-space:nowrap}
.role-badge.admin{background:#efeaff;color:#5a49b8}
.role-badge.teacher{background:#e8f6ec;color:#2f7d4f}
.role-badge.student{background:#eef3ff;color:#3d5aa8}
.row-actions{white-space:nowrap}
.row-actions button{padding:4px 8px;margin-right:4px;border:1px solid #e4e2f0;border-radius:6px;background:#fff;color:#55566a;font:inherit;font-size:11px;cursor:pointer}
.row-actions button:hover:not(:disabled){border-color:#6d64c8;color:#6d64c8}
.row-actions button:disabled{opacity:.45;cursor:not-allowed}
.audit-filters{display:flex;align-items:flex-end;flex-wrap:wrap;gap:10px;padding:14px;background:#fff;border:1px solid #ececf3;border-radius:12px;margin-bottom:12px}
.audit-filters label{display:grid;gap:5px;font-size:11px;color:#55566a}
.audit-filters input,.audit-filters select{min-width:200px;padding:8px 10px;border:1px solid #e4e4ed;border-radius:8px;font:inherit;font-size:12px;background:#fff;color:#202238}
.audit-table td strong{display:block;font-size:12px}
.audit-table td small{display:block;margin-top:2px;color:#9a9aac;font-size:10px}
.audit-table .trace{font-family:"JetBrains Mono",Consolas,monospace;font-size:11px;color:#9a9aac}
.pager{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:12px;font-size:12px;color:#85889b}
.pager div{display:flex;gap:8px}
.pager button{padding:6px 11px;border:1px solid #e4e2f0;border-radius:7px;background:#fff;color:#55566a;font:inherit;font-size:12px;cursor:pointer}
.pager button:disabled{opacity:.45;cursor:default}
.dash-empty{color:#85889b;font-size:13px;background:#fff;border:1px dashed #e3e1ee;border-radius:12px;padding:16px}
.dash-empty.small{padding:13px}
.modal-backdrop{position:fixed;inset:0;z-index:110;display:flex;align-items:center;justify-content:center;padding:20px;background:rgb(9 15 35 / 55%)}
.modal{width:min(420px,100%);padding:22px;background:#fff;border-radius:14px;box-shadow:0 30px 80px rgb(5 12 35 / 30%)}
.modal h2{margin:0;font-size:18px}
.modal-sub{margin:6px 0 16px;color:#85889b;font-size:12px}
.modal-field{display:grid;gap:6px;font-size:12px;color:#55566a}
.modal-field input{padding:10px;border:1px solid #e4e4ed;border-radius:8px;font:inherit;font-size:13px}
.modal-hint{margin:12px 0 0;color:#9a9aac;font-size:11px;line-height:1.6}
.modal-actions{display:flex;justify-content:flex-end;gap:10px;margin-top:18px}
@media(max-width:980px){
  .dash-hero{flex-direction:column;align-items:flex-start}
  .dash-two-col{grid-template-columns:minmax(0,1fr)}
  .dash-kpis{grid-template-columns:1fr 1fr}
}
@media(max-width:640px){
  .dash-page{padding:22px 16px 56px}
  .search-input{width:100%}
  .dash-block-head{flex-wrap:wrap}
  .audit-filters{flex-direction:column;align-items:stretch}
  .audit-filters input,.audit-filters select{min-width:0;width:100%}
  .tabs{overflow-x:auto}
  .user-table thead{display:none}
  .user-table,.user-table tbody,.user-table tr,.user-table td{display:block;width:100%}
  .user-table tr{padding:12px 14px;border-bottom:1px solid #f1f0f7}
  .user-table tr:last-child{border-bottom:0}
  .user-table td{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:3px 0;border:0}
  .user-table td::before{content:attr(data-label);flex-shrink:0;color:#9a9aac;font-size:11px}
  .user-table td:first-child{display:block;margin-bottom:6px}
  .user-table td:first-child::before{display:none}
  .user-table td:first-child strong{font-size:13px}
  .row-actions{flex-wrap:wrap;justify-content:flex-start!important;margin-top:6px}
  .row-actions::before{display:none}
}
</style>
