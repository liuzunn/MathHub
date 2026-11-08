<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'

type CourseHit = { id: number; code: string; title: string; description: string | null }
type ResourceHit = { id: number; courseId: number; courseTitle: string; title: string; mimeType: string | null; createdAt: string }
type CompetitionHit = { slug: string; name: string; organizer: string | null; summary: string | null }
type ToolHit = { slug: string; name: string; category: string | null; summary: string | null }
type NodeHit = { id: number; nodeType: string; name: string; courseId: number | null; courseTitle: string | null }
type SearchResult = {
  query: string
  courses: CourseHit[]
  resources: ResourceHit[]
  competitions: CompetitionHit[]
  tools: ToolHit[]
  nodes: NodeHit[]
}

const route = useRoute()
const router = useRouter()
const input = ref(String(route.query.q ?? ''))
const loading = ref(false)
const error = ref('')
const result = ref<SearchResult>({ query: '', courses: [], resources: [], competitions: [], tools: [], nodes: [] })

const tabs = [
  { value: 'all', label: '全部' },
  { value: 'course', label: '课程' },
  { value: 'resource', label: '资料' },
  { value: 'competition', label: '竞赛' },
  { value: 'tool', label: '工具' },
  { value: 'node', label: '知识节点' },
] as const
const activeType = computed(() => String(route.query.type ?? 'all'))
const keyword = computed(() => String(route.query.q ?? '').trim())
const total = computed(() => result.value.courses.length + result.value.resources.length
  + result.value.competitions.length + result.value.tools.length + result.value.nodes.length)

function submit() {
  const value = input.value.trim()
  if (!value) return
  const query: Record<string, string> = { q: value }
  if (activeType.value !== 'all') query.type = activeType.value
  void router.push({ path: '/search', query })
}

function selectType(type: string) {
  if (!keyword.value) return
  const query: Record<string, string> = { q: keyword.value }
  if (type !== 'all') query.type = type
  void router.push({ path: '/search', query })
}

function mimeLabel(mime: string | null) {
  if (!mime) return '文件'
  if (mime === 'application/pdf') return 'PDF'
  if (mime.includes('wordprocessingml')) return 'Word'
  if (mime.includes('presentationml')) return 'PowerPoint'
  return mime.split('/').pop()?.toUpperCase() ?? '文件'
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleDateString('zh-CN')
}

async function load() {
  input.value = keyword.value
  if (!keyword.value) {
    result.value = { query: '', courses: [], resources: [], competitions: [], tools: [], nodes: [] }
    loading.value = false
    error.value = ''
    return
  }
  loading.value = true
  error.value = ''
  try {
    const params = new URLSearchParams({ q: keyword.value, limit: '20' })
    if (activeType.value !== 'all') params.set('type', activeType.value)
    const response = await fetch('/api/v1/search?' + params, { credentials: 'include' })
    if (!response.ok) throw new Error('搜索暂时不可用，请稍后重试。')
    result.value = await response.json() as SearchResult
  } catch (cause) {
    result.value = { query: keyword.value, courses: [], resources: [], competitions: [], tools: [], nodes: [] }
    error.value = cause instanceof Error ? cause.message : '搜索失败。'
  } finally {
    loading.value = false
  }
}

watch(() => route.fullPath, load, { immediate: true })
</script>

<template>
  <div class="search-shell">
    <AppHeader />
    <main class="search-page">
      <nav class="crumbs" aria-label="面包屑"><RouterLink to="/">← MathHub 首页</RouterLink></nav>
      <span class="section-kicker">SEARCH MATHHUB</span>
      <h1>全局搜索</h1>
      <p class="intro">搜索当前账号可读的课程与已发布资料，以及公开的竞赛、工具和知识节点。</p>

      <form class="search-form" role="search" @submit.prevent="submit">
        <input v-model="input" aria-label="搜索关键词" placeholder="输入课程、资料、竞赛或工具关键词" />
        <button type="submit">搜索</button>
      </form>

      <div class="search-tabs" role="tablist" aria-label="按类型筛选">
        <button
          v-for="tab in tabs"
          :key="tab.value"
          type="button"
          role="tab"
          :aria-selected="activeType === tab.value"
          :class="{ active: activeType === tab.value }"
          @click="selectType(tab.value)"
        >{{ tab.label }}</button>
      </div>

      <p v-if="loading" class="hint" role="status">正在搜索…</p>
      <p v-else-if="error" class="hint error" role="alert">{{ error }}</p>
      <p v-else-if="!keyword" class="hint">输入关键词开始搜索；也可以从首页搜索框直接进入。</p>
      <template v-else>
        <p class="summary">“{{ keyword }}” 显示 {{ total }} 条结果（每组最多 20 条）</p>
        <p v-if="!total" class="empty">没有找到匹配内容，试试更短的关键词或切换类型。</p>

        <section v-if="result.courses.length" class="panel">
          <header><h2>课程</h2><span>{{ result.courses.length }}</span></header>
          <ul>
            <li v-for="course in result.courses" :key="course.id">
              <RouterLink :to="'/courses/' + course.id">
                <strong>{{ course.title }}</strong>
                <small>{{ course.code }} · {{ course.description || '暂无简介' }}</small>
              </RouterLink>
            </li>
          </ul>
        </section>

        <section v-if="result.resources.length" class="panel">
          <header><h2>资料</h2><span>{{ result.resources.length }}</span></header>
          <ul>
            <li v-for="resource in result.resources" :key="resource.id">
              <RouterLink :to="'/courses/' + resource.courseId">
                <strong>{{ resource.title }}</strong>
                <small>{{ resource.courseTitle }} · {{ mimeLabel(resource.mimeType) }} · {{ formatDate(resource.createdAt) }}</small>
              </RouterLink>
            </li>
          </ul>
        </section>

        <section v-if="result.competitions.length" class="panel">
          <header><h2>竞赛</h2><span>{{ result.competitions.length }}</span></header>
          <ul>
            <li v-for="competition in result.competitions" :key="competition.slug">
              <RouterLink :to="'/competitions/' + competition.slug">
                <strong>{{ competition.name }}</strong>
                <small>{{ competition.organizer || '主办方待补充' }} · {{ competition.summary || '' }}</small>
              </RouterLink>
            </li>
          </ul>
        </section>

        <section v-if="result.tools.length" class="panel">
          <header><h2>工具</h2><span>{{ result.tools.length }}</span></header>
          <ul>
            <li v-for="tool in result.tools" :key="tool.slug">
              <RouterLink :to="'/tools/' + tool.slug">
                <strong>{{ tool.name }}</strong>
                <small>{{ tool.category || '未分类' }} · {{ tool.summary || '' }}</small>
              </RouterLink>
            </li>
          </ul>
        </section>

        <section v-if="result.nodes.length" class="panel">
          <header><h2>知识节点</h2><span>{{ result.nodes.length }}</span></header>
          <ul>
            <li v-for="node in result.nodes" :key="node.id">
              <RouterLink :to="node.courseId ? '/graph?courseId=' + node.courseId : '/graph'">
                <strong>{{ node.name }}</strong>
                <small>{{ node.nodeType }}<template v-if="node.courseTitle"> · {{ node.courseTitle }}</template></small>
              </RouterLink>
            </li>
          </ul>
        </section>
      </template>
    </main>
  </div>
</template>

<style scoped>
.search-shell{min-height:100vh;background:var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.search-page{max-width:980px;margin:0 auto;padding:32px 24px 72px}
.crumbs{margin-bottom:20px;font-size:12px}
.crumbs a{color:var(--mh-accent,#6d64c8);text-decoration:none}
.section-kicker{font-size:11px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
h1{font-size:clamp(28px,4vw,34px);margin:10px 0 8px}
.intro{color:var(--mh-muted,#85889b);font-size:13px;line-height:1.7;margin:0}
.search-form{display:flex;gap:10px;margin:22px 0 14px}
.search-form input{flex:1;min-width:0;height:44px;border:1px solid var(--mh-line,#e4e2f0);border-radius:10px;padding:0 14px;font:inherit;font-size:14px;background:#fff;color:inherit}
.search-form input:focus{outline:none;border-color:var(--mh-accent,#6d64c8);box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 18%))}
.search-form button{height:44px;padding:0 20px;border:0;border-radius:10px;background:var(--mh-accent,#6d64c8);color:#fff;font:inherit;font-size:14px;cursor:pointer}
.search-tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px}
.search-tabs button{padding:7px 12px;border:1px solid var(--mh-line,#e4e2f0);border-radius:999px;background:#fff;color:var(--mh-muted,#85889b);font:inherit;font-size:12px;cursor:pointer}
.search-tabs button.active{border-color:#dfe5f4;background:#eaf0ff;color:#405cc1}
.hint,.summary,.empty{color:var(--mh-muted,#85889b);font-size:13px}
.hint.error{color:var(--mh-error-fg,#b33c4a)}
.summary{margin:4px 0 14px}
.panel{background:#fff;border:1px solid var(--mh-line,#ececf3);border-radius:14px;padding:18px 20px;margin-bottom:14px}
.panel header{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}
.panel h2{font-size:15px;margin:0}
.panel header span{font-size:11px;color:var(--mh-muted,#85889b)}
.panel ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.panel a{display:block;padding:10px 12px;border:1px solid #f0eff6;border-radius:10px;text-decoration:none;color:inherit}
.panel a:hover{border-color:var(--mh-accent,#6d64c8);background:#fbfbff}
.panel strong{display:block;font-size:14px}
.panel small{display:block;margin-top:4px;color:var(--mh-muted,#85889b);font-size:12px;line-height:1.6}
@media(max-width:560px){
  .search-page{padding:24px 16px 56px}
  .search-form{flex-direction:column}
  .search-form button{width:100%}
}
</style>