import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AdminCoursesPage from '../src/pages/AdminCoursesPage.vue'

type Course = {
  id: number
  code: string
  title: string
  ownerId: number
  ownerUsername: string
  ownerDisplayName: string
  status: string
  memberCount: number
  createdAt: string
}

const course: Course = {
  id: 4,
  code: 'DASH-2026',
  title: '双端演示课程',
  ownerId: 7,
  ownerUsername: 'dashboard-teacher',
  ownerDisplayName: '双端演示教师',
  status: 'published',
  memberCount: 4,
  createdAt: '2026-11-06T03:42:45Z',
}

const members = [
  { userId: 8, username: 'dashboard-student', displayName: '演示学生', memberRole: 'student' },
  { userId: 12, username: 'audit-teacher', displayName: '周老师', memberRole: 'teacher' },
]

const students = [
  { id: 8, username: 'dashboard-student', displayName: '演示学生', roles: ['student'] },
  { id: 13, username: 'audit-student', displayName: '林同学', roles: ['student'] },
]
const teachers = [{ id: 12, username: 'audit-teacher', displayName: '周老师', roles: ['teacher'] }]

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function installFetch() {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method || 'GET').toUpperCase()
    if (url.startsWith('/api/v1/admin/courses?')) {
      return json({ items: [course], total: 3, page: 0, size: 10 })
    }
    if (url.endsWith('/api/v1/courses/4/members') && method === 'GET') return json(members)
    if (url === '/api/v1/users?role=student') return json(students)
    if (url === '/api/v1/users?role=teacher') return json(teachers)
    if (url.endsWith('/api/v1/auth/csrf')) return new Response(null, { status: 204 })
    return new Response(null, { status: 404 })
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

async function mountPage() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/admin', component: { template: '<div />' } },
      { path: '/courses/:id', component: { template: '<div />' } },
      { path: '/admin/courses', component: AdminCoursesPage },
    ],
  })
  await router.push('/admin/courses')
  await router.isReady()
  const wrapper = mount(AdminCoursesPage, { global: { plugins: [router], stubs: { AppHeader: true } } })
  await flushPromises()
  return { wrapper }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('AdminCoursesPage', () => {
  it('lists courses with owner and member count', async () => {
    installFetch()
    const { wrapper } = await mountPage()

    expect(wrapper.text()).toContain('双端演示课程')
    expect(wrapper.text()).toContain('双端演示教师')
    expect(wrapper.text()).toContain('4 名成员')
    expect(wrapper.find('.pagination-total').text()).toContain('共 3 条')
  })

  it('loads members after selecting a course', async () => {
    installFetch()
    const { wrapper } = await mountPage()

    await wrapper.find('.course-row').trigger('click')
    await flushPromises()

    const rows = wrapper.findAll('.member-list li')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('演示学生')
    expect(rows[1].text()).toContain('周老师')
  })

  it('keeps the add action disabled until an account is chosen', async () => {
    installFetch()
    const { wrapper } = await mountPage()
    await wrapper.find('.course-row').trigger('click')
    await flushPromises()

    const addButton = wrapper.find('.add-form .primary')
    expect(addButton.attributes('disabled')).toBeDefined()

    const selects = wrapper.findAll('.add-form select')
    await selects[1].setValue('13')
    expect(addButton.attributes('disabled')).toBeUndefined()
  })

  it('excludes existing members from the candidate list', async () => {
    installFetch()
    const { wrapper } = await mountPage()
    await wrapper.find('.course-row').trigger('click')
    await flushPromises()

    const options = wrapper.findAll('.add-form select')[1].findAll('option').map((option) => option.text())
    expect(options.join(' ')).toContain('林同学')
    expect(options.join(' ')).not.toContain('演示学生')
  })

  it('sends the status filter to the API', async () => {
    const fetchMock = installFetch()
    const { wrapper } = await mountPage()

    await wrapper.findAll('.filters select')[0].setValue('draft')
    await new Promise((resolve) => setTimeout(resolve, 320))
    await flushPromises()

    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('status=draft'))).toBe(true)
  })
})
