/**
 * Arranging several shapes of a data-type picture at once (DT-28, as B107 for ArchiMate): a press on one of several
 * selected cards drags them all, and the selection's menu lines them up or spreads them out — one layout step each,
 * a package carrying what it holds.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import type { CanvasWhere, GestureAt } from '../../../lib/structureCanvases'
import { datatypePressAt } from '../datatypeGestures'
import { datatypeSelectionMenu } from '../datatypeMenus'
import { ALIGN_EDGE_NAMES, DISTRIBUTE_AXIS_NAMES } from '../../../../domain/layout/layoutIntents'
import { diagram, session } from './datatypeSession'

const reading: PictureReading = {
  places: [
    { node: 'art', kind: 'classifier', box: { x: 100, y: 100, width: 120, height: 80 } },
    { node: 'dia', kind: 'classifier', box: { x: 300, y: 140, width: 100, height: 60 } },
    { node: 'pk', kind: 'package', box: { x: 600, y: 100, width: 200, height: 200 } },
    { node: 'id', kind: 'classifier', box: { x: 460, y: 300, width: 40, height: 40 } },
  ],
  points: [],
}
const placeOf = (node: string): CanvasWhere =>
  ({ place: reading.places.find((one) => one.node === node) ?? null, point: null })

const meant = (at: GestureAt | null | undefined): Extract<GestureAt, { says: string }> => {
  if (!at || !('says' in at)) throw new Error(`not admitted: ${JSON.stringify(at)}`)
  return at
}

describe('moving several selected cards', () => {
  it('moves every selected card by the pointer’s travel, as one step that joins no package', () => {
    const now = session(diagram())
    const drag = datatypePressAt(placeOf('art'), { x: 150, y: 140 }, reading, now, ['art', 'dia'])

    const over = meant(drag?.over({ place: null, point: null }, { x: 650, y: 160 }))

    expect(over.says).toBe('Move 2 shapes')
    expect(over.release).toEqual({ commands: [], layout: { kind: 'place',
      elements: { art: { x: 600, y: 120 }, dia: { x: 800, y: 160 } } } })
  })

  it('moves only the pressed card where it is not among those selected', () => {
    const now = session(diagram())
    const drag = datatypePressAt(placeOf('art'), { x: 150, y: 140 }, reading, now, ['dia', 'pk'])

    expect(meant(drag?.over({ place: null, point: null }, { x: 160, y: 140 })).says).toBe('Move Artifact')
  })
})

describe('aligning and distributing from the selection’s menu', () => {
  it('offers aligning two cards, each entry one step placing them', () => {
    const now = session(diagram())
    const entries = datatypeSelectionMenu(['art', 'dia'], now, reading)?.entries ?? []

    const top = entries.find((one) => one.label === 'Align top edges')
    expect(top?.layout).toEqual({ kind: 'place', elements: { art: { x: 100, y: 100 }, dia: { x: 300, y: 100 } } })
    expect(top?.commands).toEqual([])
    expect(entries.some((one) => one.label.startsWith('Distribute'))).toBe(false)
  })

  it('names the edges and the axes as ArchiMate’s selection menu does, in its order', () => {
    const entries = datatypeSelectionMenu(['art', 'dia', 'id'], session(diagram()), reading)?.entries ?? []

    expect(entries.filter((one) => /^(Align|Distribute) /.test(one.label)).map((one) => one.label)).toEqual([
      ...ALIGN_EDGE_NAMES.map(([, name]) => `Align ${name}`),
      ...DISTRIBUTE_AXIS_NAMES.map(([, name]) => `Distribute ${name}`)])
    expect(ALIGN_EDGE_NAMES.map(([edge]) => edge)).toEqual(['left', 'centre_x', 'right', 'top', 'centre_y', 'bottom'])
  })

  it('distributes three with equal gaps, keeping the outer two', () => {
    const now = session(diagram())
    const entries = datatypeSelectionMenu(['art', 'dia', 'id'], now, reading)?.entries ?? []
    const across = entries.find((one) => one.label === 'Distribute horizontally')

    expect(across?.layout).toEqual({ kind: 'place',
      elements: { art: { x: 100, y: 100 }, dia: { x: 290, y: 140 }, id: { x: 460, y: 300 } } })
  })

  it('aligns a package with what it holds, which it carries', () => {
    const now = session(diagram({}, [{ id: 'm1', conn_type: 'dt-package-member', source: 'dia', target: 'pk' }]))
    const entries = datatypeSelectionMenu(['art', 'pk'], now, reading)?.entries ?? []
    const left = entries.find((one) => one.label === 'Align left edges')

    expect(left?.layout).toEqual({ kind: 'place',
      elements: { art: { x: 100, y: 100 }, pk: { x: 100, y: 100 }, dia: { x: -200, y: 140 } } })
  })
})
