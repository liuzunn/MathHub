<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  busy.value = true
  try {
    await fetch('/api/v1/auth/csrf', { credentials: 'include' })
    const csrf = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))?.split('=').slice(1).join('=')
    const response = await fetch('/api/v1/auth/login', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...(csrf ? { 'X-XSRF-TOKEN': decodeURIComponent(csrf) } : {}) },
      body: JSON.stringify({ username: username.value, password: password.value }),
    })
    if (!response.ok) throw new Error(response.status === 401 ? '用户名或密码错误。' : '登录暂不可用，请稍后重试。')
    const user = await response.json() as { roles?: string[] }
    const destination = typeof router.currentRoute.value.query.redirect === 'string' ? router.currentRoute.value.query.redirect : user.roles?.includes('admin') ? '/admin' : user.roles?.includes('teacher') ? '/teacher' : '/student'
    await router.replace(destination)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '登录失败，请稍后重试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="login-page">
    <RouterLink class="brand" to="/"><span class="brand-mark">M<span>.</span></span><span>MathHub</span></RouterLink>
    <form class="login-card" @submit.prevent="submit">
      <span class="section-kicker">WELCOME BACK</span><h1>登录 MathHub</h1><p>使用你的平台账号继续学习与协作。</p>
      <label>用户名<input v-model.trim="username" autocomplete="username" required maxlength="64" /></label>
      <label>密码<input v-model="password" type="password" autocomplete="current-password" required maxlength="256" /></label>
      <p v-if="error" class="login-error" role="alert">{{ error }}</p>
      <button class="login-submit" type="submit" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
      <RouterLink class="back-home" to="/">返回首页</RouterLink>
    </form>
  </main>
</template>

<style scoped>
.login-page{min-height:100vh;padding:32px 7%;background:radial-gradient(ellipse at 50% 30%,#f0efff 0,transparent 55%),#f8f9fc}.login-card{width:min(100%,420px);margin:10vh auto 0;padding:36px;background:#fff;border:1px solid #ececf3;border-radius:16px;box-shadow:0 24px 70px #30275d12}.login-card h1{margin:10px 0;font-size:27px}.login-card>p{color:#85889b;font-size:13px;margin:0 0 24px}.login-card label{display:grid;gap:8px;margin:17px 0;font-size:12px;color:#55566a}.login-card input{height:43px;padding:0 12px;border:1px solid #e4e4ed;border-radius:8px;font:inherit}.login-submit{width:100%;height:44px;border:0;border-radius:8px;background:#6d64c8;color:white;font:inherit;cursor:pointer}.login-submit:disabled{opacity:.65}.login-error{color:#b33c4a!important;margin:10px 0!important}.back-home{display:block;margin-top:18px;text-align:center;color:#7770c8;font-size:12px;text-decoration:none}
</style>
