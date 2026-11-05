<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, RouterLink } from 'vue-router'
const route = useRoute()
const items = ref<Array<Record<string, unknown>>>([])
const error = ref('')
const busy = ref(false)
const title = () => ({ courses: '课程目录', competitions: '竞赛目录', tools: '科研工具' }[String(route.meta.directory)] ?? '目录')
async function load() {
  busy.value = true; error.value = ''; items.value = []
  const endpoint = String(route.meta.directory)
  try {
    const response = await fetch(`/api/v1/${endpoint}`, { credentials: 'include' })
    if (response.status === 401) throw new Error('课程目录需要登录后查看。')
    if (!response.ok) throw new Error('目录暂时无法加载，请稍后重试。')
    items.value = await response.json() as Array<Record<string, unknown>>
  } catch (e) { error.value = e instanceof Error ? e.message : '目录加载失败。' }
  finally { busy.value = false }
}
onMounted(load)
watch(() => route.meta.directory, load)
</script>
<template><main class="directory"><RouterLink to="/" class="back">← MathHub 首页</RouterLink><span class="section-kicker">EXPLORE MATHHUB</span><h1>{{ title() }}</h1><p class="intro">目录内容来自平台 API；课程仅显示当前账号可访问的课程。</p><p v-if="busy">正在加载…</p><p v-else-if="error" class="error" role="status">{{ error }} <RouterLink v-if="route.meta.directory==='courses'" to="/login">登录</RouterLink></p><p v-else-if="items.length===0" class="empty">暂无已发布内容。</p><div v-else class="grid"><article v-for="item in items" :key="String(item.slug ?? item.id)" class="item"><span>{{ item.category ?? item.organizer ?? item.code ?? 'MATHHUB' }}</span><h2>{{ item.name ?? item.title }}</h2><p>{{ item.summary ?? item.description ?? '课程简介待补充。' }}</p><a v-if="item.officialUrl" :href="String(item.officialUrl)" target="_blank" rel="noopener noreferrer">访问官方网站 ↗</a></article></div></main></template>
<style scoped>.directory{max-width:1100px;margin:0 auto;padding:42px 24px;color:#202238}.back{display:block;margin-bottom:48px;color:#6d64c8;text-decoration:none;font-size:13px}.directory h1{font-size:34px;margin:10px 0}.intro,.empty{color:#85889b}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;margin-top:32px}.item{background:#fff;border:1px solid #ebebf2;border-radius:12px;padding:22px}.item>span{color:#8178ca;font-size:11px}.item h2{font-size:18px}.item p{min-height:44px;color:#85889b;font-size:13px;line-height:1.7}.item a{color:#6d64c8;font-size:12px;text-decoration:none}.error{color:#a74650}</style>
