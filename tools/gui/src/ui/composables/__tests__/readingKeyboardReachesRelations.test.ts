// @vitest-environment jsdom
/**
 * On the diagram page, as in a portable file's reader (`readingKeyboard`), the arrows move among the elements only.
 * From a focused element `R` steps through that element's relations (`Shift`+`R` backwards), each announced by its
 * relation words, its other end and its place; on a relation `Enter` selects it as a press on its line does, `F`
 * frames its line, and `Esc` returns to the element.
 */
import { describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import type { Extent } from '../../../domain/layout/geometry'
import type { ReachedLine } from '../../lib/readingKeyboard'
import { useReadingKeyboard } from '../useReadingKeyboard'

const SVG = 'http://www.w3.org/2000/svg'
type Relation = {
  artifact_id: string, conn_type: string, source: string, target: string, source_name: string, target_name: string,
}

/** A drawn group at (*x*, *y*), whose box the keyboard reads: jsdom lays nothing out. */
const drawn = (x: number, y: number): SVGGElement => {
  const group = document.createElementNS(SVG, 'g')
  Object.assign(group, { getBBox: () => ({ x, y, width: 40, height: 20 }) })
  document.body.appendChild(group)
  return group
}

const press = (key: string, shiftKey = false) => (document.activeElement ?? document.body)
  .dispatchEvent(new KeyboardEvent('keydown', { key, shiftKey, bubbles: true }))

const SERVING: Relation = { artifact_id: 'r1', conn_type: 'archimate-serving', source: 'Intake', target: 'Ledger',
  source_name: 'Intake', target_name: 'Ledger' }
const FLOW: Relation = { artifact_id: 'r2', conn_type: 'archimate-flow', source: 'Archive', target: 'Intake',
  source_name: 'Archive', target_name: 'Intake' }

const reading = async () => {
  // The serving line lies between Intake and Ledger, where an arrow pressed from Intake would land on it first.
  const [intake, ledger, archive] = [drawn(0, 0), drawn(200, 0), drawn(0, 200)]
  const [serving, flow] = [drawn(100, 0), drawn(0, 100)]
  const selectLine = vi.fn<(reached: ReachedLine<Relation>) => void>()
  const frameBox = vi.fn<(box: Extent) => void>()
  const host = document.createElement('div')
  document.body.appendChild(host)
  const nodeElements = ref(new Map<string, Element[]>())
  const relationLines = ref(new Map<SVGGElement, Relation>())
  const { onKeydown } = effectScope().run(() => useReadingKeyboard({
    host: ref(host), nodeElements, relationLines, hasSelection: ref(false), selectLine, clear: vi.fn(), frameBox,
    describe: (id) => ({ name: id, type: 'application component' }),
    select: vi.fn(), frame: vi.fn(), reveal: vi.fn(), enabled: ref(true),
  }))!
  nodeElements.value = new Map([['Intake', [intake]], ['Ledger', [ledger]], ['Archive', [archive]]])
  relationLines.value = new Map([[serving, SERVING], [flow, FLOW]])
  await nextTick()
  document.addEventListener('keydown', onKeydown)
  const done = () => document.removeEventListener('keydown', onKeydown)
  return { intake, ledger, serving, flow, selectLine, frameBox, done }
}

describe('the diagram page\'s keyboard', () => {
  it('moves among the elements only: an arrow passes over a relation\'s line', async () => {
    const { intake, ledger, done } = await reading()

    intake.focus()
    press('ArrowRight')

    expect(document.activeElement).toBe(ledger)
    done()
  })

  it('steps through a focused element\'s relations with R, announcing each by its words, other end and place',
    async () => {
      const { intake, serving, flow, done } = await reading()

      intake.focus()
      press('r')
      expect(document.activeElement).toBe(serving)
      expect(serving.getAttribute('aria-label')).toBe('serving, Ledger, 1 of 2')
      press('r')
      expect(document.activeElement).toBe(flow)
      expect(flow.getAttribute('aria-label')).toBe('flow, Archive, 2 of 2')
      press('R', true)
      expect(document.activeElement).toBe(serving)
      done()
    })

  it('selects a relation with Enter, frames it with F, and returns to its element with Esc', async () => {
    const { intake, serving, selectLine, frameBox, done } = await reading()

    intake.focus()
    press('r')
    press('Enter')
    expect(selectLine).toHaveBeenCalledWith({ relation: SERVING, group: serving })
    press('f')
    expect(frameBox).toHaveBeenCalledWith({ left: 100, top: 0, right: 140, bottom: 20 })
    press('Escape')
    expect(document.activeElement).toBe(intake)
    expect(serving.hasAttribute('data-reading-relation')).toBe(true)
    expect(intake.hasAttribute('data-reading-relation')).toBe(false)
    done()
  })
})
