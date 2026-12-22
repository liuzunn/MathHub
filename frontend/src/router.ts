import { createRouter, createWebHistory } from 'vue-router'
import { createAuthGuard } from './router/guard'
import HomePage from './pages/HomePage.vue'
import LoginPage from './pages/LoginPage.vue'
import DirectoryPage from './pages/DirectoryPage.vue'
import ResourceManagerPage from './pages/ResourceManagerPage.vue'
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
    { path: '/search', component: () => import('./pages/SearchPage.vue'), meta: { auth: true } },
    { path: '/settings', component: () => import('./pages/AccountSettingsPage.vue'), meta: { auth: true } },
    { path: '/student', component: StudentDashboardPage, meta: { role: 'student' } },
    { path: '/student/assistant', component: () => import('./pages/AssistantPage.vue'), meta: { role: 'student' } },
    { path: '/teacher', component: TeacherDashboardPage, meta: { role: 'teacher' } },
    { path: '/teacher/resources', component: ResourceManagerPage, meta: { role: 'teacher' } },
    { path: '/teacher/knowledge', component: () => import('./pages/KnowledgeManagerPage.vue'), meta: { role: 'teacher' } },
    { path: '/graph', component: () => import('./pages/GraphPage.vue'), meta: { auth: true } },
    { path: '/analysis', component: () => import('./pages/AnalysisPage.vue'), meta: { auth: true } },
    { path: '/admin', component: AdminDashboardPage, meta: { role: 'admin' } },
    { path: '/admin/courses', component: () => import('./pages/AdminCoursesPage.vue'), meta: { role: 'admin' } },
    { path: '/forbidden', component: () => import('./pages/ForbiddenPage.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(createAuthGuard())