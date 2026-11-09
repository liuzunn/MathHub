import fs from 'node:fs'
import path from 'node:path'
import { apiBaseUrl, baseUrl, courseId, hasAccount, launchBrowser, login } from './lib.mjs'

const browser = await launchBrowser()
const results = []
const artifacts = path.resolve(import.meta.dirname, '../test-results')
fs.mkdirSync(artifacts, { recursive: true })

function record(name, status, detail = '') {
  results.push({ name, status, detail })
  const label = status === 'pass' ? 'PASS' : status === 'skip' ? 'SKIP' : 'FAIL'
  console.log(`${label.padEnd(4)} ${name}${detail ? ' — ' + detail : ''}`)
}

async function run(name, role, action) {
  if (role && !hasAccount(role)) {
    record(name, 'skip', `缺少 ${role.toUpperCase()} 账号环境变量`)
    return
  }
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    reducedMotion: 'reduce',
    locale: 'zh-CN',
  })
  const page = await context.newPage()
  page.setDefaultTimeout(15000)
  try {
    if (role) await login(page, role)
    const outcome = await action(page)
    if (outcome === 'skip') record(name, 'skip', '当前数据不满足前置条件')
    else record(name, 'pass', typeof outcome === 'string' ? outcome : '')
  } catch (error) {
    const file = path.join(artifacts, name.replace(/[^\w-]+/g, '-') + '.png')
    await page.screenshot({ path: file, fullPage: true }).catch(() => {})
    record(name, 'fail', `${String(error).split('\n')[0].slice(0, 180)} (${file})`)
  } finally {
    await context.close()
  }
}

await run('assistant-suggestions', 'student', async (page) => {
  page.on('dialog', (dialog) => dialog.accept())
  await page.goto(baseUrl + '/student/assistant', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(800)
  // Existing conversations open automatically, so create a fresh empty session first.
  await page.getByRole('button', { name: '＋ 新建' }).click()
  await page.waitForTimeout(700)
  const count = await page.locator('.suggestion').count()
  if (count < 3) throw new Error(`建议问题只有 ${count} 条`)
  await page.getByRole('button', { name: '清空会话' }).click()
  await page.waitForTimeout(700)
  return `${count} 条，清理临时会话`
})

await run('assistant-answer-render', 'student', async (page) => {
  await page.goto(baseUrl + '/student/assistant', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1000)
  const target = await page.evaluate(async () => {
    const sessions = await (await fetch('/api/v1/chat/sessions', { credentials: 'include' })).json()
    for (let index = 0; index < sessions.length; index += 1) {
      const conversation = await (await fetch(`/api/v1/chat/sessions/${sessions[index].id}`, { credentials: 'include' })).json()
      const message = conversation.messages.find((item) => item.role === 'assistant' && /\\\[|\\\(/.test(item.content))
      if (message) return { index, title: sessions[index].title }
    }
    return null
  })
  if (!target) return 'skip'
  await page.locator('.session-item').nth(target.index).click()
  await page.waitForTimeout(800)
  const answer = page.locator('.message.assistant').last()
  const text = await answer.innerText()
  if (text.includes('\\[') || text.includes('\\(')) throw new Error('回答中仍有 LaTeX 定界符')
  const katex = await answer.locator('.katex').count()
  if (!katex) throw new Error('含 LaTeX 的回答未生成 KaTeX 节点')
  return `${target.title}：KaTeX ${katex} 节点，无残留定界符`
})

await run('assistant-clear-session', 'student', async (page) => {
  page.on('dialog', (dialog) => dialog.accept())
  await page.goto(baseUrl + '/student/assistant', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(900)
  const before = await page.locator('.session-item').count()
  await page.getByRole('button', { name: '＋ 新建' }).click()
  await page.waitForTimeout(700)
  const created = await page.locator('.session-item').count()
  if (created !== before + 1) throw new Error(`新建会话后数量异常：${before} -> ${created}`)
  await page.getByRole('button', { name: '清空会话' }).click()
  await page.waitForTimeout(900)
  const after = await page.locator('.session-item').count()
  if (after !== before) throw new Error(`清空会话后数量异常：${before} -> ${after}`)
  return `${before} → ${created} → ${after}`
})

await run('competition-year-filter', null, async (page) => {
  await page.goto(baseUrl + '/competitions/cmcm', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(900)
  const total = await page.locator('.catalogue-item').count()
  if (!total) return 'skip'
  await page.getByRole('button', { name: '2024', exact: true }).click()
  await page.waitForTimeout(250)
  const filtered = await page.locator('.catalogue-item').count()
  if (filtered >= total || filtered === 0) throw new Error(`年份筛选无效：${total} -> ${filtered}`)
  return `${total} -> ${filtered}`
})

await run('competition-type-filter', null, async (page) => {
  await page.goto(baseUrl + '/competitions/cmcm', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(900)
  if (!(await page.locator('.catalogue-item').count())) return 'skip'
  await page.getByRole('button', { name: '2024', exact: true }).click()
  await page.waitForTimeout(250)
  const afterYear = await page.locator('.catalogue-item').count()
  await page.getByRole('button', { name: '优秀论文', exact: true }).click()
  await page.waitForTimeout(250)
  const afterType = await page.locator('.catalogue-item').count()
  if (afterType >= afterYear) throw new Error(`类型筛选无效：${afterYear} -> ${afterType}`)
  return `${afterYear} -> ${afterType}`
})

await run('resource-withdraw-confirm', 'teacher', async (page) => {
  await page.goto(baseUrl + '/teacher/resources', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1100)
  const withdraw = page.getByRole('button', { name: '撤回', exact: true })
  if (!(await withdraw.count())) return 'skip'
  const publishedBefore = await page.locator('.badge.published').count()
  await withdraw.first().click()
  await page.waitForTimeout(300)
  if (!(await page.locator('.modal').isVisible())) throw new Error('未出现二次确认弹窗')
  await page.getByRole('button', { name: '取消', exact: true }).click()
  await page.waitForTimeout(300)
  const publishedAfter = await page.locator('.badge.published').count()
  if (publishedAfter !== publishedBefore) throw new Error('取消后资源状态发生变化')
  return `已发布 ${publishedBefore} 份保持不变`
})

await run('resource-dropzone', 'teacher', async (page) => {
  await page.goto(baseUrl + '/teacher/resources', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1000)
  const fixture = fixtureBase64('sample.pdf')
  const handle = await page.evaluateHandle((content) => {
    const bytes = Uint8Array.from(atob(content), (char) => char.charCodeAt(0))
    const transfer = new DataTransfer()
    transfer.items.add(new File([bytes], '拖放回归.pdf', { type: 'application/pdf' }))
    return transfer
  }, fixture)
  await page.locator('.dropzone').dispatchEvent('drop', { dataTransfer: handle })
  await page.waitForTimeout(300)
  const text = await page.locator('.dropzone').innerText()
  if (!text.includes('拖放回归.pdf')) throw new Error('拖放后未显示文件名')
  return '拖放 PDF 被接受'
})

await run('resource-preview-dialog', 'teacher', async (page) => {
  await page.goto(baseUrl + '/teacher/resources', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1100)
  const preview = page.getByRole('button', { name: '预览', exact: true })
  if (!(await preview.count())) return 'skip'
  await preview.first().click()
  await page.waitForTimeout(800)
  if (!(await page.locator('.preview-dialog').isVisible())) throw new Error('预览弹窗未打开')
  const frame = await page.locator('.preview-dialog iframe').count()
  await page.getByRole('button', { name: '关闭预览' }).click()
  await page.waitForTimeout(200)
  return `iframe=${frame}`
})

await run('admin-audit-tab', 'admin', async (page) => {
  await page.goto(baseUrl + '/admin', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(900)
  await page.getByRole('button', { name: /审计日志/ }).click()
  await page.waitForTimeout(900)
  const rows = await page.locator('.audit-table tbody tr').count()
  const empty = await page.locator('.audit-block .dash-empty').count()
  if (!rows && !empty) throw new Error('审计页既无记录也无空状态')
  return `${rows} 条记录`
})

await run('admin-self-protection', 'admin', async (page) => {
  await page.goto(baseUrl + '/admin', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1000)
  const me = await page.evaluate(async () => {
    const response = await fetch('/api/v1/me', { credentials: 'include' })
    return response.ok ? (await response.json()).username : ''
  })
  const row = page.locator('tr', { hasText: `@${me}` }).first()
  if (!(await row.count())) return 'skip'
  const button = row.getByRole('button', { name: '停用', exact: true })
  if (!(await button.isDisabled())) throw new Error('自己的停用按钮未禁用')
  return `当前账号 @${me} 的停用按钮已禁用`
})

await run('pagination-legacy-and-envelope', 'student', async (page) => {
  await page.goto(baseUrl + '/courses', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(700)
  const result = await page.evaluate(async () => {
    const legacy = await fetch('/api/v1/courses', { credentials: 'include' })
    const legacyBody = await legacy.json()
    const paged = await fetch('/api/v1/courses?page=0&size=10', { credentials: 'include' })
    const pagedBody = await paged.json()
    return {
      legacyOk: legacy.ok,
      legacyIsArray: Array.isArray(legacyBody),
      pagedOk: paged.ok,
      pagedHasItems: Array.isArray(pagedBody.items),
      total: pagedBody.total,
      page: pagedBody.page,
      size: pagedBody.size,
    }
  })
  if (!result.legacyOk || !result.legacyIsArray) throw new Error('旧调用未返回数组')
  if (!result.pagedOk || !result.pagedHasItems) throw new Error('分页调用未返回 envelope')
  if (result.page !== 0 || result.size !== 10) throw new Error(`回显异常：${result.page}/${result.size}`)
  return `legacy array；paged total=${result.total}`
})

await run('pagination-stable-pages', 'student', async (page) => {
  await page.goto(baseUrl + '/courses', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(700)
  const data = await page.evaluate(async (course) => {
    const fetchPage = async (target) => {
      const response = await fetch(`/api/v1/courses/${course}/resources?page=${target}&size=2`, { credentials: 'include' })
      return response.json()
    }
    return { first: await fetchPage(0), second: await fetchPage(1) }
  }, courseId())
  const { first, second } = data
  if (!Array.isArray(first.items) || !Array.isArray(second.items)) throw new Error('响应不是分页 envelope')
  if (first.total !== second.total) throw new Error(`两页 total 不一致：${first.total}/${second.total}`)
  if (first.total < 1) return 'skip'
  const ids = [...first.items, ...second.items].map((item) => item.id)
  if (new Set(ids).size !== ids.length) throw new Error('两页存在重复条目')
  if (ids.length !== Math.min(first.total, 4)) throw new Error(`并集数量异常：${ids.length}/${first.total}`)
  return `total=${first.total}，两页无重复`
})

await run('pagination-ui-total', 'student', async (page) => {
  await page.goto(baseUrl + '/courses', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(900)
  const bar = page.locator('.pagination')
  if (!(await bar.count())) return 'skip'
  const text = await bar.innerText()
  if (!/共 \d+ 条/.test(text)) throw new Error(`未显示总数：${text}`)
  if (!/第 1 \/ \d+ 页/.test(text)) throw new Error(`未显示页码：${text}`)
  return text.replace(/\n/g, ' | ')
})

await run('pagination-session-list', 'student', async (page) => {
  await page.goto(baseUrl + '/student/assistant', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(700)
  const data = await page.evaluate(async () => {
    const legacy = await fetch('/api/v1/chat/sessions', { credentials: 'include' })
    const legacyBody = await legacy.json()
    const paged = await fetch('/api/v1/chat/sessions?page=0&size=1', { credentials: 'include' })
    const pagedBody = await paged.json()
    return { legacyIsArray: Array.isArray(legacyBody), paged: pagedBody, total: pagedBody.total, size: pagedBody.size }
  })
  if (!data.legacyIsArray) throw new Error('会话旧调用未返回数组')
  if (!Array.isArray(data.paged.items)) throw new Error('会话分页未返回 envelope')
  if (data.size !== 1) throw new Error(`size 回显异常：${data.size}`)
  return `legacy array；paged total=${data.total}`
})

await run('pagination-admin-users', 'admin', async (page) => {
  const data = await page.evaluate(async () => {
    const legacy = await fetch('/api/v1/admin/users', { credentials: 'include' })
    const legacyBody = await legacy.json()
    const paged = await fetch('/api/v1/admin/users?page=0&size=3', { credentials: 'include' })
    const pagedBody = await paged.json()
    return { legacyIsArray: Array.isArray(legacyBody), paged: pagedBody, size: pagedBody.size }
  })
  if (!data.legacyIsArray) throw new Error('用户旧调用未返回数组')
  if (!Array.isArray(data.paged.items) || data.paged.items.length > 3) throw new Error('用户分页 items 异常')
  if (data.size !== 3) throw new Error(`size 回显异常：${data.size}`)
  return `total=${data.paged.total}，本页 ${data.paged.items.length} 人`
})

await run('pagination-competition-filter-total', null, async (page) => {
  const response = await page.request.get(baseUrl + '/api/v1/competitions/cmcm/items?year=2024&type=paper&page=0&size=1')
  if (!response.ok()) throw new Error(`HTTP ${response.status()}`)
  const body = await response.json()
  if (!Array.isArray(body.items) || body.total < 1) throw new Error('筛选后的分页 envelope 异常')
  if (body.items.some((item) => item.year !== 2024 || item.itemType !== 'paper')) {
    throw new Error('筛选条件未生效')
  }
  return `total=${body.total}，items=${body.items.length}`
})

await run('legacy-pagination-metric', 'admin', async (page) => {
  await page.request.get(baseUrl + '/api/v1/courses')
  const response = await page.request.get(apiBaseUrl + '/actuator/metrics/mathhub.pagination.legacy')
  if (!response.ok()) throw new Error(`指标端点 HTTP ${response.status()}`)
  const body = await response.json()
  const endpoints = body.availableTags?.find((tag) => tag.tag === 'endpoint')?.values ?? []
  if (!endpoints.includes('GET /api/v1/courses')) throw new Error('指标未记录课程 legacy 调用')
  return `${body.measurements?.[0]?.value ?? 0} 次 legacy 调用`
})

await run('search-grouped-results', 'student', async (page) => {
  await page.goto(baseUrl + '/search?q=' + encodeURIComponent('双端'), { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1000)
  const summary = await page.locator('.summary').innerText()
  if (!/显示 \d+ 条结果/.test(summary)) throw new Error(`搜索摘要异常：${summary}`)
  const panels = await page.locator('.panel').count()
  if (panels < 2) throw new Error(`搜索页分组不足：${panels}`)

  const tool = await page.evaluate(async () => {
    const response = await fetch('/api/v1/search?q=Python&type=tool&limit=5', { credentials: 'include' })
    return response.json()
  })
  if (!Array.isArray(tool.tools) || !tool.tools.length) throw new Error('类型过滤未返回工具结果')
  if (tool.courses.length || tool.resources.length) throw new Error('类型过滤泄漏其它分组')
  return `${summary}，panels=${panels}，tools=${tool.tools.length}`
})

await run('latest-resources', 'student', async (page) => {
  await page.goto(baseUrl + '/', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1000)
  const rows = await page.evaluate(async () => {
    const response = await fetch('/api/v1/resources/latest?limit=5', { credentials: 'include' })
    return response.json()
  })
  if (!Array.isArray(rows) || rows.length > 5) throw new Error('最新资料返回异常')
  if (rows.some((row) => !row.courseId || !row.title)) throw new Error('最新资料字段缺失')
  const cards = await page.locator('.latest-card').count()
  if (rows.length && cards !== rows.length) throw new Error(`首页卡片数量不一致：${cards}/${rows.length}`)
  return `${rows.length} 条，首页卡片 ${cards}`
})

await run('directory-course-filter', 'student', async (page) => {
  await page.goto(baseUrl + '/courses', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(900)
  const before = await page.locator('.grid .item').count()
  await page.locator('.directory-filters input').fill('双端')
  await page.waitForTimeout(900)
  const filtered = await page.locator('.grid .item').count()
  const countText = await page.locator('.directory-count').innerText()
  if (!/共 \d+ 条/.test(countText)) throw new Error('目录总数未显示')
  if (filtered > before) throw new Error('筛选后条目增加')
  await page.locator('.directory-filters input').fill('不存在的课程关键词')
  await page.waitForTimeout(900)
  const none = await page.locator('.grid .item').count()
  if (none !== 0) throw new Error(`无结果筛选仍显示 ${none} 条`)
  return `${before} -> ${filtered} -> ${none}，${countText}`
})

await run('resource-manager-pagination', 'teacher', async (page) => {
  await page.goto(baseUrl + '/teacher/resources', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1200)
  const bar = await page.locator('.pagination').innerText()
  if (!/共 \d+ 条/.test(bar)) throw new Error(`资源分页条异常：${bar}`)
  const rows = await page.locator('.resource-item').count()
  if (!rows) throw new Error('资源列表为空')
  await page.locator('.search-input').fill('不存在的资源关键词')
  await page.waitForTimeout(800)
  if (await page.locator('.resource-item').count()) throw new Error('资源筛选未生效')
  return `${rows} 行，${bar.split('\n')[0]}`
})

await run('search-wildcard-is-literal', 'student', async (page) => {
  const body = await page.evaluate(async () => {
    const response = await fetch('/api/v1/search?q=%25', { credentials: 'include' })
    return response.json()
  })
  if (!Array.isArray(body.competitions) || !Array.isArray(body.tools)) throw new Error('搜索响应结构异常')
  if (body.competitions.length || body.tools.length) {
    throw new Error('通配符没有被转义：' + JSON.stringify({ competitions: body.competitions.length, tools: body.tools.length }))
  }
  return '字面量 % 不匹配公开目录'
})

await run('search-requires-login', null, async (page) => {
  await page.goto(baseUrl + '/search?q=MathHub', { waitUntil: 'domcontentloaded' })
  await page.waitForURL((url) => url.pathname === '/login', { timeout: 15000 })
  return '匿名访问跳转登录'
})

await run('account-profile-update', 'student', async (page) => {
  await page.goto(baseUrl + '/settings', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(900)
  const nameInput = page.locator('.form input').first()
  const original = await nameInput.inputValue()
  if (!original) throw new Error('资料表单未加载显示名称')
  const updated = original + '·E2E'
  await nameInput.fill(updated)
  await page.locator('.form').first().getByRole('button', { name: '保存资料' }).click()
  await page.waitForTimeout(900)
  const notice = await page.locator('.form-message.ok').first().innerText().catch(() => '')
  if (!notice.includes('资料已更新')) throw new Error(`未提示保存成功：${notice}`)
  const header = await page.locator('.app-header .workspace').innerText()
  if (!header.includes(updated)) throw new Error(`头部未同步新显示名：${header}`)
  await nameInput.fill(original)
  await page.locator('.form').first().getByRole('button', { name: '保存资料' }).click()
  await page.waitForTimeout(900)
  const restored = await page.locator('.app-header .workspace').innerText()
  if (!restored.includes(original)) throw new Error(`显示名未恢复：${restored}`)
  return `${original} → ${updated} → 恢复`
})

await run('account-password-validation', 'student', async (page) => {
  await page.goto(baseUrl + '/settings', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(800)
  const form = page.locator('.form').nth(1)
  const inputs = form.locator('input')
  await inputs.nth(0).fill('AuditPass2026!')
  await inputs.nth(1).fill('BrandNewPass2026!')
  await inputs.nth(2).fill('BrandNewPass2027!')
  await form.getByRole('button', { name: '更新密码' }).click()
  await page.waitForTimeout(400)
  const message = await form.locator('.form-message.error').innerText().catch(() => '')
  if (!message.includes('不一致')) throw new Error(`未提示两次输入不一致：${message}`)
  if (await page.locator('.form-message.ok').count()) throw new Error('校验失败却提示成功')
  return message.trim()
})

await run('admin-course-authorization', 'admin', async (page) => {
  await page.goto(baseUrl + '/admin/courses', { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(1000)
  const row = page.locator('.course-row').first()
  if (!(await row.count())) throw new Error('课程授权列表为空')
  const rowText = await row.innerText()
  const ownerMatch = rowText.match(/负责人\s*([^（(]+)[（(]/)
  const currentOwner = ownerMatch ? ownerMatch[1].trim() : ''
  if (!currentOwner) throw new Error(`未能解析当前负责人：${rowText.replace(/\n/g, ' ')}`)

  await row.click()
  await page.waitForTimeout(700)
  if (!(await page.locator('.member-list li').count())) throw new Error('成员列表为空')

  const ownerSelect = page.locator('.owner-row select')
  const target = await ownerSelect.evaluate((element, skip) => {
    const option = [...element.options].find(
      (candidate) => candidate.value && !candidate.textContent.includes(skip))
    return option ? { value: option.value, text: option.textContent.trim() } : null
  }, currentOwner)
  if (!target) throw new Error('没有可切换的教师候选')

  const saveOwner = page.locator('.owner-row button')
  if (!(await saveOwner.isDisabled())) throw new Error('未选择教师时变更按钮应为禁用')

  await ownerSelect.selectOption(target.value)
  await saveOwner.click()
  await page.waitForTimeout(1000)
  const switched = await page.locator('.detail-panel .panel-head p').innerText()
  if (switched.includes(currentOwner)) throw new Error(`负责人未切换：${switched}`)

  const revert = await ownerSelect.evaluate((element, name) => {
    const option = [...element.options].find((candidate) => candidate.textContent.includes(name))
    return option ? option.value : ''
  }, currentOwner)
  if (!revert) throw new Error('未找到原负责人选项，请手动恢复')
  await ownerSelect.selectOption(revert)
  await saveOwner.click()
  await page.waitForTimeout(1000)
  const restored = await page.locator('.detail-panel .panel-head p').innerText()
  if (!restored.includes(currentOwner)) throw new Error(`负责人未恢复：${restored}`)
  return `${currentOwner} → ${target.text} → 恢复`
})

await run('login-throttle', null, async (page) => {
  await page.goto(baseUrl + '/login', { waitUntil: 'domcontentloaded' })
  const username = `e2e-${Date.now()}`
  let message = ''
  for (let attempt = 0; attempt < 6; attempt++) {
    await page.locator('#login-username').fill(username)
    await page.locator('#login-password').fill('definitely-wrong-password')
    await page.getByRole('button', { name: '登录' }).click()
    await page.waitForTimeout(450)
    message = await page.locator('.login-error').innerText().catch(() => '')
  }
  if (!message.includes('频繁')) throw new Error(`第 6 次未返回限速提示：${message.slice(0, 60)}`)
  return message.slice(0, 30)
})

function fixtureBase64(name) {
  return fs.readFileSync(path.resolve(import.meta.dirname, 'fixtures', name)).toString('base64')
}

await browser.close()

const failed = results.filter((result) => result.status === 'fail')
const passed = results.filter((result) => result.status === 'pass')
const skipped = results.filter((result) => result.status === 'skip')
console.log(`\n${passed.length} passed, ${failed.length} failed, ${skipped.length} skipped (${baseUrl}, course ${courseId()})`)
process.exitCode = failed.length ? 1 : 0