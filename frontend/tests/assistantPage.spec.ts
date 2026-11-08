import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AssistantPage from '../src/pages/AssistantPage.vue'

type Session = { id: number; title: string; createdAt: string }
let sessions: Session[] = []

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function installFetch() {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method || 'GET').toUpperCase()
    if (url.endsWith('/api/v1/chat/sessions') && method === 'GET') return json(sessions)
    if (url.endsWith('/api/v1/chat/sessions') && method === 'POST') {
      const session = { id: 2, title: '新对话', createdAt: '2026-11-08T00:00:00Z' }
      sessions = [session]
      return json(session)
    }
    if (/\/api\/v1\/chat\/sessions\/2$/.test(url) && method === 'DELETE') {
      sessions = []
      return new Response(null, { status: 204 })
    }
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
      { path: '/student', component: { template: '<div />' } },
      { path: '/student/assistant', component: AssistantPage },
    ],
  })
  await router.push('/student/assistant')
  await router.isReady()
  return mount(AssistantPage, { global: { plugins: [router], stubs: { AppHeader: true } } })
}

afterEach(() => {
  vi.unstubAllGlobals()
  sessions = []
})

describe('AssistantPage session state', () => {
  it('shows suggested questions for an empty conversation', async () => {
    installFetch()
    const wrapper = await mountPage()
    await flushPromises()
    expect(wrapper.findAll('.suggestion')).toHaveLength(4)
    expect(wrapper.find('.welcome').exists()).toBe(true)
  })

  it('creates a session and lists it', async () => {
    installFetch()
    const wrapper = await mountPage()
    await flushPromises()
    await wrapper.get('.new-session').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.session-item')).toHaveLength(1)
    expect(wrapper.find('.session-item').text()).toBe('新对话')
  })

  it('clears the active session after confirmation', async () => {
    installFetch()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const wrapper = await mountPage()
    await flushPromises()
    await wrapper.get('.new-session').trigger('click')
    await flushPromises()

    await wrapper.get('.clear-session').trigger('click')
    await flushPromises()

    expect(confirm).toHaveBeenCalledOnce()
    expect(wrapper.findAll('.session-item')).toHaveLength(0)
    expect(wrapper.find('.welcome').exists()).toBe(true)
  })
})
