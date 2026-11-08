import { chromium } from 'playwright'

export const baseUrl = process.env.MATHHUB_WEB_URL || 'http://localhost:5173'
export const apiBaseUrl = process.env.MATHHUB_API_URL || 'http://localhost:8080'

const accountSpecs = {
  student: ['MATHHUB_STUDENT_USER', 'MATHHUB_STUDENT_PASSWORD'],
  teacher: ['MATHHUB_TEACHER_USER', 'MATHHUB_TEACHER_PASSWORD'],
  admin: ['MATHHUB_ADMIN_USER', 'MATHHUB_ADMIN_PASSWORD'],
}

export function account(role) {
  const [userKey, passwordKey] = accountSpecs[role]
  return { username: process.env[userKey] || '', password: process.env[passwordKey] || '' }
}

export function hasAccount(role) {
  const value = account(role)
  return Boolean(value.username && value.password)
}

/**
 * Uses an installed Playwright Chromium when available and falls back to the system
 * Edge channel on machines that only have Edge (the current Windows demo box).
 */
export async function launchBrowser() {
  const channel = process.env.MATHHUB_BROWSER_CHANNEL
  if (channel) return chromium.launch({ channel })
  try {
    return await chromium.launch()
  } catch (error) {
    console.warn('[e2e] bundled Chromium unavailable, falling back to Edge:', String(error).split('\n')[0])
    return chromium.launch({ channel: 'msedge' })
  }
}

export async function login(page, role) {
  const { username, password } = account(role)
  if (!username || !password) throw new Error(`缺少 ${role} 账号环境变量`)
  await page.goto(baseUrl + '/login', { waitUntil: 'domcontentloaded' })
  await page.locator('#login-username').fill(username)
  await page.locator('#login-password').fill(password)
  await page.getByRole('button', { name: '登录' }).click()
  await page.waitForURL((url) => !url.pathname.startsWith('/login'), { timeout: 20000 })
  await page.waitForTimeout(400)
}

export function courseId() {
  return process.env.MATHHUB_COURSE_ID || '4'
}
