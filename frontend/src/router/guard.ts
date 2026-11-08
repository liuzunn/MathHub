import type { NavigationGuard } from 'vue-router'

type GuardUser = { roles?: string[] }

/**
 * Builds the role/auth guard. The fetch implementation is injectable so the guard can be
 * unit-tested without a running API; production uses the global fetch with cookies.
 */
export function createAuthGuard(fetcher: typeof fetch = fetch): NavigationGuard {
  return async (to) => {
    const requiresAuth = to.meta.auth === true
    const requiredRole = to.meta.role as string | undefined
    if (!requiresAuth && !requiredRole) return true
    try {
      const response = await fetcher('/api/v1/me', { credentials: 'include' })
      if (!response.ok) return { path: '/login', query: { redirect: to.fullPath } }
      const user = await response.json() as GuardUser
      const roles = user.roles ?? []
      if (requiredRole) {
        return roles.includes(requiredRole) || roles.includes('admin') ? true : '/forbidden'
      }
      return true
    } catch {
      return { path: '/login', query: { redirect: to.fullPath } }
    }
  }
}
