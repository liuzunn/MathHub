<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

type Me = { id: number; username: string; displayName: string; roles: string[] }

const router = useRouter()
const me = ref<Me | null>(null)
const loggingOut = ref(false)

const role = computed(() => me.value?.roles?.includes('admin') ? 'admin' : me.value?.roles?.includes('teacher') ? 'teacher' : 'student')
const workspacePath = computed(() => role.value === 'teacher' ? '/teacher' : role.value === 'admin' ? '/admin' : '/student')
const workspaceLabel = computed(() => me.value ? me.value.displayName : '工作台')

onMounted(async () => {
  window.addEventListener('mathhub:profile-updated', applyProfileUpdate)
  try {
    const response = await fetch('/api/v1/me', { credentials: 'include' })
    if (response.ok) me.value = await response.json() as Me
  } catch {
    me.value = null
  }
})

onUnmounted(() => {
  window.removeEventListener('mathhub:profile-updated', applyProfileUpdate)
})

/** Keeps the header name in sync right after the account page saves a new display name. */
function applyProfileUpdate(event: Event) {
  const displayName = (event as CustomEvent<string>).detail
  if (me.value && displayName) me.value = { ...me.value, displayName }
}

function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}

async function logout() {
  loggingOut.value = true
  try {
    await fetch('/api/v1/auth/csrf', { credentials: 'include' })
    await fetch('/api/v1/auth/logout', { method: 'POST', credentials: 'include', headers: { 'X-XSRF-TOKEN': csrfToken() } })
  } catch {
    // ignore network errors; the login route still clears the local view
  }
  loggingOut.value = false
  await router.push('/login')
}
</script>

<template>
  <header class="app-header">
    <RouterLink class="brand" to="/" aria-label="MathHub 首页"><span class="brand-mark">M<span>.</span></span><span>MathHub</span></RouterLink>
    <nav class="nav" aria-label="主导航">
      <RouterLink to="/">首页</RouterLink>
      <RouterLink to="/courses">课程</RouterLink>
      <RouterLink to="/graph">知识图谱</RouterLink>
      <RouterLink v-if="me" to="/analysis">数据分析</RouterLink>
      <RouterLink v-if="role === 'student'" to="/student/assistant">AI 助手</RouterLink>
      <template v-if="role === 'teacher'">
        <RouterLink to="/teacher/resources">资源管理</RouterLink>
        <RouterLink to="/teacher/knowledge">知识管理</RouterLink>
      </template>
      <RouterLink v-if="role === 'admin'" to="/admin">管理台</RouterLink>
    </nav>
    <div class="actions">
      <span v-if="me" class="role-badge">{{ role === 'teacher' ? '教师' : role === 'admin' ? '管理员' : '学生' }}</span>
      <RouterLink class="workspace" :to="workspacePath">{{ workspaceLabel }}</RouterLink>
      <RouterLink v-if="me" class="settings-link" to="/settings">账号设置</RouterLink>
      <button class="logout" type="button" :disabled="loggingOut" @click="logout">{{ loggingOut ? '退出中…' : '退出登录' }}</button>
    </div>
  </header>
</template>

<style scoped>
.app-header{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:24px;padding:14px 5%;background:rgba(255,255,255,.86);backdrop-filter:blur(14px);border-bottom:1px solid #ececf3}
.brand{display:flex;align-items:center;gap:9px;color:#202238;text-decoration:none;font-weight:700}
.brand-mark{display:grid;place-items:center;width:30px;height:30px;border-radius:9px;background:#202238;color:#fff;font-size:15px}
.brand-mark span{color:#8f86e8}
.nav{display:flex;gap:18px;flex:1;flex-wrap:wrap}
.nav a{color:#55566a;text-decoration:none;font-size:13px}
.nav a:hover,.nav a.router-link-active{color:#6d64c8}
.actions{display:flex;align-items:center;gap:12px;font-size:12px}
.role-badge{padding:4px 9px;border-radius:999px;background:#f1efff;color:#5e56bb}
.workspace{color:#3b3b53;text-decoration:none;font-weight:600}
.workspace:hover{color:#6d64c8}
.settings-link{color:#55566a;text-decoration:none}
.settings-link:hover,.settings-link.router-link-active{color:#6d64c8}
.logout{border:1px solid #e5e4ef;background:#fff;border-radius:8px;padding:6px 12px;color:#55566a;cursor:pointer}
.logout:disabled{opacity:.6}
@media(max-width:820px){.app-header{flex-wrap:wrap;gap:10px}.nav{order:3;width:100%;gap:12px}.actions{margin-left:auto}}
</style>
