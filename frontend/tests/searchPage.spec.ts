import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import SearchPage from '../src/pages/SearchPage.vue'

const result = {
  query: '线性',
  courses: [{ id: 4, code: 'MATH101', title: '数学建模方法与实践', description: '课程简介' }],
  resources: [{ id: 6, courseId: 4, courseTitle: '数学建模方法与实践', title: '线性规划讲义', mimeType: 'application/pdf', createdAt: '2026-11-01T08:00:00Z' }],
  competitions: [],
  tools: [{ slug: 'python', name: 'Python', category: '编程计算', summary: '语言' }],
  nodes: [],
}

function json(body: unknown, ok = true) {
  return { ok, json: async () => body }
}

async function mountPage(path = '/search?q=线性') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/search', component: SearchPage },
      { path: '/courses/:id', component: { template: '<div />' } },
      { path: '/tools/:slug', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const wrapper = mount(SearchPage, { global: { plugins: [router], stubs: { AppHeader: true } } })
  await flushPromises()
  return { wrapper, router }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('SearchPage', () => {
  it('renders grouped results and course/resource links', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json(result)))
    const { wrapper } = await mountPage()
    expect(wrapper.find('.summary').text()).toContain('显示 3 条结果')
    expect(wrapper.findAll('.panel')).toHaveLength(3)
    expect(wrapper.find('.panel a').attributes('href')).toBe('/courses/4')
  })

  it('shows a prompt when no keyword is present', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    const { wrapper } = await mountPage('/search')
    expect(wrapper.text()).toContain('输入关键词开始搜索')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('requests the selected type when a tab is clicked', async () => {
    const fetchMock = vi.fn(async () => json(result))
    vi.stubGlobal('fetch', fetchMock)
    const { wrapper, router } = await mountPage()
    await wrapper.findAll('.search-tabs button')[4].trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.type).toBe('tool')
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('type=tool'))).toBe(true)
  })

  it('surfaces a backend failure', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json({}, false)))
    const { wrapper } = await mountPage()
    expect(wrapper.text()).toContain('搜索暂时不可用')
  })
})