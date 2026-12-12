import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * The flow is styled once. It was the diagram page's own, scoped to its stylesheet, which a second
 * surface could only have copied; a copy is a second speed, a second dot and a second reduced-motion rule.
 */
const SRC = join(import.meta.dirname, '..', '..')
const HOME = 'ui/styles/readingFlow.css'

const styled = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
  const path = join(dir, entry.name)
  if (entry.isDirectory()) return styled(path)
  return /\.(css|vue)$/.test(entry.name) ? [path] : []
})

/** The style a file carries: a stylesheet whole, a component's `<style>` blocks. */
const styleOf = (path: string): string => {
  const text = readFileSync(path, 'utf8')
  const css = path.endsWith('.css') ? text : [...text.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join('\n')
  return css.replace(/\/\*[\s\S]*?\*\//g, '')
}

describe('the flow style', () => {
  it('is declared in one stylesheet and nowhere else', () => {
    const declaring = styled(SRC)
      .filter((path) => /\.reading-flow\b|@keyframes\s+reading-(flow|pulse)/.test(styleOf(path)))
      .map((path) => relative(SRC, path))
    expect(declaring).toEqual([HOME])
  })

  it('is loaded with the product\'s shared styles', () => {
    expect(readFileSync(join(SRC, 'ui/styles/shared.css'), 'utf8')).toContain("@import './readingFlow.css';")
  })

  it('counts a line\'s dots from the start the line names, and is not drawn at all under reduced motion', () => {
    const css = styleOf(join(SRC, HOME))
    expect(css).toMatch(/to\s*\{\s*stroke-dashoffset:\s*var\(--reading-flow-start, 0px\)/)
    expect(css).toMatch(/prefers-reduced-motion: reduce\)\s*\{\s*\.reading-flow\s*\{\s*display:\s*none;\s*\}/)
  })
})
