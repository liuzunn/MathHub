<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'
import PaginationBar from '../components/PaginationBar.vue'
import ResourcePreviewDialog from '../components/ResourcePreviewDialog.vue'
import { isPreviewable, type PreviewTarget } from '../components/resourcePreview'
import { usePagination, type PageEnvelope } from '../composables/usePagination'
import { pageItems, pageQuery } from '../api/pagination'

type Competition = {
  slug: string
  name: string
  organizer: string | null
  summary: string | null
  officialUrl: string | null
}
type CompetitionItem = {
  id: number
  itemType: string
  title: string
  year: number | null
  resourceId: number | null
  resourceTitle: string | null
  mimeType: string | null
}

const route = useRoute()
const competition = ref<Competition | null>(null)
const allItems = ref<CompetitionItem[]>([])
const loading = ref(true)
const missing = ref(false)
const error = ref('')

const selectedYear = ref<number | null>(null)
const selectedType = ref('')
const previewTarget = ref<PreviewTarget | null>(null)

const typeLabels: Record<string, string> = { problem: '赛题', paper: '优秀论文', dataset: '数据集' }
const availableYears = computed(() => {
  const years = new Set<number>()
  for (const item of allItems.value) if (item.year) years.add(item.year)
  return [...years].sort((left, right) => right - left)
})
const availableTypes = computed(() => {
  const types = new Set<string>()
  for (const item of allItems.value) types.add(item.itemType)
  return [...types]
})
const {
  items,
  total,
  page,
  size,
  loading: itemsLoading,
  error: itemsError,
  load: loadItemPage,
  goTo: goToItemPage,
  reset: resetItems,
  dispose: disposeItems,
} = usePagination<CompetitionItem>(async ({ page: target, size: pageSize, signal }) => {
  const params = new URLSearchParams({ page: String(target), size: String(pageSize) })
  if (selectedYear.value !== null) params.set('year', String(selectedYear.value))
  if (selectedType.value) params.set('type', selectedType.value)
  const response = await fetch(
    '/api/v1/competitions/' + encodeURIComponent(String(route.params.slug)) + '/items?' + params,
    { credentials: 'include', signal },
  )
  if (response.status === 404) throw new Error('赛事不存在或已下线。')
  if (!response.ok) throw new Error('赛题与论文条目加载失败。')
  return await response.json() as PageEnvelope<CompetitionItem>
}, { size: 10 })

function typeLabel(value: string) {
  return typeLabels[value] ?? value
}

async function load() {
  loading.value = true
  error.value = ''
  missing.value = false
  competition.value = null
  allItems.value = []
  resetItems()
  selectedYear.value = null
  selectedType.value = ''
  try {
    const slug = encodeURIComponent(String(route.params.slug))
    const response = await fetch('/api/v1/competitions/' + slug, { credentials: 'include' })
    if (response.status === 404) {
      missing.value = true
      return
    }
    if (!response.ok) throw new Error('赛事信息加载失败，请稍后重试。')
    competition.value = await response.json() as Competition
    await Promise.all([loadAllItems(), loadItemPage(0)])
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '赛事信息加载失败。'
  } finally {
    loading.value = false
  }
}

async function loadAllItems() {
  try {
    const response = await fetch(
      '/api/v1/competitions/' + encodeURIComponent(String(route.params.slug)) + '/items?' + pageQuery(0, 100),
      { credentials: 'include' },
    )
    if (!response.ok) {
      allItems.value = []
      return
    }
    allItems.value = pageItems(await response.json() as CompetitionItem[] | { items: CompetitionItem[] })
  } catch {
    allItems.value = []
  }
}

function changeItemPage(target: number) {
  void goToItemPage(target)
}

function preview(item: CompetitionItem) {
  if (!item.resourceId) return
  previewTarget.value = { id: item.resourceId, title: item.resourceTitle || item.title, mimeType: item.mimeType }
}

function resetFilters() {
  selectedYear.value = null
  selectedType.value = ''
}

watch([selectedYear, selectedType], () => {
  void loadItemPage(0)
})

onBeforeUnmount(disposeItems)

watch(() => route.params.slug, load, { immediate: true })
</script>

<template>
  <div class="detail-shell">
    <AppHeader />
    <main class="detail-page">
      <nav class="crumbs" aria-label="面包屑">
        <RouterLink to="/competitions">← 竞赛目录</RouterLink>
      </nav>

      <p v-if="loading" class="state" role="status">正在加载赛事信息…</p>

      <section v-else-if="missing" class="state-card">
        <span class="kicker">NOT FOUND</span>
        <h1>赛事不存在</h1>
        <p>该赛事可能已下线，或链接地址有误。你可以返回竞赛目录，查看当前已发布的赛事。</p>
        <div class="state-actions">
          <RouterLink class="primary" to="/competitions">返回竞赛目录</RouterLink>
          <RouterLink class="ghost" to="/">回到首页</RouterLink>
        </div>
      </section>

      <section v-else-if="error" class="state-card">
        <h1>赛事信息加载失败</h1>
        <p>{{ error }}</p>
        <div class="state-actions">
          <button class="primary" type="button" @click="load">重试</button>
          <RouterLink class="ghost" to="/competitions">返回竞赛目录</RouterLink>
        </div>
      </section>

      <template v-else-if="competition">
        <header class="detail-hero">
          <div class="detail-copy">
            <span class="kicker">COMPETITION</span>
            <h1>{{ competition.name }}</h1>
            <p class="organizer">主办方：{{ competition.organizer || '暂未提供' }}</p>
          </div>
          <div class="hero-badge" aria-hidden="true">{{ competition.name.slice(0, 1) }}</div>
        </header>

        <section class="panel">
          <h2>赛事简介</h2>
          <p>{{ competition.summary || '主办方暂未提供赛事简介。' }}</p>
        </section>

        <section class="panel catalogue" aria-labelledby="catalogue-title">
          <header class="catalogue-head">
            <div>
              <h2 id="catalogue-title">赛题与论文</h2>
              <p class="catalogue-sub">按年份与类型筛选；带附件的条目可在平台内预览或下载。</p>
            </div>
            <span class="catalogue-count">共 {{ total }} 条</span>
          </header>

          <div v-if="allItems.length" class="filters">
            <div class="filter-row" role="group" aria-label="按年份筛选">
              <span class="filter-label">年份</span>
              <button type="button" class="filter-chip" :class="{ active: selectedYear === null }" @click="selectedYear = null">全部</button>
              <button
                v-for="year in availableYears"
                :key="year"
                type="button"
                class="filter-chip"
                :class="{ active: selectedYear === year }"
                @click="selectedYear = year"
              >{{ year }}</button>
            </div>
            <div class="filter-row" role="group" aria-label="按类型筛选">
              <span class="filter-label">类型</span>
              <button type="button" class="filter-chip" :class="{ active: !selectedType }" @click="selectedType = ''">全部</button>
              <button
                v-for="type in availableTypes"
                :key="type"
                type="button"
                class="filter-chip"
                :class="{ active: selectedType === type }"
                @click="selectedType = type"
              >{{ typeLabel(type) }}</button>
            </div>
          </div>

          <p v-if="itemsLoading" class="muted" role="status">正在加载赛题与论文条目…</p>
          <p v-else-if="itemsError" class="inline-error" role="alert">
            {{ itemsError }}
            <button type="button" @click="loadItemPage(0)">重试</button>
          </p>
          <p v-else-if="!items.length" class="empty">
            <template v-if="allItems.length">
              当前筛选条件下没有条目。
              <button type="button" class="inline-reset" @click="resetFilters">清除筛选</button>
            </template>
            <template v-else>该赛事暂未收录赛题或论文条目。</template>
          </p>
          <ul v-else class="catalogue-list">
            <li v-for="item in items" :key="item.id" class="catalogue-item">
              <span class="year-badge">{{ item.year || '—' }}</span>
              <div class="catalogue-main">
                <strong>{{ item.title }}</strong>
                <small>
                  {{ typeLabel(item.itemType) }}
                  <template v-if="item.resourceTitle"> · 附件：{{ item.resourceTitle }}</template>
                  <template v-else> · 目录条目，暂无附件</template>
                </small>
              </div>
              <div class="catalogue-actions">
                <button
                  v-if="item.resourceId && isPreviewable(item.mimeType)"
                  type="button"
                  class="link-action"
                  @click="preview(item)"
                >预览</button>
                <a v-if="item.resourceId" :href="'/api/v1/resources/' + item.resourceId + '/download'">下载</a>
                <span v-else class="pending">待上传</span>
              </div>
            </li>
          </ul>
          <PaginationBar
            v-if="!itemsLoading && !itemsError && total > 0"
            :total="total"
            :page="page"
            :size="size"
            @change="changeItemPage"
          />
        </section>

        <section class="panel official">
          <div>
            <h2>官方网站</h2>
            <p>赛事通知、报名信息与赛题资料以官方网站为准。</p>
          </div>
          <a v-if="competition.officialUrl" class="primary" :href="competition.officialUrl" target="_blank" rel="noopener noreferrer">访问官方网站 ↗</a>
          <span v-else class="hint">暂未提供官方网站。</span>
        </section>
      </template>
    </main>
    <ResourcePreviewDialog :resource="previewTarget" @close="previewTarget = null" />
  </div>
</template>

<style scoped>
.detail-shell{min-height:100vh;background:var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.detail-page{max-width:900px;margin:0 auto;padding:28px 24px 72px}
.crumbs{display:flex;gap:8px;margin-bottom:16px;font-size:var(--mh-text-sm,12px)}
.crumbs a{color:var(--mh-accent,#6d64c8);text-decoration:none}
.crumbs a:hover{text-decoration:underline}
.state{padding:32px 0;color:var(--mh-muted,#85889b);font-size:13px}
.state-card{padding:36px 28px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px);text-align:center}
.state-card h1{margin:10px 0 8px;font-size:24px}
.state-card p{margin:0 auto 20px;max-width:460px;color:var(--mh-muted,#85889b);font-size:13px;line-height:1.75}
.state-actions{display:flex;flex-wrap:wrap;gap:10px;justify-content:center}
.primary{display:inline-flex;align-items:center;justify-content:center;padding:10px 16px;border:0;border-radius:9px;background:var(--mh-accent,#6d64c8);color:#fff;text-decoration:none;font-size:13px;cursor:pointer}
.primary:hover{background:var(--mh-accent-ink,#5e56bb)}
.primary:focus-visible{outline:none;box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 24%))}
.ghost{display:inline-flex;align-items:center;padding:10px 16px;border:1px solid var(--mh-line,#e4e2f0);border-radius:9px;background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);text-decoration:none;font-size:13px}
.ghost:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.detail-hero{display:flex;justify-content:space-between;align-items:center;gap:24px;padding:26px;background:linear-gradient(135deg,var(--mh-surface-tint,#f3f1ff),var(--mh-surface,#fff) 64%);border:1px solid var(--mh-line,#e9e7f2);border-radius:var(--mh-radius-md,14px)}
.kicker{font-size:10px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
.detail-hero h1{margin:8px 0;font-size:clamp(24px,3.4vw,34px);line-height:1.25}
.organizer{margin:0;color:var(--mh-ink-soft,#55566a);font-size:13px}
.hero-badge{display:grid;place-items:center;width:72px;height:72px;border-radius:20px;background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);font-size:30px;font-weight:700;flex-shrink:0}
.panel{margin-top:18px;padding:20px 22px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px)}
.panel h2{margin:0 0 10px;font-size:16px}
.panel p{margin:0;color:var(--mh-ink-soft,#55566a);font-size:13px;line-height:1.85}
.catalogue-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}
.catalogue-head h2{margin:0}
.catalogue-sub{margin:4px 0 0!important;color:var(--mh-muted,#85889b)!important;font-size:12px!important}
.catalogue-count{flex-shrink:0;font-size:12px;color:var(--mh-muted,#85889b)}
.filters{display:grid;gap:10px;margin:16px 0 8px;padding:12px 14px;background:var(--mh-fog,#f8f9fc);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-sm,10px)}
.filter-row{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.filter-label{font-size:11px;color:var(--mh-muted,#85889b);min-width:28px}
.filter-chip{padding:5px 11px;border:1px solid var(--mh-line,#e4e4ed);border-radius:var(--mh-radius-pill,999px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);font:inherit;font-size:12px;cursor:pointer}
.filter-chip:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.filter-chip.active{border-color:#c9c2f2;background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb)}
.catalogue-list{list-style:none;margin:8px 0 0;padding:0}
.catalogue-item{display:flex;align-items:center;gap:14px;padding:12px 0;border-top:1px solid #f1f0f7}
.catalogue-item:first-child{border-top:0}
.year-badge{flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;min-width:46px;padding:4px 8px;border-radius:6px;background:var(--mh-fog,#f1f3f9);color:var(--mh-ink-soft,#55566a);font-size:11px;letter-spacing:.04em}
.catalogue-main{min-width:0;flex:1}
.catalogue-main strong{display:block;font-size:13px;color:var(--mh-ink,#202238);line-height:1.5;word-break:break-word}
.catalogue-main small{display:block;margin-top:4px;color:var(--mh-muted,#85889b);font-size:11px}
.catalogue-actions{display:flex;align-items:center;gap:10px;flex-shrink:0}
.catalogue-actions a,.link-action{color:var(--mh-accent,#6d64c8);font-size:12px;text-decoration:none;background:none;border:0;padding:0;cursor:pointer;font-family:inherit}
.catalogue-actions a:hover,.link-action:hover{text-decoration:underline}
.pending{font-size:11px;color:var(--mh-muted,#9a9aac)}
.muted{color:var(--mh-muted,#85889b);font-size:13px}
.empty{margin:10px 0 0;padding:14px;border:1px dashed var(--mh-line,#e3e1ee);border-radius:var(--mh-radius-xs,8px);color:var(--mh-muted,#85889b);font-size:13px}
.inline-error{display:flex;align-items:center;gap:10px;color:var(--mh-error-fg,#b33c4a);font-size:13px}
.inline-error button,.inline-reset{border:0;background:transparent;color:var(--mh-accent,#6d64c8);font-size:13px;cursor:pointer;padding:0;font-family:inherit}
.official{display:flex;justify-content:space-between;align-items:center;gap:20px}
.official p{color:var(--mh-muted,#85889b);font-size:12px;margin-top:4px}
.hint{font-size:12px;color:var(--mh-muted,#85889b)}
@media(max-width:640px){
  .detail-page{padding:20px 16px 56px}
  .detail-hero{padding:20px}
  .hero-badge{display:none}
  .official{flex-direction:column;align-items:flex-start}
  .state-card{padding:28px 20px}
  .catalogue-head{flex-direction:column;gap:6px}
  .catalogue-item{flex-wrap:wrap;gap:10px}
  .catalogue-actions{width:100%;padding-left:60px}
}
</style>
