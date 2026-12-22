<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import PaginationBar from '../components/PaginationBar.vue'
import ResourcePreviewDialog from '../components/ResourcePreviewDialog.vue'
import type { PreviewTarget } from '../components/resourcePreview'
import { usePagination, type PageEnvelope } from '../composables/usePagination'

type Me = { id: number; username: string; displayName: string; roles: string[] }
type Course = { id: number; code: string; title: string; description: string | null; ownerId: number; status: string }
type Resource = {
  id: number
  title: string
  status: string
  resourceType: string
  mimeType: string | null
  sizeBytes: number
  visibility: string
  createdAt: string
}
type Member = { userId: number; username: string; displayName: string; memberRole: string }
type Candidate = { id: number; username: string; displayName: string; roles: string[] }

const route = useRoute()
const me = ref<Me | null>(null)
const course = ref<Course | null>(null)
const members = ref<Member[]>([])
const candidates = ref<Candidate[]>([])
const loading = ref(true)
const membersLoading = ref(false)
const error = ref('')
const errorKind = ref<'forbidden' | 'notfound' | 'other'>('other')
const notice = ref('')
const noticeTone = ref<'ok' | 'error'>('ok')
const canManage = ref(false)
const selectedUserId = ref('')
const selectedRole = ref<'student' | 'teacher'>('student')
const adding = ref(false)
const removingId = ref<number | null>(null)
const previewTarget = ref<PreviewTarget | null>(null)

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
  const response = await fetch(
    `/api/v1/courses/${String(route.params.id)}/resources?page=${page}&size=${size}`,
    { credentials: 'include', signal },
  )
  if (!response.ok) throw new Error('课程资料暂时无法加载，请稍后重试。')
  return await response.json() as PageEnvelope<Resource>
}, { size: 10 })

const statusLabels: Record<string, string> = {
  published: '已发布',
  ready: '待发布',
  processing: '解析中',
  draft: '草稿',
  withdrawn: '已撤回',
  failed: '解析失败',
  archived: '已归档',
}

const isAdmin = computed(() => me.value?.roles.includes('admin') ?? false)
const isTeacher = computed(() => me.value?.roles.includes('teacher') ?? false)
const isStaff = computed(() => isAdmin.value || isTeacher.value)
const availableCandidates = computed(() =>
  candidates.value.filter((candidate) => !members.value.some((member) => member.userId === candidate.id)),
)
const selectedCandidate = computed(() =>
  candidates.value.find((candidate) => String(candidate.id) === selectedUserId.value) ?? null,
)
const roleOptions = computed<Array<'student' | 'teacher'>>(() => {
  const roles = selectedCandidate.value?.roles ?? []
  const options: Array<'student' | 'teacher'> = []
  if (roles.includes('student')) options.push('student')
  if (roles.includes('teacher')) options.push('teacher')
  return options.length ? options : ['student', 'teacher']
})

function statusLabel(value: string) {
  return statusLabels[value] ?? value
}
function canPreview(item: Resource) {
  return item.status === 'published' || item.status === 'ready'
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
const previewableResources = computed(() => resources.value.filter(canPreview))
function previewCourse() {
  const first = previewableResources.value[0]
  if (first) {
    openPreview(first)
  } else {
    notice.value = '这门课程还没有可在线预览的资料。'
    noticeTone.value = 'error'
  }
}
function memberRoleLabel(value: string) {
  return value === 'teacher' ? '教师' : '学生'
}
function candidateRoleLabel(candidate: Candidate) {
  const isStudent = candidate.roles.includes('student')
  const isTeacherRole = candidate.roles.includes('teacher')
  if (isStudent && isTeacherRole) return '教师/学生'
  return isTeacherRole ? '教师' : isStudent ? '学生' : '用户'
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
async function writeJson(path: string, method: 'POST' | 'DELETE', body?: unknown) {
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
async function responseMessage(response: Response, fallback: string) {
  try {
    const data = await response.json() as { message?: string }
    return data.message || fallback
  } catch {
    return fallback
  }
}

async function loadResources() {
  await loadResourcePage(0)
}

function changeResourcePage(target: number) {
  void goToResourcePage(target)
}

async function loadCandidates() {
  try {
    const [studentResponse, teacherResponse] = await Promise.all([
      fetch('/api/v1/users?role=student', { credentials: 'include' }),
      fetch('/api/v1/users?role=teacher', { credentials: 'include' }),
    ])
    const collected: Candidate[] = []
    for (const response of [studentResponse, teacherResponse]) {
      if (!response.ok) continue
      const users = await response.json() as Candidate[]
      for (const user of users) {
        if (!collected.some((entry) => entry.id === user.id)) collected.push(user)
      }
    }
    candidates.value = collected
  } catch {
    candidates.value = []
  }
}

async function loadMembers(): Promise<boolean> {
  membersLoading.value = true
  try {
    const response = await fetch('/api/v1/courses/' + String(route.params.id) + '/members', { credentials: 'include' })
    if (!response.ok) {
      members.value = []
      canManage.value = false
      return false
    }
    members.value = await response.json() as Member[]
    canManage.value = true
    return true
  } catch {
    members.value = []
    canManage.value = false
    return false
  } finally {
    membersLoading.value = false
  }
}

async function load() {
  loading.value = true
  error.value = ''
  notice.value = ''
  errorKind.value = 'other'
  course.value = null
  resetResources()
  members.value = []
  canManage.value = false
  try {
    const courseResponse = await fetch('/api/v1/courses/' + String(route.params.id), { credentials: 'include' })
    if (courseResponse.status === 404) {
      errorKind.value = 'notfound'
      throw new Error('课程不存在，或已被删除。')
    }
    if (courseResponse.status === 403) {
      errorKind.value = 'forbidden'
      throw new Error('你没有查看这门课程的权限。如果刚被加入课程，请重新登录后再试。')
    }
    if (!courseResponse.ok) throw new Error('课程加载失败，请稍后重试。')
    course.value = await courseResponse.json() as Course

    const meResponse = await fetch('/api/v1/me', { credentials: 'include' })
    if (meResponse.ok) me.value = await meResponse.json() as Me

    const tasks: Array<Promise<unknown>> = [loadResources()]
    if (isTeacher.value || isAdmin.value) {
      tasks.push(loadMembers().then(async (manageable) => {
        if (manageable) await loadCandidates()
      }))
    }
    await Promise.all(tasks)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '课程加载失败。'
  } finally {
    loading.value = false
  }
}

async function addMember() {
  if (!selectedUserId.value || adding.value) return
  adding.value = true
  notice.value = ''
  try {
    const response = await writeJson('/api/v1/courses/' + String(route.params.id) + '/members', 'POST', {
      userId: Number(selectedUserId.value),
      memberRole: selectedRole.value,
    })
    if (!response.ok) throw new Error(await responseMessage(response, '添加成员失败，请稍后重试。'))
    const member = await response.json() as Member
    notice.value = '已添加 ' + (member.displayName || member.username) + ' 为' + memberRoleLabel(member.memberRole) + '成员。'
    noticeTone.value = 'ok'
    selectedUserId.value = ''
    await Promise.all([loadMembers(), loadCandidates()])
  } catch (cause) {
    notice.value = cause instanceof Error ? cause.message : '添加成员失败。'
    noticeTone.value = 'error'
  } finally {
    adding.value = false
  }
}

async function removeMember(member: Member) {
  if (removingId.value !== null) return
  const name = member.displayName || member.username
  if (!window.confirm('确定将 ' + name + ' 移出这门课程吗？')) return
  removingId.value = member.userId
  notice.value = ''
  try {
    const response = await writeJson('/api/v1/courses/' + String(route.params.id) + '/members/' + member.userId, 'DELETE')
    if (!response.ok) throw new Error(await responseMessage(response, '移除成员失败，请稍后重试。'))
    notice.value = '已移除 ' + name + '。'
    noticeTone.value = 'ok'
    await Promise.all([loadMembers(), loadCandidates()])
  } catch (cause) {
    notice.value = cause instanceof Error ? cause.message : '移除成员失败。'
    noticeTone.value = 'error'
  } finally {
    removingId.value = null
  }
}

onMounted(load)
onBeforeUnmount(disposeResources)
watch(() => route.params.id, load)
watch(selectedUserId, () => {
  if (!roleOptions.value.includes(selectedRole.value)) selectedRole.value = roleOptions.value[0]
})
</script>

<template>
  <div class="course-shell">
    <AppHeader />
    <main class="course-page">
      <nav class="crumbs" aria-label="面包屑">
        <RouterLink to="/courses">课程目录</RouterLink>
        <span aria-hidden="true">/</span>
        <span>{{ course?.code || '课程详情' }}</span>
      </nav>

      <p v-if="loading" class="notice" role="status">正在加载课程信息…</p>

      <section v-else-if="error" class="state-card">
        <span class="kicker">{{ errorKind === 'forbidden' ? 'FORBIDDEN' : errorKind === 'notfound' ? 'NOT FOUND' : 'ERROR' }}</span>
        <h1>{{ errorKind === 'forbidden' ? '无权访问' : errorKind === 'notfound' ? '课程不存在' : '课程加载失败' }}</h1>
        <p>{{ error }}</p>
        <div class="state-actions">
          <button class="primary" type="button" @click="load">重试</button>
          <RouterLink class="ghost" to="/courses">返回课程目录</RouterLink>
        </div>
      </section>

      <template v-else-if="course">
        <section class="course-hero">
          <div class="course-hero-copy">
            <span class="kicker">{{ course.code }}</span>
            <h1>{{ course.title }}</h1>
            <p>{{ course.description || '这门课程暂未填写简介。' }}</p>
          </div>
          <div class="course-hero-side">
            <span class="badge" :class="course.status">{{ statusLabel(course.status) }}</span>
            <button v-if="previewableResources.length" class="ghost" type="button" @click="previewCourse">预览课程</button>
            <div v-if="isStaff" class="quick-links" aria-label="教师快捷入口">
              <RouterLink to="/teacher/resources">资源管理</RouterLink>
              <RouterLink to="/teacher/knowledge">知识管理</RouterLink>
              <RouterLink to="/graph">知识图谱</RouterLink>
            </div>
          </div>
        </section>

        <p v-if="notice" class="notice" :class="noticeTone" role="status">{{ notice }}</p>

        <section class="panel">
          <header class="panel-head">
            <h2>课程资料</h2>
            <span>{{ resourcesLoading ? '加载中…' : resourcesTotal + ' 份' }}</span>
          </header>
          <p v-if="resourcesLoading" class="muted">正在加载课程资料…</p>
          <div v-else-if="resourcesError" class="inline-error">
            <span>{{ resourcesError }}</span>
            <button type="button" @click="loadResources">重试</button>
          </div>
          <ul v-else-if="resources.length" class="resource-list">
            <li v-for="item in resources" :key="item.id">
              <div class="resource-main">
                <div class="resource-title">
                  <strong>{{ item.title }}</strong>
                  <span class="type">{{ item.resourceType ? item.resourceType.toUpperCase() : 'FILE' }}</span>
                  <span class="badge" :class="item.status">{{ statusLabel(item.status) }}</span>
                </div>
                <small :title="item.mimeType || ''">
                  {{ formatSize(item.sizeBytes) }}
                  · {{ mimeLabel(item.mimeType) }}
                  <template v-if="item.createdAt"> · {{ formatDate(item.createdAt) }}</template>
                  <template v-if="item.visibility === 'public'"> · 公开</template>
                </small>
              </div>
              <div class="resource-actions">
                <button v-if="canPreview(item)" class="preview" type="button" @click="openPreview(item)">在线预览</button>
                <a class="download" :href="'/api/v1/resources/' + item.id + '/download'">下载</a>
              </div>
            </li>
          </ul>
          <p v-else class="empty">这门课程还没有可查看的资料。已发布的学习资料会显示在这里。</p>
          <PaginationBar
            v-if="!resourcesLoading && !resourcesError && resourcesTotal > 0"
            :total="resourcesTotal"
            :page="resourcesPage"
            :size="resourcesSize"
            @change="changeResourcePage"
          />
        </section>

        <section v-if="canManage" class="panel members">
          <header class="panel-head">
            <h2>成员管理</h2>
            <span>{{ membersLoading ? '加载中…' : members.length + ' 人' }}</span>
          </header>

          <form class="add-member" @submit.prevent="addMember">
            <label>
              选择用户
              <select v-model="selectedUserId" :disabled="membersLoading || !availableCandidates.length">
                <option value="">{{ availableCandidates.length ? '请选择要加入课程的用户' : '暂无可添加的用户' }}</option>
                <option v-for="candidate in availableCandidates" :key="candidate.id" :value="String(candidate.id)">
                  {{ candidate.displayName || candidate.username }}（@{{ candidate.username }} · {{ candidateRoleLabel(candidate) }}）
                </option>
              </select>
            </label>
            <label>
              成员角色
              <select v-model="selectedRole">
                <option v-for="option in roleOptions" :key="option" :value="option">{{ option === 'teacher' ? '教师' : '学生' }}</option>
              </select>
            </label>
            <button class="primary" type="submit" :disabled="adding || !selectedUserId">
              {{ adding ? '添加中…' : '添加成员' }}
            </button>
          </form>

          <p v-if="membersLoading" class="muted">正在加载成员列表…</p>
          <ul v-else-if="members.length" class="member-list">
            <li v-for="member in members" :key="member.userId">
              <div class="member-name">
                <strong>{{ member.displayName || member.username }}</strong>
                <small>@{{ member.username }}</small>
              </div>
              <span class="member-role" :class="member.memberRole">{{ memberRoleLabel(member.memberRole) }}</span>
              <button
                class="member-remove"
                type="button"
                :disabled="removingId === member.userId"
                @click="removeMember(member)"
              >
                {{ removingId === member.userId ? '移除中…' : '移出课程' }}
              </button>
            </li>
          </ul>
          <p v-else class="empty">这门课程还没有成员。使用上方表单从用户列表中分配学生或教师。</p>
        </section>
      </template>
    </main>
    <ResourcePreviewDialog :resource="previewTarget" @close="previewTarget = null" />
  </div>
</template>

<style scoped>
.course-shell{min-height:100vh;background:var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.course-page{max-width:1080px;margin:0 auto;padding:28px 24px 72px}
.crumbs{display:flex;align-items:center;gap:8px;margin-bottom:16px;font-size:var(--mh-text-sm,12px);color:var(--mh-muted,#85889b)}
.crumbs a{color:var(--mh-accent,#6d64c8);text-decoration:none}
.crumbs a:hover{text-decoration:underline}
.notice{margin:16px 0;padding:11px 13px;border:1px solid var(--mh-line,#ececf3);background:var(--mh-surface,#fff);border-radius:var(--mh-radius-xs,8px);color:var(--mh-muted,#85889b);font-size:13px}
.notice.ok{border-color:#d6ecd9;color:var(--mh-ok-fg,#2f7d4f)}
.notice.error{border-color:#f3d6da;color:var(--mh-error-fg,#b33c4a)}
.state-card{padding:36px 28px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px);text-align:center}
.state-card h1{margin:10px 0 8px;font-size:24px}
.state-card p{margin:0 auto 20px;max-width:460px;color:var(--mh-muted,#85889b);font-size:13px;line-height:1.75}
.state-actions{display:flex;flex-wrap:wrap;gap:10px;justify-content:center}
.course-hero{display:flex;justify-content:space-between;gap:24px;padding:24px 26px;background:linear-gradient(135deg,var(--mh-surface-tint,#f3f1ff),var(--mh-surface,#fff) 62%);border:1px solid var(--mh-line,#e9e7f2);border-radius:var(--mh-radius-md,14px)}
.course-hero-copy{min-width:0}
.kicker{font-size:10px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
.course-hero h1{margin:8px 0 6px;font-size:clamp(22px,3vw,30px);line-height:1.3}
.course-hero p{margin:0;max-width:620px;color:var(--mh-muted,#85889b);font-size:var(--mh-text-md,13px);line-height:1.75;white-space:pre-line}
.course-hero-side{display:flex;flex-direction:column;align-items:flex-end;gap:12px;flex-shrink:0}
.badge{display:inline-flex;align-items:center;padding:4px 10px;border-radius:var(--mh-radius-pill,999px);background:#f1f0f6;color:#68687c;font-size:11px}
.badge.published{background:var(--mh-ok-bg,#e8f6ec);color:var(--mh-ok-fg,#2f7d4f)}
.badge.failed{background:var(--mh-error-bg,#fbeced);color:var(--mh-error-fg,#b33c4a)}
.badge.ready,.badge.processing,.badge.draft{background:var(--mh-warn-bg,#fdf3e3);color:var(--mh-warn-fg,#a8722a)}
.quick-links{display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-end}
.quick-links a{padding:7px 11px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);text-decoration:none;font-size:12px}
.quick-links a:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.panel{margin-top:20px;padding:20px 22px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px)}
.panel-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px}
.panel-head h2{margin:0;font-size:var(--mh-text-xl,17px)}
.panel-head span{font-size:12px;color:var(--mh-muted,#85889b)}
.muted{color:var(--mh-muted,#85889b);font-size:13px}
.empty{margin:0;padding:14px;border:1px dashed var(--mh-line,#e3e1ee);border-radius:var(--mh-radius-xs,8px);color:var(--mh-muted,#85889b);font-size:13px}
.inline-error{display:flex;align-items:center;gap:10px;flex-wrap:wrap;color:var(--mh-error-fg,#b33c4a);font-size:13px}
.inline-error button{border:0;background:transparent;color:var(--mh-accent,#6d64c8);font-size:13px;cursor:pointer;padding:0}
.resource-list{list-style:none;margin:0;padding:0}
.resource-list li{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:13px 0;border-top:1px solid #f1f0f7}
.resource-list li:first-child{border-top:0}
.resource-main{min-width:0}
.resource-title{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.resource-title strong{font-size:var(--mh-text-lg,14px);color:var(--mh-ink,#202238);word-break:break-word}
.type{font-size:10px;letter-spacing:.1em;color:var(--mh-accent-ink,#8178ca)}
.resource-main small{display:block;margin-top:5px;color:var(--mh-muted,#9a9aac);font-size:11px;line-height:1.5}
.resource-actions{display:flex;align-items:center;gap:8px;flex-shrink:0}
.preview{padding:7px 12px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-accent,#6d64c8);font:inherit;font-size:12px;cursor:pointer}
.preview:hover{background:var(--mh-accent-soft,#f1efff);border-color:var(--mh-accent,#6d64c8)}
.download{flex-shrink:0;padding:7px 12px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);color:var(--mh-accent,#6d64c8);text-decoration:none;font-size:12px}
.download:hover{background:var(--mh-accent-soft,#f1efff)}
.add-member{display:flex;flex-wrap:wrap;align-items:flex-end;gap:10px;margin:0 0 16px;padding:14px;background:var(--mh-fog,#f8f9fc);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-sm,10px)}
.add-member label{display:grid;gap:5px;font-size:11px;color:var(--mh-ink-soft,#55566a)}
.add-member select{min-width:190px;padding:8px 10px;border:1px solid #e4e4ed;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);font:inherit;font-size:13px;color:var(--mh-ink,#202238)}
.add-member select:disabled{color:var(--mh-muted,#85889b);background:#f5f5f9}
.member-list{list-style:none;margin:0;padding:0}
.member-list li{display:flex;align-items:center;gap:12px;padding:11px 0;border-top:1px solid #f1f0f7}
.member-list li:first-child{border-top:0}
.member-name{min-width:0}
.member-name strong{display:block;font-size:13px;color:var(--mh-ink,#202238);word-break:break-word}
.member-name small{display:block;margin-top:3px;color:var(--mh-muted,#85889b);font-size:11px}
.member-role{padding:3px 9px;border-radius:var(--mh-radius-pill,999px);background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);font-size:11px}
.member-role.teacher{background:var(--mh-ok-bg,#e8f6ec);color:var(--mh-ok-fg,#2f7d4f)}
.member-remove{margin-left:auto;padding:6px 11px;border:1px solid #efd9dc;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-error-fg,#b33c4a);font-size:12px;cursor:pointer}
.member-remove:hover{background:var(--mh-error-bg,#fbeced)}
.member-remove:disabled{opacity:.6;cursor:default}
.primary{display:inline-flex;align-items:center;justify-content:center;padding:9px 15px;border:0;border-radius:var(--mh-radius-xs,8px);background:var(--mh-accent,#6d64c8);color:#fff;font-size:13px;cursor:pointer;text-decoration:none}
.primary:hover{background:var(--mh-accent-ink,#5e56bb)}
.primary:disabled{opacity:.6;cursor:default}
.primary:focus-visible{outline:none;box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 24%))}
.ghost{display:inline-flex;align-items:center;padding:9px 15px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);text-decoration:none;font-size:13px}
.ghost:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
@media(max-width:820px){
  .course-hero{flex-direction:column}
  .course-hero-side{align-items:flex-start}
  .quick-links{justify-content:flex-start}
}
@media(max-width:600px){
  .course-page{padding:20px 16px 56px}
  .course-hero,.panel{padding:18px}
  .resource-list li{flex-direction:column;align-items:flex-start;gap:10px}
  .resource-actions{width:100%}
  .download{flex:1;text-align:center;box-sizing:border-box}
  .add-member{flex-direction:column;align-items:stretch}
  .add-member select{min-width:0;width:100%}
  .add-member .primary{width:100%}
  .member-list li{flex-wrap:wrap}
  .member-remove{margin-left:0}
  .state-card{padding:28px 20px}
}
</style>
