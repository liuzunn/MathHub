import MarkdownIt from 'markdown-it'
import katex from 'katex'
import 'katex/dist/katex.min.css'

const markdown = new MarkdownIt({ html: false, linkify: true, breaks: true })
// Answers must not trigger remote image requests (tracking pixels); images are not needed for math.
markdown.disable('image')

const defaultLinkOpen = markdown.renderer.rules.link_open
markdown.renderer.rules.link_open = (tokens, index, options, env, self) => {
  const token = tokens[index]
  token.attrSet('target', '_blank')
  token.attrSet('rel', 'noopener noreferrer')
  return defaultLinkOpen ? defaultLinkOpen(tokens, index, options, env, self) : self.renderToken(tokens, index, options)
}

function renderMath(source: string, displayMode: boolean): string {
  try {
    return katex.renderToString(source.trim(), { displayMode, throwOnError: false, strict: 'ignore' })
  } catch {
    return '<span class="math-fallback">' + source.replace(/[&<>]/g, (ch) => ch === '&' ? '&amp;' : ch === '<' ? '&lt;' : '&gt;') + '</span>'
  }
}

/**
 * Render an assistant answer that may contain Markdown and LaTeX.
 * Raw HTML is disabled in MarkdownIt and only KaTeX-generated markup is injected,
 * so the answer cannot smuggle arbitrary HTML into the page.
 */
export function renderAnswer(source: string): string {
  if (!source) return ''
  const mathBlocks: string[] = []
  const hold = (html: string) => {
    const key = 'MHMMATH' + mathBlocks.length + 'X'
    mathBlocks.push(html)
    return key
  }

  let text = source.replace(/\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]/g, (_all, dollar, bracket) => hold(renderMath(dollar ?? bracket, true)))
  text = text.replace(/\\\((.+?)\\\)|\$([^$\n]+?)\$/g, (_all, paren, dollar) => hold(renderMath(paren ?? dollar, false)))

  let html = markdown.render(text)
  html = html.replace(/<p>\s*(MHMMATH\d+X)\s*<\/p>/g, (_all, key) => mathBlocks[Number(key.slice(7, -1))] ?? key)
  html = html.replace(/MHMMATH(\d+)X/g, (_all, index) => mathBlocks[Number(index)] ?? '')
  return html
}