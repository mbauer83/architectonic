// @vitest-environment jsdom
/**
 * In view mode the rendered picture marks each draft with the same quiet "d" the edit canvas draws, in
 * its drawing's top right corner, once however often the page reads the picture, and hidden from a
 * reader, who hears "draft" from the element's own name instead.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref, shallowRef } from 'vue'
import type { DiagramContext } from '../../../domain'
import type { DiagramEditing } from '../useDiagramEditing'
import { useDiagramDrafts } from '../useDiagramDrafts'

const SVG = 'http://www.w3.org/2000/svg'
afterEach(() => { document.body.innerHTML = ''; vi.restoreAllMocks() })

describe('the draft marker in view mode', () => {
  it('writes one "d" into each draft\'s drawing, top right, and none into the rest', async () => {
    const picture = document.createElementNS(SVG, 'svg')
    document.body.appendChild(picture)
    const drawing = (id: string) => {
      const group = document.createElementNS(SVG, 'g')
      group.setAttribute('id', id)
      picture.appendChild(group)
      return group
    }
    const draft = drawing('draft')
    const done = drawing('done')
    Object.defineProperty(SVGElement.prototype, 'getBBox', {
      configurable: true, value: () => ({ x: 10, y: 20, width: 100, height: 40 }),
    })
    const context = ref({
      entities: [{ artifact_id: 'BOB@1.a.note', status: 'draft' }, { artifact_id: 'BOB@2.b.kept', status: 'active' }],
    } as unknown as DiagramContext)
    const nodeElements = shallowRef<ReadonlyMap<string, readonly Element[]>>(new Map())
    const editing = { session: { state: ref(null), geometry: ref(null) } } as unknown as DiagramEditing
    const scope = effectScope()
    scope.run(() => useDiagramDrafts({ context, editing, nodeElements }))
    nodeElements.value = new Map([['BOB@1.a.note', [draft]], ['BOB@2.b.kept', [done]]])
    await nextTick()
    nodeElements.value = new Map(nodeElements.value)
    await nextTick()
    const marks = [...picture.querySelectorAll('[data-draft-mark]')]
    expect(marks.map((mark) => [mark.parentElement?.id, mark.textContent, mark.getAttribute('x'), mark.getAttribute('y')]))
      .toEqual([['draft', 'd', '106', '33']])
    expect(marks[0]?.getAttribute('aria-hidden')).toBe('true')
    scope.stop()
    Reflect.deleteProperty(SVGElement.prototype, 'getBBox')
  })

  /**
   * An activity step is drawn as its box and one sentinel link per word of its label, and a sequence
   * participant as its head, its foot and its name twice: each was marked once per drawing, so grey
   * "d"s stood over the label's own letters. One mark per element, and never over any text.
   */
  it('marks an element drawn in many pieces once, clear of every text in the picture', async () => {
    const picture = document.createElementNS(SVG, 'svg')
    document.body.appendChild(picture)
    const boxes = new Map<Element, { x: number; y: number; width: number; height: number }>()
    const drawn = (tag: string, box: { x: number; y: number; width: number; height: number }, text = '') => {
      const element = document.createElementNS(SVG, tag)
      element.textContent = text
      boxes.set(element, box)
      return element
    }
    // "Select entities & connections to promote": the box, then each word in its own link.
    const step = drawn('rect', { x: 107, y: 121, width: 195, height: 48 })
    picture.appendChild(step)
    const words = [
      [117, 132, 37, 'Select'], [158, 132, 45, 'entities'], [206, 132, 9, '&'], [219, 132, 72, 'connections'],
      [117, 146, 12, 'to'], [133, 146, 51, 'promote'],
    ] as const
    const links = words.map(([x, y, width, word]) => {
      const link = document.createElementNS(SVG, 'a')
      link.appendChild(drawn('text', { x, y, width, height: 14 }, word))
      boxes.set(link, { x, y, width, height: 14 })
      picture.appendChild(link)
      return link
    })
    // A lane heading drawn as its text alone, right up to the drawing's own corner.
    const lane = document.createElementNS(SVG, 'a')
    lane.appendChild(drawn('text', { x: 60, y: 40, width: 150, height: 20 }, 'Author / AI Agent'))
    boxes.set(lane, { x: 60, y: 40, width: 150, height: 20 })
    picture.appendChild(lane)
    Object.defineProperty(SVGElement.prototype, 'getBBox', {
      configurable: true,
      value(this: Element) { return boxes.get(this) ?? { x: 0, y: 0, width: 0, height: 0 } },
    })
    const context = ref({
      entities: [{ artifact_id: 'ACT@1.a.step', status: 'draft' }, { artifact_id: 'ACT@1.b.lane', status: 'draft' }],
    } as unknown as DiagramContext)
    const nodeElements = shallowRef<ReadonlyMap<string, readonly Element[]>>(new Map())
    const editing = { session: { state: ref(null), geometry: ref(null) } } as unknown as DiagramEditing
    const scope = effectScope()
    scope.run(() => useDiagramDrafts({ context, editing, nodeElements }))
    nodeElements.value = new Map([['ACT@1.a.step', [step, ...links]], ['ACT@1.b.lane', [lane]]])
    await nextTick()
    const marks = [...picture.querySelectorAll('[data-draft-mark]')]
    expect(marks).toHaveLength(2)
    const texts = [...picture.querySelectorAll('text:not([data-draft-mark])')].map((text) => boxes.get(text)!)
    for (const mark of marks) {
      const x = Number(mark.getAttribute('x'))
      const y = Number(mark.getAttribute('y'))
      const anchor = mark.getAttribute('text-anchor')
      // The mark's own box: one glyph, 9 units tall, ending at its baseline.
      const left = anchor === 'end' ? x - 6 : x
      const markBox = { left, right: left + 6, top: y - 9, bottom: y }
      for (const text of texts) {
        const apart = markBox.right <= text.x || text.x + text.width <= markBox.left
          || markBox.bottom <= text.y || text.y + text.height <= markBox.top
        expect(apart, `mark at ${x},${y} over text at ${text.x},${text.y}`).toBe(true)
      }
    }
    scope.stop()
    Reflect.deleteProperty(SVGElement.prototype, 'getBBox')
  })
})
