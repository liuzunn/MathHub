<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import PaginationBar from '../components/PaginationBar.vue'
import { usePagination, type PageEnvelope } from '../composables/usePagination'

const route = useRoute()
const legacyItems = ref<Array<Record<string, unknown>>>([])
const loading = ref(false)
const error = ref('')
const filterQuery = ref('')
const courseStatus = ref('')
const toolCategory = ref('')
let filterTimer: ReturnType<typeof setTimeout> | undefined

const directoryTitles: Record<string, string> = {
  courses: '课程目录',
  competitions: '竞赛目录',
  tools: '科研工具',
}

function directoryKey() {
  return String(route.meta.directory)
}
function title() {
  return directoryTitles[directoryKey()] ?? '目录'
}
function detailLink(item: Record<string, unknown>) {
  if (directoryKey() === 'courses') return '/courses/' + String(item.id)
  return '/' + directoryKey() + '/' + String(item.slug)
}

const isCourses = computed(() => directoryKey() === 'courses')
const toolCategories = computed(() => {
  const values = new Set<string>()
  for (const item of legacyItems.value) {
    const category = String(item.category ?? '').trim()
    if (category) values.add(category)
  }
  return [...values]
})
const visibleLegacyItems = computed(() => {
  const query = filterQuery.value.trim().toLowerCase()
  return legacyItems.value.filter((item) => {
    if (directoryKey() === 'tools' && toolCategory.value && String(item.category ?? '') !== toolCategory.value) return false
    if (!query) return true
    return `${item.name ?? item.title ?? ''} ${item.organizer ?? ''} ${item.category ?? ''} ${item.summary ?? item.description ?? ''}`
      .toLowerCase().includes(query)
  })
})
const {
  items: courseItems,
  total: courseTotal,
  page: coursePage,
  size: courseSize,
  loading: courseLoading,
  error: courseError,
  load: loadCoursePage,
  goTo: goToCoursePage,
  reset: resetCourses,
  dispose: disposeCourses,
} = usePagination<Record<string, unknown>>(async ({ page, size, signal }) => {
  const params = new URLSearchParams({ page: String(page), size: String(size) })
  if (filterQuery.value.trim()) params.set('q', filterQuery.value.trim())
  if (courseStatus.value) params.set('status', courseStatus.value)
  const response = await fetch(`/api/v1/courses?${params}`, {
    credentials: 'include',
    signal,
  })
  if (response.status === 401) throw new Error('课程目录需要登录后查看。')
  if (!response.ok) throw new Error('目录暂时无法加载，请稍后重试。')
  return await response.json() as PageEnvelope<Record<string, unknown>>
}, { size: 10 })

const items = computed(() => isCourses.value ? courseItems.value : visibleLegacyItems.value)
const busy = computed(() => isCourses.value ? courseLoading.value : loading.value)
const currentError = computed(() => isCourses.value ? courseError.value : error.value)

async function load() {
  if (isCourses.value) {
    await loadCoursePage(0)
    return
  }
  loading.value = true
  error.value = ''
  legacyItems.value = []
  try {
    const endpoint = directoryKey()
    const response = await fetch('/api/v1/' + endpoint, { credentials: 'include' })
    if (response.status === 401) throw new Error('课程目录需要登录后查看。')
    if (!response.ok) throw new Error('目录暂时无法加载，请稍后重试。')
    legacyItems.value = await response.json() as Array<Record<string, unknown>>
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '目录加载失败。'
  } finally {
    loading.value = false
  }
}

function changeCoursePage(target: number) {
  void goToCoursePage(target)
}

watch([filterQuery, courseStatus, toolCategory], () => {
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => {
    if (isCourses.value) void loadCoursePage(0)
  }, 250)
})

onMounted(load)
onBeforeUnmount(() => {
  clearTimeout(filterTimer)
  disposeCourses()
})
watch(() => route.meta.directory, async () => {
  filterQuery.value = ''
  courseStatus.value = ''
  toolCategory.value = ''
  resetCourses()
  await load()
})
</script>

<template>
  <div class="directory-shell">
    <AppHeader />
    <main class="directory">
      <nav class="crumbs" aria-label="面包屑"><RouterLink to="/">← MathHub 首页</RouterLink></nav>
      <span class="section-kicker">EXPLORE MATHHUB</span>
      <h1>{{ title() }}</h1>
      <p class="intro">目录内容来自平台 API；课程仅显示当前账号可访问的课程。点击任意卡片查看详情。</p>

      <div class="directory-filters">
        <input v-model="filterQuery" type="search" :placeholder="'搜索' + title()" aria-label="搜索目录" />
        <select v-if="isCourses" v-model="courseStatus" aria-label="按课程状态筛选">
          <option value="">全部状态</option>
          <option value="published">已发布</option>
          <option value="draft">草稿</option>
        </select>
        <select v-if="directoryKey() === 'tools'" v-model="toolCategory" aria-label="按工具分类筛选">
          <option value="">全部分类</option>
          <option v-for="category in toolCategories" :key="category" :value="category">{{ category }}</option>
        </select>
        <span class="directory-count">共 {{ isCourses ? courseTotal : items.length }} 条</span>
      </div>

      <p v-if="busy" class="hint" role="status">正在加载…</p>
      <p v-else-if="currentError" class="error" role="status">
        <span>{{ currentError }}</span>
        <button type="button" @click="load">重试</button>
        <RouterLink v-if="route.meta.directory === 'courses'" to="/login">登录</RouterLink>
      </p>
      <p v-else-if="items.length === 0" class="empty">暂无已发布内容。</p>
      <template v-else>
        <div class="grid">
          <RouterLink v-for="item in items" :key="String(item.slug ?? item.id)" class="item" :to="detailLink(item)">
            <span class="item-meta">{{ item.category ?? item.organizer ?? item.code ?? 'MATHHUB' }}</span>
            <h2>{{ item.name ?? item.title }}</h2>
            <p>{{ item.summary ?? item.description ?? '简介待补充。' }}</p>
            <span class="item-more">查看详情 <span aria-hidden="true">→</span></span>
          </RouterLink>
        </div>
        <PaginationBar
          v-if="isCourses"
          :total="courseTotal"
          :page="coursePage"
          :size="courseSize"
          :disabled="busy"
          @change="changeCoursePage"
        />
      </template>
    </main>
  </div>
</template>

<style scoped>
.directory-shell{min-height:100vh;background:var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.directory{max-width:1100px;margin:0 auto;padding:32px 24px 72px}
.crumbs{display:flex;gap:8px;margin-bottom:22px;font-size:var(--mh-text-sm,12px)}
.crumbs a{color:var(--mh-accent,#6d64c8);text-decoration:none}
.crumbs a:hover{text-decoration:underline}
.section-kicker{font-size:11px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
.directory h1{font-size:clamp(28px,4vw,34px);margin:10px 0}
.intro{color:var(--mh-muted,#85889b);font-size:13px;line-height:1.7}
.hint{color:var(--mh-muted,#85889b);font-size:13px}
.empty{color:var(--mh-muted,#85889b);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px;margin-top:32px}
.item{display:flex;flex-direction:column;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ebebf2);border-radius:var(--mh-radius-md,14px);padding:22px;text-decoration:none;color:inherit;transition:border-color var(--mh-motion-fast,180ms) ease,box-shadow var(--mh-motion-fast,180ms) ease,transform var(--mh-motion-fast,180ms) ease}
.item:hover,.item:focus-visible{border-color:var(--mh-accent,#6d64c8);box-shadow:var(--mh-shadow-sm,0 10px 30px rgb(26 42 87 / 8%));transform:translateY(-2px);outline:none}
.item:focus-visible{box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 24%))}
.item-meta{color:var(--mh-accent-ink,#8178ca);font-size:11px;letter-spacing:.06em}
.item h2{margin:8px 0 0;font-size:18px;color:var(--mh-ink,#202238);word-break:break-word}
.item p{flex:1;margin:8px 0 16px;min-height:44px;color:var(--mh-muted,#85889b);font-size:13px;line-height:1.7}
.item-more{color:var(--mh-accent,#6d64c8);font-size:12px}
.error{display:flex;align-items:center;flex-wrap:wrap;gap:10px;color:var(--mh-error-fg,#a74650);font-size:13px}
.error button{border:0;background:transparent;color:var(--mh-accent,#6d64c8);font-size:13px;cursor:pointer;padding:0}
.error a{color:var(--mh-accent,#6d64c8);font-size:13px}
.directory-filters{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-top:18px}
.directory-filters input,.directory-filters select{height:38px;border:1px solid var(--mh-line,#e4e2f0);border-radius:9px;background:#fff;color:inherit;font:inherit;font-size:12px;padding:0 11px}
.directory-filters input{flex:1;min-width:180px}
.directory-filters input:focus,.directory-filters select:focus{outline:none;border-color:var(--mh-accent,#6d64c8);box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 18%))}
.directory-count{margin-left:auto;color:var(--mh-muted,#85889b);font-size:11px}
@media(max-width:560px){
  .directory{padding:28px 16px 56px}
  .back{margin-bottom:32px}
  .grid{margin-top:24px;grid-template-columns:1fr}
}
</style>
