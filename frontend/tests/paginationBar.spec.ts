import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import PaginationBar from '../src/components/PaginationBar.vue'

describe('PaginationBar', () => {
  it('shows the total and disables navigation on a single page', () => {
    const wrapper = mount(PaginationBar, { props: { total: 4, page: 0, size: 10 } })
    expect(wrapper.text()).toContain('共 4 条')
    expect(wrapper.text()).toContain('第 1 / 1 页')
    expect(wrapper.get('button').attributes('disabled')).toBeDefined()
    expect(wrapper.findAll('button')[1].attributes('disabled')).toBeDefined()
  })

  it('emits the next page when more records exist', async () => {
    const wrapper = mount(PaginationBar, { props: { total: 25, page: 0, size: 10 } })
    const buttons = wrapper.findAll('button')
    expect(buttons[0].attributes('disabled')).toBeDefined()
    expect(buttons[1].attributes('disabled')).toBeUndefined()
    await buttons[1].trigger('click')
    expect(wrapper.emitted('change')?.[0]).toEqual([1])
  })

  it('emits the previous page from the last page', async () => {
    const wrapper = mount(PaginationBar, { props: { total: 25, page: 2, size: 10 } })
    const buttons = wrapper.findAll('button')
    expect(buttons[0].attributes('disabled')).toBeUndefined()
    expect(buttons[1].attributes('disabled')).toBeDefined()
    await buttons[0].trigger('click')
    expect(wrapper.emitted('change')?.[0]).toEqual([1])
  })

  it('disables both buttons while a page is loading', () => {
    const wrapper = mount(PaginationBar, { props: { total: 25, page: 1, size: 10, disabled: true } })
    for (const button of wrapper.findAll('button')) {
      expect(button.attributes('disabled')).toBeDefined()
    }
  })
})
