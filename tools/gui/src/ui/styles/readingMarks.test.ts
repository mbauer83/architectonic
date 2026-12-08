import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * The reader's marks on a rendered picture are styled once. They were the diagram page's own, scoped to its
 * stylesheet, which the portable file's reader could only have copied; a copy is a second dimming.
 */
const SRC = join(import.meta.dirname, '..', '..')
const HOME = 'ui/styles/readingMarks.css'

const styled = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
  const path = join(dir, entry.name)
  if (entry.isDirectory()) return styled(path)
  return /\.(css|vue)$/.test(entry.name) ? [path] : []
})

const styleOf = (path: string): string => {
  const text = readFileSync(path, 'utf8')
  const css = path.endsWith('.css') ? text : [...text.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join('\n')
  return css.replace(/\/\*[\s\S]*?\*\//g, '')
}

describe('the reading marks', () => {
  it('are declared in one stylesheet and nowhere else', () => {
    const declaring = styled(SRC)
      .filter((path) => /\.reading-dim\b|\[data-reading-stop\]/.test(styleOf(path)))
      .map((path) => relative(SRC, path))
    expect(declaring).toEqual([HOME])
  })

  it('are loaded with the product\'s shared styles and with the portable reader', () => {
    expect(readFileSync(join(SRC, 'ui/styles/shared.css'), 'utf8')).toContain("@import './readingMarks.css';")
    expect(readFileSync(join(SRC, 'portableReader/reader.css'), 'utf8')).toContain("@import '../ui/styles/readingMarks.css';")
  })
})
