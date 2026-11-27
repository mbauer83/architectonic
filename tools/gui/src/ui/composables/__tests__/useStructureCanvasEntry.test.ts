// @vitest-environment jsdom
/**
 * Whether a diagram's own content is edited on its page (SQ-0, CC-L4): a type that edits on its canvas, with a
 * canvas registered, offers it on this engagement's diagrams — and withholds it, saying so, from one whose body
 * was written by hand, which the canvas would replace; Back from a linked diagram opens it again where it was left.
 */
import { describe, expect, it } from 'vitest'
import { ref } from 'vue'
import { registerStructureCanvas, type StructureCanvas } from '../../lib/structureCanvases'
import { useStructureCanvasEntry } from '../useStructureCanvasEntry'
import { clearReturnPoint, leaveReturnPoint } from '../../lib/diagramReturn'

registerStructureCanvas('ordered-test', {} as StructureCanvas)

const entry = (extra: Record<string, unknown>, global = false) => useStructureCanvasEntry(
  (type) => type === 'ordered-test', ref({ artifact_id: 'SEQ@1', diagram_type: 'ordered-test', is_global: global, extra }))

describe('entering the structure canvas', () => {
  it('offers the canvas on a generated body, and enters and leaves it', () => {
    const canvas = entry({})
    canvas.enter()

    expect(canvas.offered.value).toBe(true)
    expect(canvas.withheld.value).toBe(false)
    expect(canvas.active.value).toBe(true)
    canvas.leave()
    expect(canvas.active.value).toBe(false)
  })

  it('withholds the canvas from a body written by hand, and says so (CC-L4)', () => {
    const canvas = entry({ 'manual-layout': true })
    canvas.enter()

    expect(canvas.offered.value).toBe(false)
    expect(canvas.withheld.value).toBe(true)
    expect(canvas.active.value).toBe(false)
  })

  it('neither offers nor withholds it on an enterprise diagram, which is not edited here', () => {
    const canvas = entry({ 'manual-layout': true }, true)

    expect([canvas.offered.value, canvas.withheld.value]).toEqual([false, false])
  })

  it('opens edit mode again on the way back from a linked diagram, where it was left with nothing unsaved (SQ-ref4)', () => {
    const left = { diagramId: 'SEQ@1', to: '/diagrams/SEQ%402', selection: [], scroll: { left: 0, top: 0 } }
    window.history.replaceState({ forward: '/diagrams/SEQ%402' }, '')
    leaveReturnPoint({ ...left, editing: true, unsaved: false })
    expect(entry({}).active.value).toBe(true)

    leaveReturnPoint({ ...left, editing: true, unsaved: true })
    expect(entry({}).active.value).toBe(false)
    window.history.replaceState({ forward: '/elsewhere' }, '')
    leaveReturnPoint({ ...left, editing: true, unsaved: false })
    expect(entry({}).active.value).toBe(false)
    clearReturnPoint()
  })
})
