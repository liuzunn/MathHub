import { createRouter, createWebHistory } from 'vue-router'
import HomePage from './pages/HomePage.vue'
import LoginPage from './pages/LoginPage.vue'
import DirectoryPage from './pages/DirectoryPage.vue'
import ResourceManagerPage from './pages/ResourceManagerPage.vue'
import AssistantPage from './pages/AssistantPage.vue'
import StudentDashboardPage from './pages/StudentDashboardPage.vue'
import TeacherDashboardPage from './pages/TeacherDashboardPage.vue'
import AdminDashboardPage from './pages/AdminDashboardPage.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: HomePage },
    { path: '/login', component: LoginPage },
    { path: '/courses', component: DirectoryPage, meta: { directory: 'courses' } },
    { path: '/courses/:id', component: () => import('./pages/CourseDetailPage.vue'), meta: { auth: true } },
    { path: '/competitions', component: DirectoryPage, meta: { directory: 'competitions' } },
    { path: '/competitions/:slug', component: () => import('./pages/CompetitionDetailPage.vue') },
    { path: '/tools', component: DirectoryPage, meta: { directory: 'tools' } },
    { path: '/tools/:slug', component: () => import('./pages/ToolDetailPage.vue') },
    { path: '/student', component: StudentDashboardPage, meta: { role: 'student' } },
    { path: '/student/assistant', component: AssistantPage, meta: { role: 'student' } },
    { path: '/teacher', component: TeacherDashboardPage, meta: { role: 'teacher' } },
    { path: '/teacher/resources', component: ResourceManagerPage, meta: { role: 'teacher' } },
    { path: '/teacher/knowledge', component: () => import('./pages/KnowledgeManagerPage.vue'), meta: { role: 'teacher' } },
    { path: '/graph', component: () => import('./pages/GraphPage.vue'), meta: { auth: true } },
    { path: '/admin', component: AdminDashboardPage, meta: { role: 'admin' } },
    { path: '/forbidden', component: () => import('./pages/ForbiddenPage.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const requiresAuth = to.meta.auth === true
  const requiredRole = to.meta.role as string | undefined
  if (!requiresAuth && !requiredRole) return true
  try {
    const response = await fetch('/api/v1/me', { credentials: 'include' })
    if (!response.ok) return { path: '/login', query: { redirect: to.fullPath } }
    const user = await response.json() as { roles?: string[] }
    const roles = user.roles ?? []
    if (requiredRole) {
      return roles.includes(requiredRole) || roles.includes('admin') ? true : '/forbidden'
    }
    return true
  } catch {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
})