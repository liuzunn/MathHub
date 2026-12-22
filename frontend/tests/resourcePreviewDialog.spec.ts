import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ResourcePreviewDialog from '../src/components/ResourcePreviewDialog.vue'

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
}

function installTextPreview() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    if (String(input).endsWith('/api/v1/resources/5/text')) {
      return json({ id: 5, title: '第一讲 线性规划', mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', chunks: [{ locatorType: 'paragraph', locatorValue: '1', text: '目标函数与约束条件' }] })
    }
    return new Response(null, { status: 404 })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.body.className = ''
  document.body.innerHTML = ''
})

describe('ResourcePreviewDialog', () => {
  it('locks body scroll only while open and renders DOCX text preview', async () => {
    const fetchMock = installTextPreview()
    const wrapper = mount(ResourcePreviewDialog, { props: { resource: null }, attachTo: document.body })
    expect(document.body.classList.contains('mh-preview-open')).toBe(false)

    await wrapper.setProps({ resource: { id: 5, title: '第一讲 线性规划', mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' } })
    await flushPromises()
    await flushPromises()

    expect(document.body.classList.contains('mh-preview-open')).toBe(true)
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/resources/5/text', { credentials: 'include' })
    expect(document.body.textContent).toContain('目标函数与约束条件')
    expect(document.activeElement?.classList.contains('preview-close')).toBe(true)

    document.querySelector<HTMLButtonElement>('.preview-close')!.click()
    await flushPromises()
    expect(wrapper.emitted('close')).toBeTruthy()
    expect(document.body.classList.contains('mh-preview-open')).toBe(false)
    await wrapper.setProps({ resource: null })
    await flushPromises()
    expect(document.querySelector('[role="dialog"]')).toBeNull()
    wrapper.unmount()
  })

  it('shows citation context and excerpt for a cited resource', async () => {
    installTextPreview()
    const wrapper = mount(ResourcePreviewDialog, {
      props: {
        resource: { id: 5, title: '第一讲 线性规划', mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' },
        context: '段落 3',
        excerpt: '线性规划的标准形要求目标函数最大化。',
      },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.textContent).toContain('引用位置：段落 3')
    expect(document.body.textContent).toContain('引用片段')
    expect(document.body.textContent).toContain('目标函数最大化')
    wrapper.unmount()
  })
})
