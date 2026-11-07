<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)
const showPassword = ref(false)

const canSubmit = computed(() => username.value.trim().length > 0 && password.value.length > 0 && !busy.value)

function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}

async function submit() {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    await fetch('/api/v1/auth/csrf', { credentials: 'include' })
    const response = await fetch('/api/v1/auth/login', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...(csrfToken() ? { 'X-XSRF-TOKEN': csrfToken() } : {}) },
      body: JSON.stringify({ username: username.value.trim(), password: password.value }),
    })
    if (!response.ok) {
      const data = await response.json().catch(() => ({})) as { message?: string }
      if (response.status === 429) {
        throw new Error(data.message || '登录尝试过于频繁，请稍后重试。')
      }
      if (response.status === 401) throw new Error('用户名或密码错误。')
      throw new Error(data.message || '登录暂不可用，请稍后重试。')
    }
    const user = await response.json() as { roles?: string[] }
    const requested = typeof router.currentRoute.value.query.redirect === 'string'
      ? router.currentRoute.value.query.redirect
      : ''
    const destination = requested.startsWith('/') && !requested.startsWith('//')
      ? requested
      : user.roles?.includes('admin') ? '/admin' : user.roles?.includes('teacher') ? '/teacher' : '/student'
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
    <form class="login-card" @submit.prevent="submit" novalidate>
      <span class="section-kicker">WELCOME BACK</span>
      <h1>登录 MathHub</h1>
      <p class="lede">使用你的平台账号继续学习与协作。连续输错密码会暂时锁定登录入口。</p>
      <div class="field">
        <label for="login-username">用户名</label>
        <input id="login-username" v-model.trim="username" autocomplete="username" required maxlength="64" placeholder="例如 student01" />
      </div>
      <div class="field">
        <label for="login-password">密码</label>
        <div class="password-wrap">
          <input
            id="login-password"
            v-model="password"
            :type="showPassword ? 'text' : 'password'"
            autocomplete="current-password"
            required
            maxlength="256"
            placeholder="输入登录密码"
          />
          <button
            type="button"
            class="password-toggle"
            :aria-pressed="showPassword"
            :aria-label="showPassword ? '隐藏密码' : '显示密码'"
            @click="showPassword = !showPassword"
          >{{ showPassword ? '隐藏' : '显示' }}</button>
        </div>
      </div>
      <p v-if="error" class="login-error" role="alert">{{ error }}</p>
      <button class="login-submit" type="submit" :disabled="!canSubmit">{{ busy ? '正在登录…' : '登录' }}</button>
      <RouterLink class="back-home" to="/">返回首页</RouterLink>
    </form>
    <p class="login-foot">账号由管理员或教师创建；忘记密码请联系平台管理员重置。</p>
  </main>
</template>

<style scoped>
.login-page{min-height:100vh;padding:32px 7%;background:radial-gradient(ellipse at 50% 24%,#ece9ff 0,transparent 58%),var(--mh-surface-sunken,#f8f9fc);color:var(--mh-ink,#202238)}
.brand{display:inline-flex;align-items:center;gap:9px;color:var(--mh-ink,#202238);text-decoration:none;font-weight:700;font-size:16px}
.brand-mark{display:grid;place-items:center;width:30px;height:30px;border-radius:9px;background:var(--mh-navy,#08132f);color:#fff;font-size:15px}
.brand-mark span{color:var(--mh-violet,#8b72f4)}
.login-card{width:min(100%,420px);margin:8vh auto 0;padding:34px;background:var(--mh-surface,#fff);border:1px solid var(--mh-line,#ececf3);border-radius:var(--mh-radius-md,14px);box-shadow:var(--mh-shadow-md,0 14px 34px rgb(26 42 87 / 10%))}
.login-card h1{margin:10px 0 6px;font-size:26px;letter-spacing:-.01em}
.lede{margin:0 0 22px;color:var(--mh-muted,#78839e);font-size:13px;line-height:1.7}
.field{display:grid;gap:7px;margin:15px 0;font-size:12px;color:var(--mh-ink-soft,#44516f)}
.field label{font-size:12px;color:var(--mh-ink-soft,#44516f)}
.field input{height:44px;padding:0 12px;border:1px solid #dfe3ee;border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);font:inherit;font-size:13px;color:var(--mh-ink,#202238);transition:border-color var(--mh-motion-fast,180ms),box-shadow var(--mh-motion-fast,180ms)}
.field input:focus-visible{outline:none;border-color:var(--mh-accent,#6d64c8);box-shadow:var(--mh-focus-ring,0 0 0 3px rgb(109 100 200 / 24%))}
.password-wrap{position:relative;display:block}
.password-wrap input{width:100%;padding-right:62px;box-sizing:border-box}
.password-toggle{position:absolute;top:50%;right:6px;transform:translateY(-50%);padding:7px 9px;border:0;border-radius:6px;background:transparent;color:var(--mh-accent,#6d64c8);font:inherit;font-size:11px;cursor:pointer}
.password-toggle:hover{background:var(--mh-accent-soft,#f1efff)}
.login-submit{width:100%;height:44px;margin-top:8px;border:0;border-radius:var(--mh-radius-xs,8px);background:var(--mh-accent,#6d64c8);color:#fff;font:inherit;font-size:14px;cursor:pointer;transition:background var(--mh-motion-fast,180ms)}
.login-submit:hover:not(:disabled){background:var(--mh-accent-ink,#5e56bb)}
.login-submit:disabled{opacity:.6;cursor:default}
.login-error{margin:10px 0 0;padding:9px 11px;border:1px solid #f3d6da;border-radius:var(--mh-radius-xs,8px);background:var(--mh-error-bg,#fbeced);color:var(--mh-error-fg,#b33c4a);font-size:12px;line-height:1.6}
.back-home{display:block;margin-top:16px;text-align:center;color:var(--mh-accent-ink,#5e56bb);font-size:12px;text-decoration:none}
.back-home:hover{text-decoration:underline}
.login-foot{width:min(100%,420px);margin:16px auto 0;text-align:center;color:var(--mh-muted,#78839e);font-size:11px;line-height:1.6}
.login-card .section-kicker{font-size:10px;letter-spacing:.18em;color:var(--mh-accent-ink,#8f86e8)}
@media(max-width:560px){
  .login-page{padding:22px 18px 40px}
  .login-card{margin-top:5vh;padding:26px 22px}
  .login-card h1{font-size:23px}
}
</style>
