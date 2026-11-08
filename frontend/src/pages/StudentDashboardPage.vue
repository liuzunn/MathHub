<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import { pageItems, pageQuery } from '../api/pagination'

type Me = { displayName: string; roles: string[] }
type Course = { id: number; code: string; title: string; description: string | null; ownerId: number; status: string }
type Resource = { id: number; title: string; status: string; resourceType: string; createdAt: string }
type Session = { id: number; title: string; createdAt: string }

const me = ref<Me | null>(null)
const courses = ref<Course[]>([])
const sessions = ref<Session[]>([])
const sessionTotal = ref(0)
const publishedByCourse = ref<Record<number, number>>({})
const loading = ref(true)
const error = ref('')

const totalResources = computed(() => Object.values(publishedByCourse.value).reduce((sum, value) => sum + value, 0))

onMounted(load)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [meResponse, coursesResponse, sessionsResponse] = await Promise.all([
      fetch('/api/v1/me', { credentials: 'include' }),
      fetch('/api/v1/courses?' + pageQuery(0, 100), { credentials: 'include' }),
      fetch('/api/v1/chat/sessions?' + pageQuery(0, 5), { credentials: 'include' }),
    ])
    if (meResponse.ok) me.value = await meResponse.json() as Me
    if (!coursesResponse.ok) throw new Error('课程加载失败，请稍后重试。')
    courses.value = pageItems(await coursesResponse.json() as Course[] | { items: Course[] })
    if (sessionsResponse.ok) {
      const payload = await sessionsResponse.json() as Session[] | { items: Session[]; total: number }
      sessions.value = pageItems(payload)
      sessionTotal.value = Array.isArray(payload) ? payload.length : payload.total
    }
    const counts: Record<number, number> = {}
    await Promise.all(courses.value.map(async (course) => {
      try {
        const response = await fetch('/api/v1/courses/' + course.id + '/resources?' + pageQuery(0, 100), { credentials: 'include' })
        if (!response.ok) { counts[course.id] = 0; return }
        const resources = pageItems(await response.json() as Resource[] | { items: Resource[] })
        counts[course.id] = resources.filter((item) => item.status === 'published').length
      } catch {
        counts[course.id] = 0
      }
    }))
    publishedByCourse.value = counts
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '页面加载失败。'
  } finally {
    loading.value = false
  }
}

function formatDate(value: string) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
</script>

<template>
  <div class="dash-shell">
    <AppHeader />
    <main class="dash-page">
      <section class="dash-hero">
        <div>
          <span class="dash-kicker">STUDENT WORKSPACE</span>
          <h1>你好，{{ me?.displayName || '同学' }}</h1>
          <p>这里汇总你可访问的课程、已发布资料和 AI 学习记录。提问时只会检索你有权查看的已发布内容。</p>
        </div>
        <div class="dash-hero-actions">
          <RouterLink class="dash-primary" to="/student/assistant">开始 AI 提问 ↗</RouterLink>
          <RouterLink class="dash-ghost" to="/courses">浏览课程目录</RouterLink>
        </div>
      </section>

      <p v-if="error" class="dash-notice error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
      <p v-if="loading" class="dash-notice" role="status">正在加载学习数据…</p>

      <template v-if="!loading">
        <section class="dash-kpis" aria-label="学习概览">
          <article><strong>{{ courses.length }}</strong><span>我的课程</span></article>
          <article><strong>{{ totalResources }}</strong><span>可读资料</span></article>
          <article><strong>{{ sessionTotal }}</strong><span>AI 会话</span></article>
        </section>

        <section class="dash-block">
          <div class="dash-block-head">
            <h2>我的课程</h2>
            <RouterLink class="dash-link" to="/courses">全部课程 ↗</RouterLink>
          </div>
          <div v-if="courses.length" class="dash-courses">
            <article v-for="course in courses" :key="course.id" class="dash-course">
              <span class="dash-code">{{ course.code }}</span>
              <h3>{{ course.title }}</h3>
              <p>{{ course.description || '暂无课程简介。' }}</p>
              <div class="dash-foot">
                <span>{{ publishedByCourse[course.id] || 0 }} 份已发布资料</span>
                <div class="dash-actions">
                  <RouterLink to="/student/assistant">提问</RouterLink>
                  <RouterLink to="/graph">图谱</RouterLink>
                </div>
              </div>
            </article>
          </div>
          <p v-else class="dash-empty">还没有加入任何课程。请联系任课教师在课程中添加你，或先浏览课程目录。</p>
        </section>

        <section class="dash-block dash-two-col">
          <div>
            <div class="dash-block-head"><h2>快速入口</h2></div>
            <div class="dash-quick-grid">
              <RouterLink class="dash-quick" to="/student/assistant"><span>✳</span><strong>AI 学习助手</strong><small>基于已发布资料回答并给出引用</small></RouterLink>
              <RouterLink class="dash-quick" to="/graph"><span>⌁</span><strong>知识图谱</strong><small>查看课程概念、算法与工具关系</small></RouterLink>
              <RouterLink class="dash-quick" to="/competitions"><span>🏆</span><strong>竞赛中心</strong><small>浏览赛事信息与公开资料</small></RouterLink>
              <RouterLink class="dash-quick" to="/tools"><span>⌘</span><strong>工具目录</strong><small>直达建模与科研软件官方站点</small></RouterLink>
            </div>
          </div>
          <div>
            <div class="dash-block-head"><h2>最近会话</h2></div>
            <ul v-if="sessions.length" class="dash-sessions">
              <li v-for="session in sessions.slice(0, 5)" :key="session.id"><strong>{{ session.title }}</strong><small>{{ formatDate(session.createdAt) }}</small></li>
            </ul>
            <p v-else class="dash-empty small">还没有提问记录，进入 AI 助手开始第一次对话。</p>
            <RouterLink class="dash-link" to="/student/assistant">打开 AI 助手 ↗</RouterLink>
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
.dash-primary{background:#6d64c8;color:#fff;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px}
.dash-ghost{border:1px solid #e4e2f0;background:#fff;color:#55566a;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px}
.dash-notice{margin:16px 0;padding:11px 13px;border:1px solid #ececf3;background:#fff;border-radius:9px;color:#85889b;font-size:13px}
.dash-notice.error{border-color:#f3d6da;color:#b33c4a}
.dash-notice button{margin-left:8px;border:0;background:transparent;color:#6d64c8;cursor:pointer}
.dash-kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:18px 0}
.dash-kpis article{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px}
.dash-kpis strong{display:block;font-size:24px;color:#4c44a8}
.dash-kpis span{font-size:12px;color:#85889b}
.dash-block{margin-top:24px}
.dash-block-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
.dash-block-head h2{font-size:17px;margin:0;color:#202238}
.dash-link{color:#6d64c8;text-decoration:none;font-size:12px}
.dash-courses{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.dash-course{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px;display:flex;flex-direction:column;gap:8px}
.dash-course .dash-code{font-size:10px;letter-spacing:.12em;color:#8f86e8}
.dash-course h3{margin:0;font-size:15px;color:#202238}
.dash-course p{margin:0;color:#85889b;font-size:12px;line-height:1.6;flex:1}
.dash-foot{display:flex;justify-content:space-between;align-items:center;border-top:1px solid #f1f0f7;padding-top:10px;font-size:11px;color:#85889b}
.dash-actions{display:flex;gap:10px}
.dash-actions a{color:#6d64c8;text-decoration:none}
.dash-two-col{display:grid;grid-template-columns:1.4fr 1fr;gap:24px}
.dash-quick-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.dash-quick{display:grid;gap:4px;background:#fff;border:1px solid #ececf3;border-radius:12px;padding:14px 16px;text-decoration:none;color:#202238}
.dash-quick:hover{border-color:#d9d4f2}
.dash-quick span{color:#6d64c8}
.dash-quick strong{font-size:13px}
.dash-quick small{color:#85889b;font-size:11px;line-height:1.5}
.dash-sessions{list-style:none;margin:0 0 10px;padding:0;display:grid;gap:8px}
.dash-sessions li{display:flex;justify-content:space-between;gap:10px;background:#fff;border:1px solid #ececf3;border-radius:9px;padding:10px 12px;font-size:12px}
.dash-sessions small{color:#9a9aac}
.dash-empty{color:#85889b;font-size:13px;background:#fff;border:1px dashed #e3e1ee;border-radius:12px;padding:16px}
.dash-empty.small{padding:13px}
@media(max-width:860px){.dash-hero{flex-direction:column;align-items:flex-start}.dash-two-col{grid-template-columns:1fr}.dash-kpis{grid-template-columns:1fr}.dash-quick-grid{grid-template-columns:1fr}}
</style>
