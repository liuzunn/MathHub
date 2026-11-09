import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AccountSettingsPage from '../src/pages/AccountSettingsPage.vue'

type Profile = { id: number; username: string; displayName: string; email: string | null; roles: string[]; createdAt: string }

const baseProfile: Profile = {
  id: 13,
  username: 'audit-student',
  displayName: '林同学',
  email: 'audit-student@example.com',
  roles: ['student'],
  createdAt: '2026-11-07T14:05:44Z',
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

type Handlers = {
  profile?: () => Response
  patch?: (body: { displayName: string; email: string }) => Response
  password?: (body: { currentPassword: string; newPassword: string }) => Response
}

function installFetch(handlers: Handlers = {}) {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method || 'GET').toUpperCase()
    if (url.endsWith('/api/v1/auth/csrf')) return new Response(null, { status: 204 })
    if (url.endsWith('/api/v1/me/profile') && method === 'GET') {
      return handlers.profile ? handlers.profile() : json(baseProfile)
    }
    if (url.endsWith('/api/v1/me/profile') && method === 'PATCH') {
      const body = JSON.parse(String(init?.body)) as { displayName: string; email: string }
      if (handlers.patch) return handlers.patch(body)
      return json({ ...baseProfile, displayName: body.displayName, email: body.email || null })
    }
    if (url.endsWith('/api/v1/me/password') && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as { currentPassword: string; newPassword: string }
      if (handlers.password) return handlers.password(body)
      return new Response(null, { status: 204 })
    }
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
      { path: '/settings', component: AccountSettingsPage },
    ],
  })
  await router.push('/settings')
  await router.isReady()
  const wrapper = mount(AccountSettingsPage, { global: { plugins: [router], stubs: { AppHeader: true } } })
  await flushPromises()
  return { wrapper }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('AccountSettingsPage', () => {
  it('loads the signed-in profile into the form', async () => {
    installFetch()
    const { wrapper } = await mountPage()

    expect(wrapper.text()).toContain('audit-student')
    expect(wrapper.text()).toContain('学生')
    const inputs = wrapper.findAll('.form input')
    expect((inputs[0].element as HTMLInputElement).value).toBe('林同学')
    expect((inputs[1].element as HTMLInputElement).value).toBe('audit-student@example.com')
  })

  it('rejects a blank display name without calling the API', async () => {
    const fetchMock = installFetch()
    const { wrapper } = await mountPage()
    const before = fetchMock.mock.calls.length

    await wrapper.findAll('.form')[0].find('input').setValue('   ')
    await wrapper.findAll('.form')[0].trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('显示名称不能为空')
    const patched = fetchMock.mock.calls.slice(before).some(([, init]) => (init?.method || 'GET') === 'PATCH')
    expect(patched).toBe(false)
  })

  it('saves the profile and notifies the header', async () => {
    installFetch()
    const { wrapper } = await mountPage()
    const listener = vi.fn()
    window.addEventListener('mathhub:profile-updated', listener)

    await wrapper.findAll('.form')[0].find('input').setValue('林同学 B4')
    await wrapper.findAll('.form')[0].trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('资料已更新')
    expect(listener).toHaveBeenCalled()
    expect((listener.mock.calls[0][0] as CustomEvent<string>).detail).toBe('林同学 B4')
    window.removeEventListener('mathhub:profile-updated', listener)
  })

  it('surfaces a duplicate email from the server', async () => {
    installFetch({
      patch: () => json({ message: '该邮箱已被其他账号使用。' }, 409),
    })
    const { wrapper } = await mountPage()

    await wrapper.findAll('.form')[0].trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('该邮箱已被其他账号使用')
  })

  it('blocks mismatched password confirmation before the request', async () => {
    const fetchMock = installFetch()
    const { wrapper } = await mountPage()
    const before = fetchMock.mock.calls.length

    const inputs = wrapper.findAll('.form')[1].findAll('input')
    await inputs[0].setValue('AuditPass2026!')
    await inputs[1].setValue('BrandNewPass2026!')
    await inputs[2].setValue('BrandNewPass2027!')
    await wrapper.findAll('.form')[1].trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('两次输入的新密码不一致')
    const posted = fetchMock.mock.calls.slice(before).some(([, init]) => (init?.method || 'GET') === 'POST')
    expect(posted).toBe(false)
  })

  it('reports a successful password change and clears the fields', async () => {
    installFetch()
    const { wrapper } = await mountPage()

    const inputs = wrapper.findAll('.form')[1].findAll('input')
    await inputs[0].setValue('AuditPass2026!')
    await inputs[1].setValue('BrandNewPass2026!')
    await inputs[2].setValue('BrandNewPass2026!')
    await wrapper.findAll('.form')[1].trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('密码已更新')
    expect((inputs[0].element as HTMLInputElement).value).toBe('')
  })
})
