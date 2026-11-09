<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'

type Profile = { id: number; username: string; displayName: string; email: string | null; roles: string[]; createdAt: string }
type ApiError = { message?: string; details?: Record<string, string> }

const profile = ref<Profile | null>(null)
const loading = ref(true)
const loadError = ref('')

const form = ref({ displayName: '', email: '' })
const savingProfile = ref(false)
const profileError = ref('')
const profileNotice = ref('')

const password = ref({ current: '', next: '', confirm: '' })
const showPassword = ref(false)
const savingPassword = ref(false)
const passwordError = ref('')
const passwordNotice = ref('')

const roleLabels: Record<string, string> = { student: '学生', teacher: '教师', admin: '管理员' }
const roleText = computed(() => (profile.value?.roles ?? []).map((role) => roleLabels[role] ?? role).join(' / '))
const memberSince = computed(() => {
  if (!profile.value?.createdAt) return ''
  const date = new Date(profile.value.createdAt)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString('zh-CN')
})
const passwordsMatch = computed(() => password.value.next === password.value.confirm)

function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}

async function writeRequest(path: string, method: 'PATCH' | 'POST', body: unknown) {
  await fetch('/api/v1/auth/csrf', { credentials: 'include' })
  return fetch(path, {
    method,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-XSRF-TOKEN': csrfToken() },
    body: JSON.stringify(body),
  })
}

async function readError(response: Response, fallback: string) {
  try {
    const data = await response.json() as ApiError
    const detail = data.details ? Object.values(data.details)[0] : ''
    return detail || data.message || fallback
  } catch {
    return fallback
  }
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const response = await fetch('/api/v1/me/profile', { credentials: 'include' })
    if (!response.ok) throw new Error('账号资料加载失败，请稍后重试。')
    profile.value = await response.json() as Profile
    form.value.displayName = profile.value.displayName
    form.value.email = profile.value.email ?? ''
  } catch (cause) {
    loadError.value = cause instanceof Error ? cause.message : '账号资料加载失败。'
  } finally {
    loading.value = false
  }
}

async function saveProfile() {
  profileError.value = ''
  profileNotice.value = ''
  const displayName = form.value.displayName.trim()
  if (!displayName) {
    profileError.value = '显示名称不能为空。'
    return
  }
  savingProfile.value = true
  try {
    const response = await writeRequest('/api/v1/me/profile', 'PATCH', {
      displayName,
      email: form.value.email.trim(),
    })
    if (!response.ok) {
      profileError.value = await readError(response, '资料保存失败，请稍后重试。')
      return
    }
    profile.value = await response.json() as Profile
    form.value.displayName = profile.value.displayName
    form.value.email = profile.value.email ?? ''
    profileNotice.value = '资料已更新。'
    window.dispatchEvent(new CustomEvent('mathhub:profile-updated', { detail: profile.value.displayName }))
  } catch {
    profileError.value = '网络异常，资料未能保存。'
  } finally {
    savingProfile.value = false
  }
}

async function changePassword() {
  passwordError.value = ''
  passwordNotice.value = ''
  if (password.value.next.length < 12) {
    passwordError.value = '新密码至少需要 12 个字符。'
    return
  }
  if (!passwordsMatch.value) {
    passwordError.value = '两次输入的新密码不一致。'
    return
  }
  savingPassword.value = true
  try {
    const response = await writeRequest('/api/v1/me/password', 'POST', {
      currentPassword: password.value.current,
      newPassword: password.value.next,
    })
    if (response.status === 429) {
      const retryAfter = response.headers.get('Retry-After') ?? ''
      passwordError.value = retryAfter
        ? `尝试过于频繁，请在 ${retryAfter} 秒后重试。`
        : '尝试过于频繁，请稍后重试。'
      return
    }
    if (!response.ok) {
      passwordError.value = await readError(response, '密码修改失败，请稍后重试。')
      return
    }
    password.value = { current: '', next: '', confirm: '' }
    passwordNotice.value = '密码已更新，当前会话保持登录。'
  } catch {
    passwordError.value = '网络异常，密码未能修改。'
  } finally {
    savingPassword.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="settings-shell">
    <AppHeader />
    <main class="settings-page">
      <nav class="crumbs" aria-label="面包屑"><RouterLink to="/">← MathHub 首页</RouterLink></nav>
      <span class="section-kicker">ACCOUNT</span>
      <h1>账号设置</h1>
      <p class="intro">维护显示名称与邮箱，或修改登录密码。用户名与角色由管理员维护，不在此处修改。</p>

      <p v-if="loading" class="hint" role="status">正在加载账号资料…</p>
      <p v-else-if="loadError" class="hint error" role="alert">
        {{ loadError }}
        <button type="button" class="inline-action" @click="load">重试</button>
      </p>

      <div v-else-if="profile" class="settings-grid">
        <section class="panel">
          <header class="panel-head">
            <div>
              <h2>个人资料</h2>
              <p>显示名称会出现在导航、课程成员与问答反馈中。</p>
            </div>
            <span class="role-chip">{{ roleText }}</span>
          </header>

          <dl class="meta">
            <div><dt>用户名</dt><dd>{{ profile.username }}</dd></div>
            <div v-if="memberSince"><dt>加入时间</dt><dd>{{ memberSince }}</dd></div>
          </dl>

          <form class="form" @submit.prevent="saveProfile">
            <label>
              <span>显示名称</span>
              <input v-model="form.displayName" type="text" maxlength="120" autocomplete="nickname" required />
            </label>
            <label>
              <span>邮箱</span>
              <input v-model="form.email" type="email" maxlength="255" autocomplete="email" placeholder="可选，用于接收通知" />
            </label>
            <p v-if="profileError" class="form-message error" role="alert">{{ profileError }}</p>
            <p v-if="profileNotice" class="form-message ok" role="status">{{ profileNotice }}</p>
            <button type="submit" class="primary" :disabled="savingProfile">
              {{ savingProfile ? '保存中…' : '保存资料' }}
            </button>
          </form>
        </section>

        <section class="panel">
          <header class="panel-head">
            <div>
              <h2>修改密码</h2>
              <p>至少 12 个字符，不能与当前密码相同。</p>
            </div>
            <label class="toggle">
              <input v-model="showPassword" type="checkbox" />
              <span>{{ showPassword ? '隐藏密码' : '显示密码' }}</span>
            </label>
          </header>

          <form class="form" @submit.prevent="changePassword">
            <label>
              <span>当前密码</span>
              <input v-model="password.current" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" required />
            </label>
            <label>
              <span>新密码</span>
              <input v-model="password.next" :type="showPassword ? 'text' : 'password'" autocomplete="new-password" minlength="12" required />
            </label>
            <label>
              <span>确认新密码</span>
              <input v-model="password.confirm" :type="showPassword ? 'text' : 'password'" autocomplete="new-password" minlength="12" required />
              <small v-if="password.confirm && !passwordsMatch" class="field-hint">两次输入不一致</small>
            </label>
            <p v-if="passwordError" class="form-message error" role="alert">{{ passwordError }}</p>
            <p v-if="passwordNotice" class="form-message ok" role="status">{{ passwordNotice }}</p>
            <button type="submit" class="primary" :disabled="savingPassword">
              {{ savingPassword ? '提交中…' : '更新密码' }}
            </button>
          </form>
        </section>
      </div>
    </main>
  </div>
</template>

<style scoped>
.settings-shell{min-height:100vh;background:#f7f7fb;color:#202238}
.settings-page{max-width:1040px;margin:0 auto;padding:36px 5% 72px}
.crumbs{font-size:12px;margin-bottom:18px}
.crumbs a{color:#6d64c8;text-decoration:none}
.section-kicker{display:inline-block;font-size:10px;letter-spacing:.18em;color:#8b8aa3}
h1{font-size:clamp(26px,3.4vw,32px);margin:8px 0 10px;letter-spacing:-.6px}
.intro{margin:0 0 26px;max-width:640px;color:#63647a;font-size:13px;line-height:1.75}
.settings-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px}
.panel{background:#fff;border:1px solid #ececf3;border-radius:16px;padding:22px 22px 24px;box-shadow:0 10px 30px rgb(32 34 56 / 4%)}
.panel-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:16px}
.panel-head h2{margin:0 0 4px;font-size:16px}
.panel-head p{margin:0;font-size:12px;color:#7c7d92;line-height:1.6}
.role-chip{align-self:flex-start;padding:4px 10px;border-radius:999px;background:#f1efff;color:#5e56bb;font-size:11px;white-space:nowrap}
.meta{display:flex;gap:28px;margin:0 0 18px;padding:12px 14px;border-radius:10px;background:#fafaff}
.meta dt{margin:0 0 2px;font-size:10px;letter-spacing:.06em;color:#8b8aa3}
.meta dd{margin:0;font-size:13px;font-weight:600}
.form{display:flex;flex-direction:column;gap:14px}
.form label{display:flex;flex-direction:column;gap:6px;font-size:12px;color:#55566a}
.form input{height:40px;border:1px solid #e4e2f0;border-radius:10px;padding:0 12px;font:inherit;font-size:13px;color:#202238;background:#fff}
.form input:focus{outline:none;border-color:#6d64c8;box-shadow:0 0 0 3px rgb(109 100 200 / 16%)}
.field-hint{color:#c2453f;font-size:11px}
.form-message{margin:0;font-size:12px;line-height:1.6}
.form-message.error{color:#c2453f}
.form-message.ok{color:#1f8a5c}
.primary{align-self:flex-start;border:0;border-radius:10px;padding:10px 20px;background:#202238;color:#fff;font:inherit;font-size:13px;font-weight:600;cursor:pointer}
.primary:hover{background:#2c2e4a}
.primary:disabled{opacity:.6;cursor:progress}
.toggle{display:flex;align-items:center;gap:6px;font-size:11px;color:#7c7d92;cursor:pointer;white-space:nowrap}
.toggle input{accent-color:#6d64c8}
.hint{font-size:13px;color:#63647a}
.hint.error{color:#c2453f}
.inline-action{margin-left:8px;border:0;background:none;color:#6d64c8;font:inherit;font-size:12px;cursor:pointer;text-decoration:underline}
@media(max-width:560px){
  .settings-page{padding:26px 16px 56px}
  .settings-grid{grid-template-columns:1fr}
  .panel{padding:18px 16px 20px}
  .meta{flex-direction:column;gap:10px}
}
</style>
