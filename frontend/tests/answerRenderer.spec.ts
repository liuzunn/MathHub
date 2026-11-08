import { describe, expect, it } from 'vitest'
import { renderAnswer } from '../src/utils/answerRenderer'

describe('renderAnswer', () => {
  it('returns an empty string for empty input', () => {
    expect(renderAnswer('')).toBe('')
  })

  it('renders emphasis and ordered lists', () => {
    const html = renderAnswer('**重点**\n\n1. 第一步\n2. 第二步')
    expect(html).toContain('<strong>重点</strong>')
    expect(html).toContain('<ol>')
    expect(html).toContain('<li>第一步</li>')
  })

  it('renders inline math without leaving delimiters', () => {
    const dollar = renderAnswer('公式 $a^2+b^2=c^2$ 结束')
    const paren = renderAnswer('公式 \\(x_1 + x_2\\) 结束')
    expect(dollar).toContain('class="katex"')
    expect(dollar).not.toContain('$a^2')
    expect(paren).toContain('class="katex"')
    expect(paren).not.toContain('\\(')
  })

  it('renders display math from both bracket and dollar syntax', () => {
    const bracket = renderAnswer('\\[\\frac{1}{2}\\]')
    const dollar = renderAnswer('$$\\sum_{i=1}^{n} x_i$$')
    expect(bracket).toContain('katex-display')
    expect(dollar).toContain('katex-display')
    expect(bracket).not.toContain('\\[')
    expect(dollar).not.toContain('$$')
  })

  it('disables markdown images so answers cannot trigger remote requests', () => {
    const html = renderAnswer('![tile](https://tracker.example/pixel.png)')
    expect(html).not.toContain('<img')
    expect(html).not.toContain('src=')
  })

  it('escapes raw HTML instead of injecting it', () => {
    const html = renderAnswer('<img src=x onerror="alert(1)">')
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;img')
  })

  it('opens links in a new tab with noopener', () => {
    const html = renderAnswer('[官网](https://example.com)')
    expect(html).toContain('target="_blank"')
    expect(html).toContain('rel="noopener noreferrer"')
  })
})