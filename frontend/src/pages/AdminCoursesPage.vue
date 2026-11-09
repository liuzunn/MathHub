<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import PaginationBar from '../components/PaginationBar.vue'
import { usePagination, type PageEnvelope } from '../composables/usePagination'

type AdminCourse = {
  id: number
  code: string
  title: string
  ownerId: number
  ownerUsername: string
  ownerDisplayName: string
  status: string
  memberCount: number
  createdAt: string
}
type Member = { userId: number; username: string; displayName: string; memberRole: string }
type DirectoryUser = { id: number; username: string; displayName: string; roles: string[] }

const statusLabels: Record<string, string> = { published: '已发布', draft: '草稿', archived: '已归档' }
const memberRoleLabels: Record<string, string> = { student: '学生', teacher: '教师' }

const query = ref('')
const courseStatus = ref('')
let filterTimer: ReturnType<typeof setTimeout> | undefined

const notice = ref('')
const noticeTone = ref<'ok' | 'error'>('ok')

const {
  items: courses,
  total,
  page,
  size,
  loading,
  error,
  load,
  goTo,
  dispose,
} = usePagination<AdminCourse>(async ({ page: target, size: pageSize, signal }) => {
  const params = new URLSearchParams({ page: String(target), size: String(pageSize) })
  if (query.value.trim()) params.set('q', query.value.trim())
  if (courseStatus.value) params.set('status', courseStatus.value)
  const response = await fetch('/api/v1/admin/courses?' + params, { credentials: 'include', signal })
  if (response.status === 403) throw new Error('当前账号没有课程授权管理权限。')
  if (!response.ok) throw new Error('课程列表加载失败，请稍后重试。')
  return await response.json() as PageEnvelope<AdminCourse>
}, { size: 10 })

const selected = ref<AdminCourse | null>(null)
const members = ref<Member[]>([])
const membersLoading = ref(false)
const membersError = ref('')
const directory = ref<{ student: DirectoryUser[]; teacher: DirectoryUser[] }>({ student: [], teacher: [] })
const addForm = ref({ role: 'student', userId: '' })
const adding = ref(false)
const removingId = ref<number | null>(null)
const ownerCandidate = ref('')
const savingOwner = ref(false)

const candidates = computed(() => directory.value[addForm.value.role as 'student' | 'teacher'] ?? [])
const ownerCandidates = computed(() => directory.value.teacher)
const addable = computed(() => candidates.value.filter(
  (user) => !members.value.some((member) => member.userId === user.id),
))
const pageCount = computed(() => Math.max(1, Math.ceil(total.value / size.value)))

function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}

async function writeRequest(path: string, method: 'POST' | 'DELETE' | 'PATCH', body?: unknown) {
  await fetch('/api/v1/auth/csrf', { credentials: 'include' })
  const headers: Record<string, string> = { 'X-XSRF-TOKEN': csrfToken() }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  return fetch(path, {
    method,
    credentials: 'include',
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

async function readError(response: Response, fallback: string) {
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

async function loadDirectory() {
  try {
    const [students, teachers] = await Promise.all([
      fetch('/api/v1/users?role=student', { credentials: 'include' }),
      fetch('/api/v1/users?role=teacher', { credentials: 'include' }),
    ])
    if (students.ok) directory.value.student = await students.json() as DirectoryUser[]
    if (teachers.ok) directory.value.teacher = await teachers.json() as DirectoryUser[]
  } catch {
    directory.value = { student: [], teacher: [] }
  }
}

async function selectCourse(course: AdminCourse) {
  selected.value = course
  addForm.value = { role: 'student', userId: '' }
  ownerCandidate.value = ''
  await loadMembers()
}

async function loadMembers() {
  if (!selected.value) return
  membersLoading.value = true
  membersError.value = ''
  try {
    const response = await fetch('/api/v1/courses/' + selected.value.id + '/members', { credentials: 'include' })
    if (!response.ok) throw new Error('课程成员加载失败。')
    members.value = await response.json() as Member[]
  } catch (cause) {
    members.value = []
    membersError.value = cause instanceof Error ? cause.message : '课程成员加载失败。'
  } finally {
    membersLoading.value = false
  }
}

async function refreshCourseRow() {
  await load(page.value)
  if (!selected.value) return
  const refreshed = courses.value.find((course) => course.id === selected.value?.id)
  if (refreshed) selected.value = refreshed
}

async function addMember() {
  if (!selected.value || !addForm.value.userId) {
    notify('请选择要加入课程的用户。', 'error')
    return
  }
  adding.value = true
  try {
    const response = await writeRequest('/api/v1/courses/' + selected.value.id + '/members', 'POST', {
      userId: Number(addForm.value.userId),
      memberRole: addForm.value.role,
    })
    if (!response.ok) {
      notify(await readError(response, '添加成员失败。'), 'error')
      return
    }
    const member = await response.json() as Member
    notify(`已添加 ${member.displayName}（${memberRoleLabels[member.memberRole] ?? member.memberRole}）。`)
    addForm.value.userId = ''
    await Promise.all([loadMembers(), refreshCourseRow()])
  } catch {
    notify('网络异常，成员未能添加。', 'error')
  } finally {
    adding.value = false
  }
}

async function removeMember(member: Member) {
  if (!selected.value) return
  removingId.value = member.userId
  try {
    const response = await writeRequest(
      '/api/v1/courses/' + selected.value.id + '/members/' + member.userId, 'DELETE')
    if (!response.ok) {
      notify(await readError(response, '移除成员失败。'), 'error')
      return
    }
    notify(`已移除 ${member.displayName}。`)
    await Promise.all([loadMembers(), refreshCourseRow()])
  } catch {
    notify('网络异常，成员未能移除。', 'error')
  } finally {
    removingId.value = null
  }
}

async function changeOwner() {
  if (!selected.value || !ownerCandidate.value) {
    notify('请选择新的负责人。', 'error')
    return
  }
  savingOwner.value = true
  try {
    const response = await writeRequest(
      '/api/v1/admin/courses/' + selected.value.id + '/owner', 'PATCH',
      { userId: Number(ownerCandidate.value) })
    if (!response.ok) {
      notify(await readError(response, '变更负责人失败。'), 'error')
      return
    }
    selected.value = await response.json() as AdminCourse
    ownerCandidate.value = ''
    notify(`负责人已变更为 ${selected.value.ownerDisplayName}。`)
    await load(page.value)
  } catch {
    notify('网络异常，负责人未能变更。', 'error')
  } finally {
    savingOwner.value = false
  }
}

watch([query, courseStatus], () => {
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => {
    void load(0)
  }, 250)
})

onMounted(async () => {
  await Promise.all([load(0), loadDirectory()])
})

onBeforeUnmount(() => {
  clearTimeout(filterTimer)
  dispose()
})
</script>

<template>
  <div class="admin-courses-shell">
    <AppHeader />
    <main class="admin-courses">
      <nav class="crumbs" aria-label="面包屑">
        <RouterLink to="/admin">← 管理台</RouterLink>
      </nav>
      <span class="section-kicker">COURSE AUTHORIZATION</span>
      <h1>课程授权</h1>
      <p class="intro">集中查看全部课程、负责人与成员，处理成员增删和负责人交接。权限判定仍由后端执行，本页只做入口。</p>

      <p v-if="notice" class="notice" :class="noticeTone" role="status">{{ notice }}</p>

      <div class="layout">
        <section class="panel list-panel">
          <header class="panel-head">
            <div>
              <h2>课程列表</h2>
              <p>{{ loading ? '加载中…' : `共 ${total} 门，第 ${page + 1} / ${pageCount} 页` }}</p>
            </div>
          </header>

          <div class="filters">
            <input v-model="query" type="search" placeholder="搜索课程名称或编号" aria-label="搜索课程" />
            <select v-model="courseStatus" aria-label="按课程状态筛选">
              <option value="">全部状态</option>
              <option value="published">已发布</option>
              <option value="draft">草稿</option>
            </select>
          </div>

          <p v-if="error" class="hint error" role="alert">
            {{ error }}
            <button type="button" class="inline-action" @click="load(0)">重试</button>
          </p>
          <p v-else-if="!loading && !courses.length" class="hint">没有匹配当前筛选条件的课程。</p>

          <ul v-else class="course-list">
            <li v-for="course in courses" :key="course.id">
              <button
                type="button"
                class="course-row"
                :class="{ active: selected?.id === course.id }"
                @click="selectCourse(course)"
              >
                <span class="course-main">
                  <strong>{{ course.title }}</strong>
                  <small>{{ course.code }} · 负责人 {{ course.ownerDisplayName }}（@{{ course.ownerUsername }}）</small>
                </span>
                <span class="course-meta">
                  <span class="status-chip" :class="course.status">{{ statusLabels[course.status] ?? course.status }}</span>
                  <span class="member-count">{{ course.memberCount }} 名成员</span>
                </span>
              </button>
            </li>
          </ul>

          <PaginationBar
            v-if="!error && total > 0"
            :total="total"
            :page="page"
            :size="size"
            :disabled="loading"
            @change="(target: number) => goTo(target)"
          />
        </section>

        <section class="panel detail-panel">
          <p v-if="!selected" class="hint empty-hint">从左侧选择一门课程，查看并调整成员与负责人。</p>
          <template v-else>
            <header class="panel-head">
              <div>
                <h2>{{ selected.title }}</h2>
                <p>{{ selected.code }} · 负责人 {{ selected.ownerDisplayName }} · {{ selected.memberCount }} 名成员</p>
              </div>
              <RouterLink class="detail-link" :to="'/courses/' + selected.id">课程页 ↗</RouterLink>
            </header>

            <div class="owner-row">
              <label>
                <span>变更负责人</span>
                <select v-model="ownerCandidate" aria-label="选择新的课程负责人">
                  <option value="">选择教师</option>
                  <option v-for="teacher in ownerCandidates" :key="teacher.id" :value="String(teacher.id)">
                    {{ teacher.displayName }}（@{{ teacher.username }}）
                  </option>
                </select>
              </label>
              <button type="button" class="secondary" :disabled="savingOwner || !ownerCandidate" @click="changeOwner">
                {{ savingOwner ? '提交中…' : '变更负责人' }}
              </button>
            </div>

            <h3 class="section-title">成员</h3>
            <p v-if="membersLoading" class="hint" role="status">正在加载成员…</p>
            <p v-else-if="membersError" class="hint error" role="alert">{{ membersError }}</p>
            <p v-else-if="!members.length" class="hint">这门课程暂无学生或教师成员。</p>
            <ul v-else class="member-list">
              <li v-for="member in members" :key="member.userId">
                <span class="member-main">
                  <strong>{{ member.displayName }}</strong>
                  <small>@{{ member.username }}</small>
                </span>
                <span class="member-role">{{ memberRoleLabels[member.memberRole] ?? member.memberRole }}</span>
                <button
                  type="button"
                  class="remove"
                  :disabled="removingId === member.userId"
                  @click="removeMember(member)"
                >
                  {{ removingId === member.userId ? '移除中…' : '移除' }}
                </button>
              </li>
            </ul>

            <h3 class="section-title">添加成员</h3>
            <div class="add-form">
              <label>
                <span>成员角色</span>
                <select v-model="addForm.role" aria-label="选择成员角色">
                  <option value="student">学生</option>
                  <option value="teacher">教师</option>
                </select>
              </label>
              <label>
                <span>账号</span>
                <select v-model="addForm.userId" aria-label="选择要添加的账号">
                  <option value="">选择账号</option>
                  <option v-for="user in addable" :key="user.id" :value="String(user.id)">
                    {{ user.displayName }}（@{{ user.username }}）
                  </option>
                </select>
              </label>
              <button type="button" class="primary" :disabled="adding || !addForm.userId" @click="addMember">
                {{ adding ? '添加中…' : '加入课程' }}
              </button>
            </div>
            <p v-if="!addable.length" class="hint">该角色下没有可添加的账号（可能都已在课程中）。</p>
          </template>
        </section>
      </div>
    </main>
  </div>
</template>

<style scoped>
.admin-courses-shell{min-height:100vh;background:#f7f7fb;color:#202238}
.admin-courses{max-width:1180px;margin:0 auto;padding:34px 5% 72px}
.crumbs{font-size:12px;margin-bottom:16px}
.crumbs a{color:#6d64c8;text-decoration:none}
.section-kicker{display:inline-block;font-size:10px;letter-spacing:.18em;color:#8b8aa3}
h1{font-size:clamp(26px,3.4vw,32px);margin:8px 0 10px;letter-spacing:-.6px}
.intro{margin:0 0 20px;max-width:720px;color:#63647a;font-size:13px;line-height:1.75}
.notice{margin:0 0 16px;padding:10px 14px;border-radius:10px;font-size:12px}
.notice.ok{background:#eaf7f0;color:#1f7a52}
.notice.error{background:#fdeeee;color:#b93f3a}
.layout{display:grid;grid-template-columns:minmax(320px,1.15fr) minmax(320px,1fr);gap:18px;align-items:start}
.panel{background:#fff;border:1px solid #ececf3;border-radius:16px;padding:20px 20px 22px;box-shadow:0 10px 30px rgb(32 34 56 / 4%)}
.panel-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:14px}
.panel-head h2{margin:0 0 4px;font-size:16px}
.panel-head p{margin:0;font-size:12px;color:#7c7d92}
.filters{display:flex;gap:10px;margin-bottom:14px}
.filters input{flex:1;min-width:0;height:38px;border:1px solid #e4e2f0;border-radius:10px;padding:0 11px;font:inherit;font-size:12px}
.filters select{height:38px;border:1px solid #e4e2f0;border-radius:10px;padding:0 9px;font:inherit;font-size:12px;background:#fff}
.filters input:focus,.filters select:focus{outline:none;border-color:#6d64c8;box-shadow:0 0 0 3px rgb(109 100 200 / 16%)}
.course-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.course-row{display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%;text-align:left;padding:12px 14px;border:1px solid #ececf3;border-radius:12px;background:#fff;font:inherit;cursor:pointer;transition:border-color .18s ease,background .18s ease}
.course-row:hover{border-color:#c9c4ee;background:#fbfaff}
.course-row.active{border-color:#6d64c8;background:#f6f4ff;box-shadow:0 0 0 3px rgb(109 100 200 / 12%)}
.course-main{display:flex;flex-direction:column;gap:3px;min-width:0}
.course-main strong{font-size:13px;line-height:1.5}
.course-main small{font-size:11px;color:#85889b;line-height:1.5}
.course-meta{display:flex;flex-direction:column;align-items:flex-end;gap:4px;white-space:nowrap}
.status-chip{padding:2px 8px;border-radius:999px;background:#f1efff;color:#5e56bb;font-size:10px}
.status-chip.draft{background:#fff4e5;color:#a3620a}
.member-count{font-size:10px;color:#8b8aa3}
.detail-link{font-size:11px;color:#6d64c8;text-decoration:none;white-space:nowrap}
.owner-row{display:flex;align-items:flex-end;gap:10px;padding:12px 14px;border-radius:12px;background:#fafaff;margin-bottom:18px}
.owner-row label{display:flex;flex-direction:column;gap:5px;font-size:11px;color:#55566a;flex:1;min-width:0}
.owner-row select{height:36px;border:1px solid #e4e2f0;border-radius:9px;padding:0 9px;font:inherit;font-size:12px;background:#fff;min-width:0}
.section-title{font-size:13px;margin:18px 0 10px;color:#3b3b53}
.member-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.member-list li{display:flex;align-items:center;gap:10px;padding:9px 12px;border:1px solid #f0eff7;border-radius:10px}
.member-main{display:flex;flex-direction:column;gap:2px;min-width:0;flex:1}
.member-main strong{font-size:12px}
.member-main small{font-size:10px;color:#85889b}
.member-role{padding:2px 8px;border-radius:999px;background:#f1efff;color:#5e56bb;font-size:10px;white-space:nowrap}
.remove{border:1px solid #f0d8d7;background:#fff;color:#b93f3a;border-radius:8px;padding:4px 10px;font:inherit;font-size:11px;cursor:pointer}
.remove:disabled{opacity:.6;cursor:progress}
.add-form{display:grid;grid-template-columns:110px 1fr auto;gap:10px;align-items:end}
.add-form label{display:flex;flex-direction:column;gap:5px;font-size:11px;color:#55566a;min-width:0}
.add-form select{height:36px;border:1px solid #e4e2f0;border-radius:9px;padding:0 9px;font:inherit;font-size:12px;background:#fff;min-width:0}
.primary,.secondary{border:0;border-radius:10px;padding:9px 16px;font:inherit;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap}
.primary{background:#202238;color:#fff}
.primary:hover{background:#2c2e4a}
.secondary{background:#fff;border:1px solid #e4e2f0;color:#3b3b53}
.secondary:hover:not(:disabled){border-color:#6d64c8;color:#6d64c8}
.primary:disabled,.secondary:disabled{opacity:.55;cursor:not-allowed}
.hint{font-size:12px;color:#7c7d92;line-height:1.7}
.hint.error{color:#b93f3a}
.empty-hint{padding:28px 4px;color:#8b8aa3}
.inline-action{margin-left:6px;border:0;background:none;color:#6d64c8;font:inherit;font-size:12px;cursor:pointer;text-decoration:underline}
@media(max-width:900px){.layout{grid-template-columns:1fr}}
@media(max-width:560px){
  .admin-courses{padding:24px 16px 56px}
  .panel{padding:16px 14px 18px}
  .course-row{flex-wrap:wrap;align-items:flex-start}
  .course-meta{flex-direction:row;align-items:center;gap:8px}
  .add-form{grid-template-columns:1fr}
  .owner-row{flex-direction:column;align-items:stretch}
}
</style>
