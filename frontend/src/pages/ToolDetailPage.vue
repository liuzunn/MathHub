<script setup lang="ts">
import { ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'

type Tool = {
  slug: string
  name: string
  category: string | null
  summary: string | null
  officialUrl: string | null
  iconKey: string | null
}

const route = useRoute()
const tool = ref<Tool | null>(null)
const loading = ref(true)
const missing = ref(false)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  missing.value = false
  tool.value = null
  try {
    const slug = encodeURIComponent(String(route.params.slug))
    const response = await fetch('/api/v1/tools/' + slug, { credentials: 'include' })
    if (response.status === 404) {
      missing.value = true
      return
    }
    if (!response.ok) throw new Error('工具信息加载失败，请稍后重试。')
    tool.value = await response.json() as Tool
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '工具信息加载失败。'
  } finally {
    loading.value = false
  }
}

watch(() => route.params.slug, load, { immediate: true })
</script>

<template>
  <div class="detail-shell">
    <AppHeader />
    <main class="detail-page">
      <nav class="crumbs" aria-label="面包屑">
        <RouterLink to="/tools">← 科研工具</RouterLink>
      </nav>

      <p v-if="loading" class="state" role="status">正在加载工具信息…</p>

      <section v-else-if="missing" class="state-card">
        <span class="kicker">NOT FOUND</span>
        <h1>工具不存在</h1>
        <p>该工具可能已下架，或链接地址有误。你可以返回科研工具目录，查看当前收录的工具。</p>
        <div class="state-actions">
          <RouterLink class="primary" to="/tools">返回工具目录</RouterLink>
          <RouterLink class="ghost" to="/">回到首页</RouterLink>
        </div>
      </section>

      <section v-else-if="error" class="state-card">
        <h1>工具信息加载失败</h1>
        <p>{{ error }}</p>
        <div class="state-actions">
          <button class="primary" type="button" @click="load">重试</button>
          <RouterLink class="ghost" to="/tools">返回工具目录</RouterLink>
        </div>
      </section>

      <template v-else-if="tool">
        <header class="detail-hero">
          <div class="tool-mark" aria-hidden="true">{{ tool.name.slice(0, 1) }}</div>
          <div class="detail-copy">
            <span class="kicker">RESEARCH TOOL</span>
            <h1>{{ tool.name }}</h1>
            <span v-if="tool.category" class="category">{{ tool.category }}</span>
          </div>
        </header>

        <section class="panel">
          <h2>工具简介</h2>
          <p>{{ tool.summary || '暂未提供工具简介。' }}</p>
        </section>

        <section class="panel official">
          <div>
            <h2>官方网站</h2>
            <p>下载方式、版本说明与使用文档以官方网站为准。</p>
          </div>
          <a v-if="tool.officialUrl" class="primary" :href="tool.officialUrl" target="_blank" rel="noopener noreferrer">访问官方网站 ↗</a>
          <span v-else class="hint">暂未提供官方网站。</span>
        </section>
      </template>
    </main>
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
.detail-hero{display:flex;align-items:center;gap:22px;padding:26px;background:linear-gradient(135deg,var(--mh-surface-tint,#f3f1ff),var(--mh-surface,#fff) 64%);border:1px solid var(--mh-line,#e9e7f2);border-radius:var(--mh-radius-md,14px)}
.tool-mark{display:grid;place-items:center;width:72px;height:72px;border-radius:20px;background:var(--mh-accent,#6d64c8);color:#fff;font-size:30px;font-weight:700;flex-shrink:0}
.kicker{font-size:10px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
.detail-hero h1{margin:8px 0;font-size:clamp(24px,3.4vw,34px);line-height:1.25}
.category{display:inline-flex;padding:4px 10px;border-radius:var(--mh-radius-pill,999px);background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);font-size:11px}
.panel{margin-top:18px;padding:20px 22px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px)}
.panel h2{margin:0 0 10px;font-size:16px}
.panel p{margin:0;color:var(--mh-ink-soft,#55566a);font-size:13px;line-height:1.85}
.official{display:flex;justify-content:space-between;align-items:center;gap:20px}
.official p{color:var(--mh-muted,#85889b);font-size:12px;margin-top:4px}
.hint{font-size:12px;color:var(--mh-muted,#85889b)}
@media(max-width:640px){
  .detail-page{padding:20px 16px 56px}
  .detail-hero{padding:20px;gap:16px}
  .tool-mark{width:56px;height:56px;border-radius:16px;font-size:24px}
  .official{flex-direction:column;align-items:flex-start}
  .state-card{padding:28px 20px}
}
</style>
