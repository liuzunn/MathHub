<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import { pageItems, pageQuery } from '../api/pagination'

type Me = { displayName: string; roles: string[] }
type Course = { id: number; code: string; title: string; description: string | null; ownerId: number; status: string }
type Resource = { id: number; title: string; status: string; resourceType: string; createdAt: string }
type CourseStats = { total: number; published: number; pending: number }
type CourseFeedback = { courseId: number; code: string; title: string; answers: number; rated: number; helpful: number; unhelpful: number }
type RecentFeedback = { messageId: number; sessionId: number; sessionTitle: string; courseCode: string; courseTitle: string; excerpt: string; comment: string | null; createdAt: string }
type FeedbackSummary = { answers: number; rated: number; helpful: number; unhelpful: number; helpfulRate: number; courses: CourseFeedback[]; recent: RecentFeedback[] }

const me = ref<Me | null>(null)
const courses = ref<Course[]>([])
const stats = ref<Record<number, CourseStats>>({})
const recentResources = ref<Array<Resource & { courseTitle: string }>>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeTone = ref<'ok' | 'error'>('ok')
const feedback = ref<FeedbackSummary | null>(null)
const feedbackLoading = ref(true)
const feedbackError = ref('')

const form = ref({ code: '', title: '', description: '' })
const creating = ref(false)

const totalResources = computed(() => Object.values(stats.value).reduce((sum, item) => sum + item.total, 0))
const totalPublished = computed(() => Object.values(stats.value).reduce((sum, item) => sum + item.published, 0))
const totalPending = computed(() => Object.values(stats.value).reduce((sum, item) => sum + item.pending, 0))

const statusLabels: Record<string, string> = {
  published: '已发布', ready: '待发布', processing: '解析中', draft: '草稿', withdrawn: '已撤回', failed: '失败',
}

onMounted(load)
onMounted(loadFeedback)

async function loadFeedback() {
  feedbackLoading.value = true
  feedbackError.value = ''
  try {
    const response = await fetch('/api/v1/teacher/feedback', { credentials: 'include' })
    if (!response.ok) throw new Error('问答反馈暂时无法加载。')
    feedback.value = await response.json() as FeedbackSummary
  } catch (cause) {
    feedback.value = null
    feedbackError.value = cause instanceof Error ? cause.message : '问答反馈暂时无法加载。'
  } finally {
    feedbackLoading.value = false
  }
}

function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [meResponse, coursesResponse] = await Promise.all([
      fetch('/api/v1/me', { credentials: 'include' }),
      fetch('/api/v1/courses?' + pageQuery(0, 100), { credentials: 'include' }),
    ])
    if (meResponse.ok) me.value = await meResponse.json() as Me
    if (!coursesResponse.ok) throw new Error('课程加载失败，请稍后重试。')
    courses.value = pageItems(await coursesResponse.json() as Course[] | { items: Course[] })

    const collected: Array<Resource & { courseTitle: string }> = []
    const nextStats: Record<number, CourseStats> = {}
    await Promise.all(courses.value.map(async (course) => {
      try {
        const response = await fetch('/api/v1/courses/' + course.id + '/resources?' + pageQuery(0, 100), { credentials: 'include' })
        const resources = response.ok
          ? pageItems(await response.json() as Resource[] | { items: Resource[] })
          : []
        for (const item of resources) collected.push({ ...item, courseTitle: course.title })
        nextStats[course.id] = {
          total: resources.length,
          published: resources.filter((item) => item.status === 'published').length,
          pending: resources.filter((item) => item.status === 'ready' || item.status === 'processing' || item.status === 'draft').length,
        }
      } catch {
        nextStats[course.id] = { total: 0, published: 0, pending: 0 }
      }
    }))
    stats.value = nextStats
    recentResources.value = collected.sort((a, b) => (b.createdAt || '').localeCompare(a.createdAt || '')).slice(0, 6)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '页面加载失败。'
  } finally {
    loading.value = false
  }
}

async function createCourse() {
  if (!form.value.code.trim() || !form.value.title.trim() || creating.value) return
  creating.value = true
  notice.value = ''
  try {
    await fetch('/api/v1/auth/csrf', { credentials: 'include' })
    const response = await fetch('/api/v1/courses', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-XSRF-TOKEN': csrfToken() },
      body: JSON.stringify({ code: form.value.code.trim(), title: form.value.title.trim(), description: form.value.description.trim() }),
    })
    if (!response.ok) throw new Error((await response.json() as { message?: string }).message || '创建课程失败。')
    notice.value = '课程已创建。'
    noticeTone.value = 'ok'
    form.value = { code: '', title: '', description: '' }
    await load()
  } catch (cause) {
    notice.value = cause instanceof Error ? cause.message : '创建课程失败。'
    noticeTone.value = 'error'
  } finally {
    creating.value = false
  }
}

function formatDate(value: string) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function ratePercent(row: CourseFeedback) {
  return row.rated ? Math.round(row.helpful * 100 / row.rated) + '%' : '—'
}
</script>

<template>
  <div class="dash-shell">
    <AppHeader />
    <main class="dash-page">
      <section class="dash-hero">
        <div>
          <span class="dash-kicker">TEACHER WORKSPACE</span>
          <h1>你好，{{ me?.displayName || '老师' }}</h1>
          <p>管理你负责的课程、上传并发布资料、维护知识图谱。学生只能检索到已发布且有权访问的内容。</p>
        </div>
        <div class="dash-hero-actions">
          <RouterLink class="dash-primary" to="/teacher/resources">管理课程资源 ↗</RouterLink>
          <RouterLink class="dash-ghost" to="/teacher/knowledge">维护知识图谱</RouterLink>
        </div>
      </section>

      <p v-if="error" class="dash-notice error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
      <p v-if="loading" class="dash-notice" role="status">正在加载教师数据…</p>
      <p v-if="notice" class="dash-notice" :class="noticeTone" role="status">{{ notice }}</p>

      <template v-if="!loading">
        <section class="dash-kpis" aria-label="教学概览">
          <article><strong>{{ courses.length }}</strong><span>我的课程</span></article>
          <article><strong>{{ totalResources }}</strong><span>资料总数</span></article>
          <article><strong>{{ totalPublished }}</strong><span>已发布</span></article>
          <article><strong>{{ totalPending }}</strong><span>待发布</span></article>
        </section>

        <section class="dash-block" aria-labelledby="feedback-title">
          <div class="dash-block-head">
            <h2 id="feedback-title">问答反馈</h2>
            <button class="dash-text-action" type="button" @click="loadFeedback">刷新</button>
          </div>
          <p v-if="feedbackLoading" class="dash-notice" role="status">正在汇总问答反馈…</p>
          <p v-else-if="feedbackError" class="dash-notice error" role="alert">
            {{ feedbackError }}
            <button type="button" @click="loadFeedback">重试</button>
          </p>
          <template v-else-if="feedback">
            <div class="feedback-kpis">
              <article><strong>{{ feedback.helpfulRate }}%</strong><span>有用率（{{ feedback.rated }} 条评价）</span></article>
              <article><strong>{{ feedback.answers }}</strong><span>引用课程资料的回答</span></article>
              <article><strong>{{ feedback.helpful }}</strong><span>有帮助</span></article>
              <article><strong :class="{ warn: feedback.unhelpful > 0 }">{{ feedback.unhelpful }}</strong><span>需要改进</span></article>
            </div>
            <div class="feedback-grid">
              <div class="feedback-block">
                <h3>按课程统计</h3>
                <p v-if="!feedback.courses.length" class="dash-empty small">还没有引用你课程资料的回答。发布资料并让学生在助手中提问后，这里会出现统计。</p>
                <div v-else class="feedback-table-wrap">
                  <table class="feedback-table">
                    <thead><tr><th>课程</th><th>回答</th><th>评价</th><th>有用率</th></tr></thead>
                    <tbody>
                      <tr v-for="row in feedback.courses" :key="row.courseId">
                        <td><span class="feedback-code">{{ row.code }}</span><span class="feedback-title">{{ row.title }}</span></td>
                        <td>{{ row.answers }}</td>
                        <td>{{ row.rated }}</td>
                        <td>{{ ratePercent(row) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
              <div class="feedback-block">
                <h3>近期低分反馈</h3>
                <p v-if="!feedback.recent.length" class="dash-empty small">暂无「没帮助」反馈。</p>
                <ul v-else class="feedback-recent">
                  <li v-for="item in feedback.recent" :key="item.messageId">
                    <div class="recent-head"><strong>{{ item.courseCode }}</strong><span>{{ formatDate(item.createdAt) }}</span></div>
                    <p>{{ item.comment || '未填写说明' }}</p>
                    <small>回答节选：{{ item.excerpt }}</small>
                  </li>
                </ul>
              </div>
            </div>
          </template>
        </section>

        <section class="dash-block">
          <div class="dash-block-head">
            <h2>课程与资源</h2>
            <RouterLink class="dash-link" to="/courses">课程目录 ↗</RouterLink>
          </div>
          <div v-if="courses.length" class="dash-courses">
            <article v-for="course in courses" :key="course.id" class="dash-course">
              <span class="dash-code">{{ course.code }}</span>
              <h3>{{ course.title }}</h3>
              <p>{{ course.description || '暂无课程简介。' }}</p>
              <div class="dash-counts">
                <span>资料 {{ stats[course.id]?.total || 0 }}</span>
                <span class="ok">已发布 {{ stats[course.id]?.published || 0 }}</span>
                <span v-if="stats[course.id]?.pending" class="warn">待发布 {{ stats[course.id]?.pending }}</span>
              </div>
              <div class="dash-actions">
                <RouterLink to="/teacher/resources">资源管理</RouterLink>
                <RouterLink to="/teacher/knowledge">知识管理</RouterLink>
                <RouterLink to="/graph">图谱</RouterLink>
              </div>
            </article>
          </div>
          <p v-else class="dash-empty">还没有课程。用下面的表单创建第一门课程，或前往资源管理页。</p>
        </section>

        <section class="dash-block dash-two-col">
          <div>
            <div class="dash-block-head"><h2>新建课程</h2></div>
            <form class="dash-form" @submit.prevent="createCourse">
              <label>课程编码<input v-model="form.code" required maxlength="64" placeholder="例如 MATH101" /></label>
              <label>课程名称<input v-model="form.title" required maxlength="200" placeholder="例如 数学建模方法与实践" /></label>
              <label>课程简介<textarea v-model="form.description" rows="3" maxlength="10000" placeholder="可选" /></label>
              <button class="dash-primary" type="submit" :disabled="creating">{{ creating ? '创建中…' : '创建课程' }}</button>
            </form>
          </div>
          <div>
            <div class="dash-block-head"><h2>最近资源</h2><RouterLink class="dash-link" to="/teacher/resources">全部 ↗</RouterLink></div>
            <ul v-if="recentResources.length" class="dash-resources">
              <li v-for="resource in recentResources" :key="resource.id">
                <div><strong>{{ resource.title }}</strong><small>{{ resource.courseTitle }} · {{ resource.resourceType.toUpperCase() }} · {{ formatDate(resource.createdAt) }}</small></div>
                <span class="dash-status" :class="resource.status">{{ statusLabels[resource.status] || resource.status }}</span>
              </li>
            </ul>
            <p v-else class="dash-empty small">还没有上传资料。进入资源管理页上传 PDF/PPTX/DOCX。</p>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>

<style scoped>
.dash-shell{min-height:100vh;background:#f8f9fc;color:#202238}
.dash-page{max-width:1080px;margin:0 auto;padding:32px 24px 72px}
.dash-hero{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;padding:24px 26px;background:linear-gradient(135deg,#f3f1ff,#fdfdff 62%);border:1px solid #e9e7f2;border-radius:14px}
.dash-hero h1{margin:8px 0 6px;font-size:26px;color:#202238}
.dash-hero p{margin:0;color:#85889b;font-size:13px;line-height:1.7;max-width:560px}
.dash-kicker{font-size:10px;letter-spacing:.18em;color:#8f86e8}
.dash-hero-actions{display:flex;gap:10px;flex-shrink:0}
.dash-primary{background:#6d64c8;color:#fff;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px;border:0;cursor:pointer}
.dash-ghost{border:1px solid #e4e2f0;background:#fff;color:#55566a;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px}
.dash-notice{margin:16px 0;padding:11px 13px;border:1px solid #ececf3;background:#fff;border-radius:9px;color:#85889b;font-size:13px}
.dash-notice.error{border-color:#f3d6da;color:#b33c4a}
.dash-notice.ok{border-color:#d6ecd9;color:#2f7d4f}
.dash-notice button{margin-left:8px;border:0;background:transparent;color:#6d64c8;cursor:pointer}
.dash-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:18px 0}
.dash-kpis article{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px}
.dash-kpis strong{display:block;font-size:24px;color:#4c44a8}
.dash-kpis span{font-size:12px;color:#85889b}
.dash-block{margin-top:24px}
.dash-block-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
.dash-block-head h2{font-size:17px;margin:0;color:#202238}
.dash-link{color:#6d64c8;text-decoration:none;font-size:12px}
.dash-courses{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px}
.dash-course{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px;display:flex;flex-direction:column;gap:8px}
.dash-course .dash-code{font-size:10px;letter-spacing:.12em;color:#8f86e8}
.dash-course h3{margin:0;font-size:15px;color:#202238}
.dash-course p{margin:0;color:#85889b;font-size:12px;line-height:1.6;flex:1}
.dash-counts{display:flex;gap:10px;font-size:11px;color:#85889b;flex-wrap:wrap}
.dash-counts .ok{color:#2f7d4f}
.dash-counts .warn{color:#a8722a}
.dash-actions{display:flex;gap:12px;border-top:1px solid #f1f0f7;padding-top:10px}
.dash-actions a{color:#6d64c8;text-decoration:none;font-size:12px}
.dash-two-col{display:grid;grid-template-columns:1fr 1.2fr;gap:24px}
.dash-form{display:grid;gap:10px;background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px}
.dash-form label{display:grid;gap:6px;font-size:12px;color:#55566a}
.dash-form input,.dash-form textarea{padding:10px;border:1px solid #e4e4ed;border-radius:8px;font:inherit;font-size:13px}
.dash-form button{justify-self:start}
.dash-resources{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.dash-resources li{display:flex;justify-content:space-between;align-items:center;gap:12px;background:#fff;border:1px solid #ececf3;border-radius:9px;padding:10px 12px}
.dash-resources strong{display:block;font-size:13px}
.dash-resources small{color:#9a9aac;font-size:11px}
.dash-status{font-size:11px;padding:3px 8px;border-radius:999px;background:#f1f0f6;color:#68687c;flex-shrink:0}
.dash-status.published{background:#e8f6ec;color:#2f7d4f}
.dash-status.ready,.dash-status.processing,.dash-status.draft{background:#fdf3e3;color:#a8722a}
.dash-empty{color:#85889b;font-size:13px;background:#fff;border:1px dashed #e3e1ee;border-radius:12px;padding:16px}
.dash-empty.small{padding:13px}
.dash-text-action{border:0;background:transparent;color:#6d64c8;font-size:12px;cursor:pointer;padding:0;font-family:inherit}
.feedback-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:14px}
.feedback-kpis article{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:14px 16px}
.feedback-kpis strong{display:block;font-size:22px;color:#4c44a8}
.feedback-kpis strong.warn{color:#a8722a}
.feedback-kpis span{font-size:11px;color:#85889b}
.feedback-grid{display:grid;grid-template-columns:1.15fr 1fr;gap:16px}
.feedback-block{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px;min-width:0}
.feedback-block h3{margin:0 0 10px;font-size:14px;color:#202238}
.feedback-table-wrap{overflow:auto}
.feedback-table{width:100%;border-collapse:collapse;font-size:12px}
.feedback-table th{text-align:left;padding:8px 6px;color:#85889b;font-weight:500;border-bottom:1px solid #ececf3;white-space:nowrap}
.feedback-table td{padding:9px 6px;border-bottom:1px solid #f3f2f8;color:#3b3b53;vertical-align:top}
.feedback-table tr:last-child td{border-bottom:0}
.feedback-code{display:block;font-size:10px;letter-spacing:.08em;color:#8f86e8}
.feedback-title{display:block;margin-top:2px;line-height:1.5}
.feedback-recent{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.feedback-recent li{padding:10px 12px;border:1px solid #f1f0f7;border-radius:9px;background:#fcfcfe}
.recent-head{display:flex;justify-content:space-between;gap:10px;font-size:11px;color:#85889b}
.recent-head strong{color:#5e56bb;font-size:11px}
.feedback-recent p{margin:6px 0 4px;font-size:12px;color:#3b3b53;line-height:1.6}
.feedback-recent small{display:block;color:#9a9aac;font-size:11px;line-height:1.5}
@media(max-width:900px){.dash-hero{flex-direction:column;align-items:flex-start}.dash-two-col{grid-template-columns:1fr}.dash-kpis{grid-template-columns:1fr 1fr}.feedback-grid{grid-template-columns:1fr}.feedback-kpis{grid-template-columns:1fr 1fr}}
</style>
