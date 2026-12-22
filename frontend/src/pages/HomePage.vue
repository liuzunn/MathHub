<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { siComsol, siJetbrains, siLatex, siOrigin, siPosit, siPython, siWolframmathematica, siZotero } from 'simple-icons'
import ToolIcon from '../components/icons/ToolIcon.vue'
import ContentMark from '../components/ContentMark.vue'
import { pageItems, pageQuery } from '../api/pagination'

type HomeMe = { displayName: string; roles: string[] }
const router = useRouter()
const me = ref<HomeMe | null>(null)
const userRole = computed(() => me.value?.roles?.includes('admin') ? 'admin' : me.value?.roles?.includes('teacher') ? 'teacher' : 'student')
const workspacePath = computed(() => userRole.value === 'teacher' ? '/teacher' : userRole.value === 'admin' ? '/admin' : '/student')
const aiPath = computed(() => me.value ? (userRole.value === 'student' ? '/student/assistant' : workspacePath.value) : '/login?redirect=/student/assistant')
const aiLabel = computed(() => me.value ? (userRole.value === 'student' ? '进入 AI 助手' : '进入工作台') : '登录后开始提问')
const headerCta = computed(() => me.value ? '进入工作台' : '登录')
onMounted(async () => {
  try {
    const response = await fetch('/api/v1/me', { credentials: 'include' })
    if (response.ok) me.value = await response.json() as HomeMe
  } catch {
    me.value = null
  }
})

function markFor(name: string) {
  const cleaned = name.replace(/[“”"'（）()·、\s]/g, '')
  const ascii = cleaned.match(/^[A-Za-z0-9]+/)
  if (ascii) return ascii[0].slice(0, 2).toUpperCase()
  return cleaned.slice(0, 2)
}

const query = ref('')
const activeCategory = ref('全部')
const pauseTools = ref(false)
const prefersReducedMotion = ref(false)
let motionPreference: MediaQueryList | undefined
function syncMotionPreference(event: MediaQueryListEvent) {
  prefersReducedMotion.value = event.matches
}
onMounted(() => {
  motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)')
  prefersReducedMotion.value = motionPreference.matches
  motionPreference.addEventListener('change', syncMotionPreference)
})
onBeforeUnmount(() => motionPreference?.removeEventListener('change', syncMotionPreference))

function submitSearch() {
  const value = query.value.trim()
  if (value) void router.push({ path: '/search', query: { q: value } })
}

const categories = ['全部', '建模软件', '编程计算', '数据分析', '科研效率']
const tools = [
  { name: 'Python', type: '编程计算', tag: '数据与算法', icon: siPython, url: 'https://www.python.org' },
  { name: 'Origin', type: '数据分析', tag: '科研绘图', icon: siOrigin, url: 'https://www.originlab.com' },
  { name: 'COMSOL', type: '建模软件', tag: '多物理场仿真', icon: siComsol, url: 'https://www.comsol.com' },
  { name: 'Zotero', type: '科研效率', tag: '文献管理', icon: siZotero, url: 'https://www.zotero.org' },
  { name: 'LaTeX', type: '科研效率', tag: '论文排版', icon: siLatex, url: 'https://www.latex-project.org' },
  { name: 'Mathematica', type: '建模软件', tag: '符号与数值计算', icon: siWolframmathematica, url: 'https://www.wolfram.com/mathematica/' },
  { name: 'JetBrains', type: '编程计算', tag: '开发工具', icon: siJetbrains, url: 'https://www.jetbrains.com' },
  { name: 'Posit', type: '数据分析', tag: 'R 与数据科学', icon: siPosit, url: 'https://posit.co' },
]
const visibleTools = computed(() => tools.filter((tool) => {
  const categoryMatches = activeCategory.value === '全部' || tool.type === activeCategory.value
  const queryMatches = `${tool.name} ${tool.tag}`.toLowerCase().includes(query.value.trim().toLowerCase())
  return categoryMatches && queryMatches
}))
const canLoopTools = computed(() => !query.value.trim() && activeCategory.value === '全部')
const canAnimateTools = computed(() => canLoopTools.value && !prefersReducedMotion.value)
function handleHeroMove(event: PointerEvent) {
  if (event.pointerType !== 'mouse' || prefersReducedMotion.value) return
  const section = event.currentTarget as HTMLElement
  const bounds = section.getBoundingClientRect()
  section.style.setProperty('--pointer-x', `${((event.clientX - bounds.left) / bounds.width) * 100}%`)
  section.style.setProperty('--pointer-y', `${((event.clientY - bounds.top) / bounds.height) * 100}%`)
  section.style.setProperty('--parallax-x', `${((event.clientX - bounds.left) / bounds.width - 0.5) * -14}px`)
  section.style.setProperty('--parallax-y', `${((event.clientY - bounds.top) / bounds.height - 0.5) * -9}px`)
}
function resetHeroPosition(event: PointerEvent) {
  const section = event.currentTarget as HTMLElement
  section.style.setProperty('--pointer-x', '58%')
  section.style.setProperty('--pointer-y', '42%')
  section.style.setProperty('--parallax-x', '0px')
  section.style.setProperty('--parallax-y', '0px')
}

type CourseCard = { title: string; detail: string; meta: string; mark: string; color: string; label: string }
const sampleCourses: CourseCard[] = [
  { title: '数学建模方法与实践', detail: '从问题分析到模型求解，建立完整建模思维。', meta: '示例卡片', mark: '建', color: 'lavender', label: '课程样例' },
  { title: '优化模型与算法', detail: '掌握规划模型、启发式算法与求解器使用。', meta: '示例卡片', mark: '优', color: 'mint', label: '课程样例' },
  { title: '数据分析与可视化', detail: '用数据讲清问题，让结果更直观、更可信。', meta: '示例卡片', mark: '数', color: 'peach', label: '课程样例' },
]
const courses = ref<CourseCard[]>(sampleCourses)
const visibleCourses = computed(() => courses.value.filter((course) =>
  (course.title + ' ' + course.detail).toLowerCase().includes(query.value.trim().toLowerCase()),
))

type CompetitionCard = { name: string; label: string; description: string; mark: string; url?: string }
const competitions = ref<CompetitionCard[]>([
  { name: '全国大学生数学建模竞赛', label: '中国工业与应用数学学会', description: '面向高校学生的年度数学建模赛事', mark: '全国', url: 'https://www.mcm.edu.cn/' },
  { name: '美国大学生数学建模竞赛', label: 'COMAP', description: '培养跨学科问题分析与英文写作能力', mark: '美国', url: 'https://www.comap.com/contests/mcm-icm' },
])
type LatestResource = { id: number; courseId: number; courseTitle: string; title: string; mimeType: string | null; createdAt: string }
const latestResources = ref<LatestResource[]>([])
function resourceType(mime: string | null) {
  if (!mime) return '文件'
  if (mime === 'application/pdf') return 'PDF'
  if (mime.includes('wordprocessingml')) return 'Word'
  if (mime.includes('presentationml')) return 'PowerPoint'
  return mime.split('/').pop()?.toUpperCase() ?? '文件'
}
function resourceDate(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString('zh-CN')
}

onMounted(async () => {
  try {
    const coursesResponse = await fetch('/api/v1/courses?' + pageQuery(0, 3), { credentials: 'include' })
    if (coursesResponse.ok) {
      const items = pageItems(await coursesResponse.json() as Array<{ code: string; title: string; description?: string }> | { items: Array<{ code: string; title: string; description?: string }> })
      if (items.length) {
        const palette = ['lavender', 'mint', 'peach']
        courses.value = items.slice(0, 3).map((item, index) => ({
          title: item.title,
          detail: item.description || '课程编码 ' + item.code,
          meta: item.code,
          mark: item.code.slice(0, 2).toUpperCase(),
          color: palette[index % palette.length],
          label: '我的课程',
        }))
      }
    }
  } catch {
    // keep sample cards when the request fails or the visitor is signed out
  }
  try {
    const response = await fetch('/api/v1/competitions')
    if (response.ok) {
      const items = await response.json() as Array<{ slug: string; name: string; organizer?: string; summary?: string; officialUrl?: string }>
      if (items.length) {
        const priority = ['cmcm', 'mcm-icm', 'mathorcup', 'dbss-mcm', 'apmcm', 'tzmcm', 'wuyi-mcm', 'huawei-mcm', 'huashu-mcm', 'shenzhen-mcm']
        const ordered = [...items].sort((left, right) => {
          const leftIndex = priority.indexOf(left.slug)
          const rightIndex = priority.indexOf(right.slug)
          return (leftIndex < 0 ? priority.length : leftIndex) - (rightIndex < 0 ? priority.length : rightIndex)
        })
        competitions.value = ordered.slice(0, 8).map((item) => ({
          name: item.name,
          label: item.organizer || '赛事',
          description: item.summary || '',
          mark: markFor(item.name),
          url: item.officialUrl || undefined,
        }))
      }
    }
  } catch {
    // keep the static fallback cards when the API is unavailable
  }
  try {
    const response = await fetch('/api/v1/resources/latest?limit=5', { credentials: 'include' })
    if (response.ok) latestResources.value = await response.json() as LatestResource[]
  } catch {
    latestResources.value = []
  }
})
const visibleCompetitions = computed(() => competitions.value.filter((item) =>
  `${item.name} ${item.label} ${item.description}`.toLowerCase().includes(query.value.trim().toLowerCase()),
))
</script>

<template>
  <div class="page-shell">
    <header class="topbar">
      <a class="brand" href="#top" aria-label="MathHub 首页">
        <span class="brand-mark">M<span>.</span></span>
        <span>MathHub</span>
      </a>
      <nav class="main-nav" aria-label="主导航">
        <RouterLink to="/courses">课程</RouterLink><RouterLink to="/competitions">竞赛</RouterLink><RouterLink to="/tools">工具</RouterLink><RouterLink to="/graph">知识图谱</RouterLink>
      </nav>
      <div class="header-actions"><RouterLink class="assistant-link" :to="aiPath"><span>✳</span> AI 助手</RouterLink><RouterLink class="login-button" :to="me ? workspacePath : '/login'">{{ headerCta }}</RouterLink></div>
    </header>

    <main id="top">
      <section class="hero" @pointermove="handleHeroMove" @pointerleave="resetHeroPosition">
        <div class="hero-copy">
          <div class="eyebrow"><span class="eyebrow-dot"></span> 数学建模 · 科研学习 · 竞赛实践</div>
          <h1>让知识流动，<br /><span>让建模更有力量。</span></h1>
          <p>从数学建模到人工智能，从理论学习到竞赛实践，<br class="desktop-break" />构建你的智能科研学习空间。</p>
          <form class="search-box" @submit.prevent="submitSearch">
            <span class="search-icon">⌕</span><input v-model="query" aria-label="搜索课程、工具与竞赛" placeholder="搜索课程、工具或竞赛..." /><kbd>↵</kbd>
          </form>
          <div class="hero-links"><a href="#courses">探索课程 <span>↗</span></a><a href="#competitions">了解竞赛 <span>↗</span></a></div>
        </div>
        <div class="hero-art" aria-hidden="true">
          <div class="orbit orbit-one"></div><div class="orbit orbit-two"></div>
          <div class="math-card card-back"><span>∫</span><small>积分与变化</small></div>
          <div class="math-card card-front"><div class="card-label">MODEL / 01</div><div class="graph"><i></i><i></i><i></i><i></i><i></i><b></b></div><strong>从数据中<br />发现规律</strong><small>Observe · Model · Solve</small></div>
          <div class="floating-note note-top"><span>↗</span> 问题拆解</div><div class="floating-note note-bottom"><span>✳</span> 灵感连接中</div>
          <span class="formula formula-a">f(x) = ax² + bx + c</span><span class="formula formula-b">∇ · F = 0</span>
        </div>
      </section>

      <section id="tools" class="section tools-section">
        <div class="section-heading"><div><div class="section-kicker">YOUR TOOLBOX</div><h2>科研工具，一站连接</h2><p>使用准确的品牌标识，并从卡片直达软件官方站点。</p></div><button class="marquee-toggle" type="button" :aria-pressed="pauseTools" :disabled="!canAnimateTools" @click="pauseTools = !pauseTools">{{ !canAnimateTools ? '静态浏览' : pauseTools ? '继续滚动' : '暂停滚动' }}</button></div>
        <div class="category-row" aria-label="科研工具分类"><button v-for="category in categories" :key="category" type="button" :aria-pressed="activeCategory === category" :class="{ active: activeCategory === category }" @click="activeCategory = category">{{ category }}</button></div>
        <div class="tool-viewport" :class="{ manual: !canLoopTools || prefersReducedMotion }">
          <div class="tool-track" :class="{ paused: pauseTools || !canAnimateTools, static: !canLoopTools }">
            <div class="tool-group">
              <a v-for="tool in visibleTools" :key="tool.name" class="tool-card" :href="tool.url" target="_blank" rel="noopener noreferrer" :aria-label="`${tool.name} 官方网站（新窗口）`"><div class="tool-top"><ToolIcon :icon="tool.icon" :label="`${tool.name} 品牌图标`" /><span class="external" aria-hidden="true">↗</span></div><h3>{{ tool.name }}</h3><div class="tool-bottom"><span>{{ tool.tag }}</span><span class="arrow">官方站点</span></div></a>
            </div>
            <div v-if="canAnimateTools" class="tool-group" aria-hidden="true">
              <a v-for="tool in visibleTools" :key="`duplicate-${tool.name}`" class="tool-card" :href="tool.url" tabindex="-1" aria-hidden="true"><div class="tool-top"><ToolIcon :icon="tool.icon" :label="tool.name" decorative /><span class="external">↗</span></div><h3>{{ tool.name }}</h3><div class="tool-bottom"><span>{{ tool.tag }}</span><span class="arrow">官方站点</span></div></a>
            </div>
          </div>
          <div v-if="visibleTools.length === 0" class="empty-tools">没有匹配的工具，试试其他关键词。</div>
        </div>
      </section>

      <section id="courses" class="section course-section">
        <div class="section-heading"><div><div class="section-kicker">LEARN BY DOING</div><h2>从课程开始，逐步建立模型直觉</h2><p>以下为当前账号可访问的课程；未登录或暂无课程时展示示例卡片。</p></div><RouterLink class="text-link" to="/courses">打开课程目录 ↗</RouterLink></div>
        <div v-if="visibleCourses.length" class="course-grid"><article v-for="course in visibleCourses" :key="course.title" class="course-card"><div class="course-art" :class="course.color"><ContentMark class="course-mark" kind="course" :label="course.mark" /><span class="course-orbit"></span></div><div class="course-info"><span class="course-label">{{ course.label }}</span><h3>{{ course.title }}</h3><p>{{ course.detail }}</p><div class="course-meta">{{ course.meta }}</div></div></article></div><div v-else class="search-empty">没有匹配的课程。</div>
      </section>

      <section v-if="latestResources.length" id="latest" class="section latest-section">
        <div class="section-heading"><div><div class="section-kicker">JUST PUBLISHED</div><h2>最新资料</h2><p>来自当前账号可读课程的最新已发布资料。</p></div><RouterLink class="text-link" to="/courses">浏览全部课程 ↗</RouterLink></div>
        <div class="latest-grid">
          <RouterLink v-for="item in latestResources" :key="item.id" class="latest-card" :to="'/courses/' + item.courseId">
            <span class="latest-type">{{ resourceType(item.mimeType) }}</span>
            <strong>{{ item.title }}</strong>
            <small>{{ item.courseTitle }}<template v-if="item.createdAt"> · {{ resourceDate(item.createdAt) }}</template></small>
            <span class="latest-arrow" aria-hidden="true">查看课程 →</span>
          </RouterLink>
        </div>
      </section>

      <section id="competitions" class="section competition-section"><div class="section-heading"><div><div class="section-kicker">MAKE IT COUNT</div><h2>把知识带到赛场</h2><p>以下为平台已发布的赛事，完整名单与官网链接见竞赛中心。</p></div><RouterLink class="text-link" to="/competitions">打开竞赛目录 ↗</RouterLink></div><div v-if="visibleCompetitions.length" class="competition-grid"><article v-for="item in visibleCompetitions" :key="item.name" class="competition-card"><ContentMark class="competition-mark" kind="competition" :label="item.mark" /><div><span class="course-label">{{ item.label }}</span><h3>{{ item.name }}</h3><p>{{ item.description }}</p><a v-if="item.url" class="competition-link" :href="item.url" target="_blank" rel="noopener noreferrer">访问官网 ↗</a></div></article></div><div v-else class="search-empty">没有匹配的竞赛。</div></section>

      <section id="knowledge" class="section knowledge-section"><div class="section-heading"><div><div class="section-kicker">CONNECTED KNOWLEDGE</div><h2>知识之间，也有路径</h2><p>图谱页已接入课程知识节点与关系，可按课程查看真实数据；此处为结构示意。</p></div><div class="tool-heading-actions"><RouterLink class="text-link" to="/graph">打开知识图谱 ↗</RouterLink><span class="preview-label">关系示意 · 样例</span></div></div><div class="knowledge-preview"><div class="knowledge-node node-concept"><span>知识点</span><strong>线性规划</strong></div><span class="knowledge-edge"><i></i><small>常用方法</small></span><div class="knowledge-node node-method"><span>算法</span><strong>单纯形法</strong></div><span class="knowledge-edge"><i></i><small>可使用</small></span><div class="knowledge-node node-tool"><span>工具</span><strong>LINGO</strong></div></div></section>

      <section id="assistant" class="assistant-banner"><div class="assistant-spark" aria-hidden="true">✳</div><div><span>AI WORKSPACE</span><h2>AI 学习工作空间</h2><p>基于已发布课程资料回答，回答标注引用出处，支持会话记录与反馈；学生登录后即可提问。</p></div><RouterLink class="assistant-cta" :to="aiPath">{{ aiLabel }} ↗</RouterLink></section>
    </main>
    <footer><a class="brand footer-brand" href="#top"><span class="brand-mark">M<span>.</span></span><span>MathHub</span></a><span>让每一次建模探索，都有迹可循。</span><span>© 2026 MathHub</span></footer>
  </div>
</template>
<style scoped>
.latest-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:18px}
.latest-card{display:flex;flex-direction:column;gap:9px;min-height:132px;padding:16px 17px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-md,14px);background:var(--mh-surface,#fff);color:var(--mh-ink,#17213d);text-decoration:none;box-shadow:0 1px 2px rgb(20 32 64 / 4%);transition:border-color var(--mh-motion-fast,180ms),box-shadow var(--mh-motion-fast,180ms),transform var(--mh-motion-fast,180ms)}
.latest-card:hover{border-color:var(--mh-accent,#6d64c8);box-shadow:0 12px 26px rgb(26 42 87 / 10%);transform:translateY(-2px)}
.latest-type{align-self:flex-start;padding:3px 8px;border-radius:6px;background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);font-size:10px;font-weight:700;letter-spacing:.08em}
.latest-card strong{display:-webkit-box;overflow:hidden;-webkit-box-orient:vertical;-webkit-line-clamp:2;font-size:15px;line-height:1.45;color:var(--mh-ink,#17213d)}
.latest-card small{display:block;margin-top:auto;color:var(--mh-muted,#78839e);font-size:11px;line-height:1.5}
.latest-arrow{font-size:12px;font-weight:600;color:var(--mh-accent,#6d64c8)}
@media(max-width:640px){.latest-grid{grid-template-columns:1fr;gap:10px}.latest-card{min-height:0}}
</style>
