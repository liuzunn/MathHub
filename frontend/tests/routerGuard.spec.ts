import { describe, expect, it, vi } from 'vitest'
import { createAuthGuard } from '../src/router/guard'

type GuardTarget = { meta: Record<string, unknown>; fullPath: string }

function target(meta: Record<string, unknown> = {}, fullPath = '/target'): GuardTarget {
  return { meta, fullPath }
}

function jsonResponse(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function runGuard(fetcher: typeof fetch, to: GuardTarget) {
  const guard = createAuthGuard(fetcher) as unknown as (route: GuardTarget) => Promise<unknown>
  return guard(to)
}

describe('createAuthGuard', () => {
  it('lets public routes through without fetching', async () => {
    const fetcher = vi.fn<typeof fetch>()
    expect(await runGuard(fetcher, target({}, '/competitions'))).toBe(true)
    expect(fetcher).not.toHaveBeenCalled()
  })

  it('redirects unauthenticated visitors to login with the original path', async () => {
    const fetcher = vi.fn<typeof fetch>(async () => jsonResponse(401))
    expect(await runGuard(fetcher, target({ auth: true }, '/graph'))).toEqual({
      path: '/login',
      query: { redirect: '/graph' },
    })
  })

  it('sends a student away from teacher routes', async () => {
    const fetcher = vi.fn<typeof fetch>(async () => jsonResponse(200, { roles: ['student'] }))
    expect(await runGuard(fetcher, target({ role: 'teacher' }, '/teacher/resources'))).toBe('/forbidden')
  })

  it('allows the required role', async () => {
    const fetcher = vi.fn<typeof fetch>(async () => jsonResponse(200, { roles: ['student', 'teacher'] }))
    expect(await runGuard(fetcher, target({ role: 'teacher' }, '/teacher'))).toBe(true)
  })

  it('lets administrators through role-specific routes', async () => {
    const fetcher = vi.fn<typeof fetch>(async () => jsonResponse(200, { roles: ['admin'] }))
    expect(await runGuard(fetcher, target({ role: 'admin' }, '/admin'))).toBe(true)
    expect(await runGuard(fetcher, target({ role: 'teacher' }, '/teacher'))).toBe(true)
  })

  it('treats network failures as unauthenticated', async () => {
    const fetcher = vi.fn<typeof fetch>(async () => {
      throw new Error('offline')
    })
    expect(await runGuard(fetcher, target({ auth: true }, '/courses/4'))).toEqual({
      path: '/login',
      query: { redirect: '/courses/4' },
    })
  })
})
