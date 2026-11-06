<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppHeader from '../components/AppHeader.vue'

type UserRow = { id: number; username: string; email: string | null; displayName: string; status: string; roles: string[]; createdAt: string }
type Me = { displayName: string }
type RoleOption = 'student' | 'teacher' | 'admin'

const me = ref<Me | null>(null)
const users = ref<UserRow[]>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeTone = ref<'ok' | 'error'>('ok')
const creating = ref(false)
const roleOptions: RoleOption[] = ['student', 'teacher', 'admin']
const roleLabels: Record<string, string> = { student: '学生', teacher: '教师', admin: '管理员' }
const form = ref({ username: '', displayName: '', email: '', password: '', roles: ['student'] as RoleOption[] })

const counts = computed(() => {
  const result = { total: users.value.length, admin: 0, teacher: 0, student: 0 }
  for (const user of users.value) {
    if (user.roles.includes('admin')) result.admin += 1
    else if (user.roles.includes('teacher')) result.teacher += 1
    else if (user.roles.includes('student')) result.student += 1
  }
  return result
})

onMounted(load)

function csrfToken() {
  const cookie = document.cookie.split('; ').find((part) => part.startsWith('XSRF-TOKEN='))
  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [meResponse, usersResponse] = await Promise.all([
      fetch('/api/v1/me', { credentials: 'include' }),
      fetch('/api/v1/admin/users', { credentials: 'include' }),
    ])
    if (meResponse.ok) me.value = await meResponse.json() as Me
    if (!usersResponse.ok) throw new Error('用户列表加载失败，请确认当前账号具备管理员权限。')
    users.value = await usersResponse.json() as UserRow[]
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '页面加载失败。'
  } finally {
    loading.value = false
  }
}

function toggleRole(role: RoleOption) {
  const index = form.value.roles.indexOf(role)
  if (index >= 0) form.value.roles = form.value.roles.filter((item) => item !== role)
  else form.value.roles = [...form.value.roles, role]
}

async function createUser() {
  if (creating.value) return
  if (!form.value.username.trim() || !form.value.displayName.trim() || form.value.password.length < 12) {
    notice.value = '用户名、显示名必填，密码至少 12 位。'
    noticeTone.value = 'error'
    return
  }
  if (form.value.roles.length === 0) {
    notice.value = '至少选择一个角色。'
    noticeTone.value = 'error'
    return
  }
  creating.value = true
  notice.value = ''
  try {
    await fetch('/api/v1/auth/csrf', { credentials: 'include' })
    const response = await fetch('/api/v1/admin/users', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-XSRF-TOKEN': csrfToken() },
      body: JSON.stringify({
        username: form.value.username.trim(),
        displayName: form.value.displayName.trim(),
        email: form.value.email.trim() || null,
        password: form.value.password,
        roles: form.value.roles,
      }),
    })
    if (!response.ok) throw new Error((await response.json() as { message?: string }).message || '创建用户失败。')
    notice.value = '用户已创建。'
    noticeTone.value = 'ok'
    form.value = { username: '', displayName: '', email: '', password: '', roles: ['student'] }
    await load()
  } catch (cause) {
    notice.value = cause instanceof Error ? cause.message : '创建用户失败。'
    noticeTone.value = 'error'
  } finally {
    creating.value = false
  }
}

function formatDate(value: string) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleDateString('zh-CN')
}
</script>

<template>
  <div class="dash-shell">
    <AppHeader />
    <main class="dash-page">
      <section class="dash-hero">
        <div>
          <span class="dash-kicker">ADMIN WORKSPACE</span>
          <h1>用户与角色管理</h1>
          <p>创建平台账号并分配学生 / 教师 / 管理员角色。课程授权与资源权限仍由业务接口逐请求校验。</p>
        </div>
        <div class="dash-hero-actions">
          <RouterLink class="dash-ghost" to="/courses">课程目录</RouterLink>
          <RouterLink class="dash-ghost" to="/graph">知识图谱</RouterLink>
        </div>
      </section>

      <p v-if="error" class="dash-notice error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
      <p v-if="loading" class="dash-notice" role="status">正在加载用户列表…</p>
      <p v-if="notice" class="dash-notice" :class="noticeTone" role="status">{{ notice }}</p>

      <template v-if="!loading">
        <section class="dash-kpis" aria-label="账号概览">
          <article><strong>{{ counts.total }}</strong><span>账号总数</span></article>
          <article><strong>{{ counts.admin }}</strong><span>管理员</span></article>
          <article><strong>{{ counts.teacher }}</strong><span>教师</span></article>
          <article><strong>{{ counts.student }}</strong><span>学生</span></article>
        </section>

        <section class="dash-block dash-two-col">
          <div>
            <div class="dash-block-head"><h2>创建账号</h2></div>
            <form class="dash-form" @submit.prevent="createUser">
              <label>用户名<input v-model="form.username" required maxlength="64" placeholder="例如 student01" /></label>
              <label>显示名<input v-model="form.displayName" required maxlength="120" placeholder="例如 张三" /></label>
              <label>邮箱（可选）<input v-model="form.email" type="email" maxlength="255" placeholder="例如 student01@example.com" /></label>
              <label>初始密码<input v-model="form.password" type="password" required minlength="12" maxlength="256" placeholder="至少 12 位" /></label>
              <div class="role-row">
                <span>角色</span>
                <button v-for="role in roleOptions" :key="role" type="button" class="role-chip" :class="{ active: form.roles.includes(role) }" @click="toggleRole(role)">{{ roleLabels[role] }}</button>
              </div>
              <button class="dash-primary" type="submit" :disabled="creating">{{ creating ? '创建中…' : '创建账号' }}</button>
            </form>
          </div>
          <div>
            <div class="dash-block-head"><h2>账号列表</h2><span class="dash-count">{{ users.length }} 个</span></div>
            <div class="user-table-wrap">
              <table class="user-table">
                <thead><tr><th>用户名</th><th>显示名</th><th>角色</th><th>状态</th><th>创建时间</th></tr></thead>
                <tbody>
                  <tr v-for="user in users" :key="user.id">
                    <td>{{ user.username }}</td>
                    <td>{{ user.displayName }}</td>
                    <td><span v-for="role in user.roles" :key="role" class="role-badge" :class="role">{{ roleLabels[role] || role }}</span></td>
                    <td>{{ user.status === 'active' ? '正常' : user.status }}</td>
                    <td class="muted">{{ formatDate(user.createdAt) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-if="!users.length" class="dash-empty small">暂无账号。</p>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>

<style scoped>
.dash-shell{min-height:100vh;background:#f8f9fc;color:#202238}
.dash-page{max-width:1120px;margin:0 auto;padding:32px 24px 72px}
.dash-hero{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;padding:24px 26px;background:linear-gradient(135deg,#f3f1ff,#fdfdff 62%);border:1px solid #e9e7f2;border-radius:14px}
.dash-hero h1{margin:8px 0 6px;font-size:26px;color:#202238}
.dash-hero p{margin:0;color:#85889b;font-size:13px;line-height:1.7;max-width:620px}
.dash-kicker{font-size:10px;letter-spacing:.18em;color:#8f86e8}
.dash-hero-actions{display:flex;gap:10px;flex-shrink:0}
.dash-primary{background:#6d64c8;color:#fff;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px;border:0;cursor:pointer}
.dash-ghost{border:1px solid #e4e2f0;background:#fff;color:#55566a;text-decoration:none;padding:10px 15px;border-radius:9px;font-size:13px}
.dash-notice{margin:16px 0;padding:11px 13px;border:1px solid #ececf3;background:#fff;border-radius:9px;color:#85889b;font-size:13px}
.dash-notice.error{border-color:#f3d6da;color:#b33c4a}
.dash-notice.ok{border-color:#d6ecd9;color:#2f7d4f}
.dash-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:18px 0}
.dash-kpis article{background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px}
.dash-kpis strong{display:block;font-size:24px;color:#4c44a8}
.dash-kpis span{font-size:12px;color:#85889b}
.dash-block{margin-top:24px}
.dash-block-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
.dash-block-head h2{font-size:17px;margin:0}
.dash-count{font-size:12px;color:#85889b}
.dash-two-col{display:grid;grid-template-columns:360px 1fr;gap:24px;align-items:start}
.dash-form{display:grid;gap:10px;background:#fff;border:1px solid #ececf3;border-radius:12px;padding:16px 18px}
.dash-form label{display:grid;gap:6px;font-size:12px;color:#55566a}
.dash-form input{padding:10px;border:1px solid #e4e4ed;border-radius:8px;font:inherit;font-size:13px}
.dash-form button{justify-self:start}
.role-row{display:flex;align-items:center;gap:8px;font-size:12px;color:#55566a;flex-wrap:wrap}
.role-chip{border:1px solid #e4e4ed;background:#fff;border-radius:999px;padding:5px 11px;font-size:12px;color:#55566a;cursor:pointer}
.role-chip.active{border-color:#c9c2f2;background:#f1efff;color:#5e56bb}
.user-table-wrap{background:#fff;border:1px solid #ececf3;border-radius:12px;overflow:auto}
.user-table{width:100%;border-collapse:collapse;font-size:12px}
.user-table th{text-align:left;padding:11px 12px;color:#85889b;font-weight:500;border-bottom:1px solid #ececf3;white-space:nowrap}
.user-table td{padding:11px 12px;border-bottom:1px solid #f3f2f8;color:#3b3b53}
.user-table tr:last-child td{border-bottom:0}
.muted{color:#9a9aac}
.role-badge{display:inline-block;margin-right:6px;padding:3px 8px;border-radius:999px;background:#f1f0f6;color:#68687c;font-size:11px}
.role-badge.admin{background:#efeaff;color:#5a49b8}
.role-badge.teacher{background:#e8f6ec;color:#2f7d4f}
.role-badge.student{background:#eef3ff;color:#3d5aa8}
.dash-empty{color:#85889b;font-size:13px;background:#fff;border:1px dashed #e3e1ee;border-radius:12px;padding:16px}
.dash-empty.small{padding:13px}
@media(max-width:900px){.dash-hero{flex-direction:column;align-items:flex-start}.dash-two-col{grid-template-columns:1fr}.dash-kpis{grid-template-columns:1fr 1fr}}
</style>
