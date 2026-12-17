// @vitest-environment jsdom
/**
 * An arm's label fades with its line as a whole. PlantUML draws a label word by word, each word its own `<text>`, and
 * wraps a long one onto further lines; only the words set within reach of the line were the arm's, so a reading faded
 * the first word or two of "a wait for the rate limit, or the worker shutting down" and left the rest at full strength.
 *
 * Over `fixtures/wrapped-case-labels.svg`, a real render (PlantUML 1.2026.3, as a portable file's picture) of
 * `fixtures/wrapped-case-labels.json`: a switch on "How did the attempt end?" with three cases, two of whose labels
 * wrap onto a second line, and a note on the step one case leads to. `fixtures/note-beside-a-case.*` is a narrow switch
 * whose first case's step has a note wide enough to reach across the next case's line.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { armLabelsOf } from '../activityArmLabels'
import { activityMapElements } from '../activityElementMapping'
import { shapeBoxOf } from '../../../lib/svgShapeBox'

const here = dirname(fileURLToPath(import.meta.url))
const context = JSON.parse(readFileSync(resolve(here, 'fixtures/wrapped-case-labels.json'), 'utf8')) as {
  entities: { artifact_id: string, artifact_type: string, display_alias: string, name: string }[]
  connections: { artifact_id: string, source: string, target: string, source_alias: string, target_alias: string,
    conn_type: string }[]
}
const picture = (): SVGSVGElement => new DOMParser().parseFromString(
  readFileSync(resolve(here, 'fixtures/wrapped-case-labels.svg'), 'utf8'), 'image/svg+xml',
).documentElement as unknown as SVGSVGElement

const NOTE = 'Written with the job\'s success, and only while this attempt is still the job\'s current one.'
const LABELS = {
  'every step done': 'finish',
  'a wait for the rate limit, or the worker shutting down': 'retry',
  'a rate limit, an outage, or a dead attempt': 'fail',
} as const

/** The words of *label* as the picture draws them: each its own text, in the order they are drawn. */
const wordsOf = (svg: SVGSVGElement, label: string): Element[] => {
  const wanted = label.split(' ')
  const texts = [...svg.querySelectorAll('text')].filter((text) => (text.textContent ?? '').trim() !== '')
  const start = texts.findIndex((_, at) => wanted.every((word, offset) => texts[at + offset]?.textContent === word))
  return start < 0 ? [] : texts.slice(start, start + wanted.length)
}

const caseTo = (target: string): string => {
  const found = context.connections.find((one) => one.conn_type === 'step-case' && one.target_alias === target)
  if (!found) throw new Error(`no case leads to ${target}`)
  return found.artifact_id
}

describe('a wrapped arm label', () => {
  it('is drawn word by word over more than one line (what the fixture stands for)', () => {
    const words = wordsOf(picture(), 'a wait for the rate limit, or the worker shutting down')
    expect(words).toHaveLength(11)
    expect(new Set(words.map((word) => word.getAttribute('y'))).size).toBe(2)
  })

  it('fades with its arm\'s line, every word of it', () => {
    const svg = picture()
    const map = activityMapElements(svg, context)
    for (const [label, target] of Object.entries(LABELS)) {
      const line = new Set(map.edges.get(caseTo(target)) ?? [])
      const missing = wordsOf(svg, label).filter((word) => !line.has(word)).map((word) => word.textContent)
      expect(missing, label).toEqual([])
    }
  })

  it('belongs to its own arm only, and a note beside a line is no arm\'s label', () => {
    const svg = picture()
    const map = activityMapElements(svg, context)
    const owners = (word: Element) => [...map.edges].filter(([, elements]) => elements.includes(word)).map(([id]) => id)
    for (const [label, target] of Object.entries(LABELS)) {
      for (const word of wordsOf(svg, label)) expect(owners(word)).toEqual([caseTo(target)])
    }
    const note = wordsOf(svg, NOTE)
    expect(note).toHaveLength(NOTE.split(' ').length)
    expect(note.filter((word) => owners(word).length > 0).map((word) => word.textContent)).toEqual([])
  })

  it('never takes a note\'s text for a label, though a line runs right beside the note', () => {
    const svg = picture()
    const [first] = wordsOf(svg, NOTE)
    const box = first ? shapeBoxOf(first) : null
    if (!box) throw new Error('the fixture draws the note')
    // A stroke set 2 units left of the note's first word: well within an arm label's reach.
    const beside = { route: new Set([{ box: { x: box.x - 2, y: box.y, width: 0, height: 40 } }]) }
    const labels = armLabelsOf(svg, new Set(), [beside])
    expect(wordsOf(svg, NOTE).filter((word) => labels.has(word)).map((word) => word.textContent)).toEqual([])
  })

  it('takes a label whole from the one word set beside the line', () => {
    const svg = picture()
    const words = wordsOf(svg, 'a wait for the rate limit, or the worker shutting down')
    const box = words[0] ? shapeBoxOf(words[0]) : null
    if (!box) throw new Error('the fixture draws the label')
    const beside = { route: new Set([{ box: { x: box.x - 3, y: box.y, width: 0, height: box.height } }]) }
    const labels = armLabelsOf(svg, new Set(), [beside])
    expect(words.filter((word) => labels.get(word) !== beside).map((word) => word.textContent)).toEqual([])
  })
})
