// @vitest-environment jsdom
/**
 * On the diagram page, the keyboard reaches each selectable relation after the elements, as a portable file's
 * reader does (`relationStops`): announced as "type, Source → Target", selected with Enter as a press on its line
 * selects it, and cleared with Esc.
 */
import { describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'
import type { ReachedLine } from '../../lib/readingKeyboard'
import { useReadingKeyboard } from '../useReadingKeyboard'

const SVG = 'http://www.w3.org/2000/svg'
type Relation = { artifact_id: string, conn_type: string, source_name: string, target_name: string }

/** A drawn group at (*x*, *y*), whose box the keyboard reads: jsdom lays nothing out. */
const drawn = (x: number, y: number): SVGGElement => {
  const group = document.createElementNS(SVG, 'g')
  Object.assign(group, { getBBox: () => ({ x, y, width: 40, height: 20 }) })
  document.body.appendChild(group)
  return group
}

const press = (target: Element, key: string) =>
  target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }))

describe('the diagram page\'s keyboard', () => {
  it('reaches a relation after the elements, announces it by its ends, and selects and clears it', async () => {
    const [intake, ledger, line] = [drawn(0, 0), drawn(200, 0), drawn(100, 40)]
    const serving: Relation = { artifact_id: 'r1', conn_type: 'archimate-serving', source_name: 'Intake',
      target_name: 'Ledger' }
    const selectLine = vi.fn<(reached: ReachedLine<Relation>) => void>()
    const clear = vi.fn()
    const hasSelection = ref(false)
    const host = document.createElement('div')
    document.body.appendChild(host)
    const nodeElements = ref(new Map<string, Element[]>())
    const relationLines = ref(new Map<SVGGElement, Relation>())
    const { onKeydown } = effectScope().run(() => useReadingKeyboard({
      host: ref(host), nodeElements, relationLines, hasSelection, selectLine, clear,
      describe: (id) => ({ name: id, type: 'application component' }),
      select: vi.fn(), frame: vi.fn(), reveal: vi.fn(), enabled: ref(true),
    }))!
    nodeElements.value = new Map([['Intake', [intake]], ['Ledger', [ledger]]])
    relationLines.value = new Map([[line, serving]])
    await nextTick()
    document.addEventListener('keydown', onKeydown)

    expect(line.getAttribute('aria-label')).toBe('archimate-serving, Intake → Ledger, 1 of 1')
    expect(line.hasAttribute('data-reading-stop')).toBe(true)
    expect(line.hasAttribute('data-reading-relation')).toBe(true)
    expect(intake.hasAttribute('data-reading-relation')).toBe(false)
    line.focus()
    press(line, 'Enter')
    expect(selectLine).toHaveBeenCalledWith({ relation: serving, group: line })
    hasSelection.value = true
    press(line, 'Escape')
    expect(clear).toHaveBeenCalled()
    document.removeEventListener('keydown', onKeydown)
  })
})
