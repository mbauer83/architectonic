/**
 * What Save would write is read off the state, never counted: a move adds a change and its undo takes
 * it away, returning to automatic leaves no arranging change, and a save is the new starting point.
 */
import { Effect } from 'effect'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ModelService } from '../../application/ModelService'
import type { Extent } from '../../domain/layout/geometry'
import { moved } from '../../domain/layout/canvasArrangement'
import { LINE_DRAWING, SHAPE_DRAWING } from '../../domain/layout/__tests__/canvasDrawingFixtures'
import { type DiagramContext, NetworkError } from '../../domain'
import type { LayoutGeometry } from '../../domain/schemas/diagramLayoutGeometry'
import type { LayoutPatch } from '../../ports/DiagramLayoutRepository'
import type { DiagramReplaceBody } from '../../ports/diagramWriteBodies'
import { diagramPicture } from './pictureSource'
import type { DrawnMembership } from '../../domain/layout/diagramMembership'
import { type EditingOptions, useDiagramEditing } from './useDiagramEditing'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })

const element = (alias: string, key: string, extent: Extent) => ({
  alias, key, label: alias, extent, inside: undefined, words: [], outside_label: undefined, drawing: SHAPE_DRAWING,
})

const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', canvas: at(0, 0, 600, 400), backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [element('A', 'APP@1.a', at(20, 40, 120, 80)), element('C', 'APP@3.c', at(400, 40, 500, 80))],
  boxes: [],
  relations: [{
    index: 0, key: 'r', source: 'A', target: 'C', decorated: [false, true],
    course: [[120, 60], [400, 60]], label: '', label_size: undefined, drawing: LINE_DRAWING,
  }],
}

const sent: LayoutPatch[] = []
const written: DiagramReplaceBody[] = []
const MEMBERSHIP = {
  diagram_type: 'archimate-layered', name: 'Test', entity_ids: ['APP@1.a', 'APP@3.c'],
  connection_ids: ['APP@1.a---APP@3.c@@archimate-serving'],
}
const service = {
  readLayoutGeometry: () => Effect.succeed(geometry),
  getDiagramTypeStructure: () => Effect.succeed({ kinds: [], facets: [] }),
  drawResizedShapes: () => Effect.succeed([]),
  editDiagram: (_id: string, body: DiagramReplaceBody) => {
    written.push(body)
    return Effect.succeed({ wrote: true, warnings: [] })
  },
  patchLayout: (_id: string, patch: LayoutPatch) => {
    sent.push(patch)
    return Effect.succeed({ artifact_id: 'ARC@1.a.test', wrote: true, warnings: [], errors: [], layout: {
      elements: { 'APP@1.a': { x: 20, y: 40 }, 'APP@3.c': { x: 430, y: 40 } },
    } })
  },
} as unknown as ModelService

/** The session over the stored diagram the tests arrange, read and saved through *svc*. */
const overDiagram = (svc: ModelService, membership: () => DrawnMembership | null, options?: EditingOptions) =>
  useDiagramEditing(svc, diagramPicture(svc, () => 'ARC@1.a.test'), membership, options)

const opened = async () => {
  const editing = useDiagramEditing(service, diagramPicture(service, () => 'ARC@1.a.test'), () => MEMBERSHIP)
  await editing.open()
  return editing
}

/** Move *alias* by (dx, dy) as one step, the way a drag begins and ends. */
const move = (editing: Awaited<ReturnType<typeof opened>>, alias: string, dx: number) => {
  const { session } = editing
  session.begin()
  const from = session.arrangement.value
  if (from) session.preview(moved(geometry, from, alias, dx, 0), new Set([alias]))
  session.commit()
}

beforeEach(() => {
  sent.length = 0
  written.length = 0
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => { frame(0); return 1 })
  vi.stubGlobal('cancelAnimationFrame', () => undefined)
})

describe('the changes a session would save', () => {
  it('starts with none, and a first move is one layout change, not the takeover as a change of its own',
    async () => {
      const editing = await opened()
      expect(editing.changes.value).toEqual([])
      move(editing, 'C', 30)
      expect(editing.changes.value).toEqual([{ key: 'layout', text: 'Layout changed' }])
    })

  it('lists any amount of arranging as the one fact that the layout changed', async () => {
    const editing = await opened()
    move(editing, 'C', 30)
    move(editing, 'A', 10)
    editing.session.change((_drawn, now) => ({ ...now, routes: new Map(now.routes).set('r', { via: [[260, 120]] }) }))
    expect(editing.changes.value).toEqual([{ key: 'layout', text: 'Layout changed' }])
    expect(editing.undoStep.value).toBe('Arranged: the line A → C')
    editing.session.undo()
    expect(editing.undoStep.value).toBe('Arranged: A')
  })

  it('counts a line shaped by hand as a layout change, even as the first step', async () => {
    const editing = await opened()
    editing.session.change((_drawn, now) => ({ ...now, routes: new Map(now.routes).set('r', { via: [[260, 120]] }) }))
    expect(editing.changes.value).toEqual([{ key: 'layout', text: 'Layout changed' }])
    expect(editing.undoStep.value).toBe('Arranged: the line A → C')
  })

  it('follows undo and redo, and returning to automatic leaves nothing to save', async () => {
    const editing = await opened()
    move(editing, 'C', 30)
    editing.session.undo()
    expect(editing.changes.value).toEqual([])
    editing.session.redo()
    expect(editing.changes.value).toHaveLength(1)
    editing.returnToAutomatic()
    expect(editing.changes.value).toEqual([])
  })

  it('saves the arrangement as a patch read against nothing stored, and starts again from it', async () => {
    const editing = await opened()
    move(editing, 'C', 30)
    expect(await editing.save()).toBe(true)
    expect(sent).toHaveLength(1)
    expect(sent[0].elements['APP@3.c']).toEqual({ value: { x: 430, y: 40 }, based_on: null })
    expect(editing.changes.value).toEqual([])
  })

  it('discards back to the last save', async () => {
    const editing = await opened()
    move(editing, 'C', 30)
    editing.discard()
    expect(editing.changes.value).toEqual([])
    expect(editing.session.state.value?.byHand).toBe(false)
  })
})

describe('the step Undo and Redo would take', () => {
  it('is named by what it arranged, and nothing is named where there is no step', async () => {
    const editing = await opened()
    expect(editing.undoStep.value).toBeNull()
    move(editing, 'C', 30)
    expect(editing.undoStep.value).toBe('Arranged: C')
    editing.session.undo()
    expect(editing.undoStep.value).toBeNull()
    expect(editing.redoStep.value).toBe('Arranged: C')
  })

  it('names returning to automatic, and a removal says the element stays in the model', async () => {
    const editing = await opened()
    move(editing, 'C', 30)
    editing.returnToAutomatic()
    expect(editing.undoStep.value).toBe('Return to automatic layout')
    editing.remove(['A'])
    expect(editing.undoStep.value).toBe('Removed from the diagram: A — it stays in the model')
  })
})

describe('removing an element from the diagram', () => {
  it('draws it no more, with its lines, and undo brings both back', async () => {
    const editing = await opened()
    editing.remove(['C'])
    expect(editing.session.geometry.value?.elements.map((one) => one.alias)).toEqual(['A'])
    expect(editing.session.geometry.value?.relations).toEqual([])
    expect(editing.changes.value.map((change) => change.key)).toEqual(['removed:C'])
    editing.session.undo()
    expect(editing.session.geometry.value?.relations).toHaveLength(1)
    expect(editing.changes.value).toEqual([])
  })

  it('removes a selection as one step, passing over a box', async () => {
    const editing = await opened()
    editing.remove(['A', 'C', 'no-such-box'])
    expect(editing.session.geometry.value?.elements).toEqual([])
    expect(editing.session.history.value).toHaveLength(1)
    editing.session.undo()
    expect(editing.session.geometry.value?.elements.map((one) => one.alias)).toEqual(['A', 'C'])
  })

  it('saves the diagram without it and its connections, and leaves the model alone', async () => {
    const editing = await opened()
    editing.remove(['C'])
    expect(await editing.save()).toBe(true)
    expect(written).toHaveLength(1)
    expect(written[0]).toMatchObject({ entity_ids: ['APP@1.a'], connection_ids: [], dry_run: false })
    // One write: the layout travels with the membership, never as a second request after it.
    expect(written[0].layout_patch).toBeDefined()
    expect(sent).toHaveLength(0)
  })
})

describe('the boxes a session edits', () => {
  it('are written with the diagram, and read back so the server\'s ids are what the next edit starts from', async () => {
    const stated = [{ id: 'g-Front1', label: 'Front office', 'entity-ids': ['APP@1.a'] }]
    const getDiagram = vi.fn(() => Effect.succeed({ ...MEMBERSHIP, authored_groupings: stated }))
    const editing = overDiagram(
      { ...service, previewLayoutGeometry: () => Effect.succeed(geometry), getDiagram } as unknown as ModelService,
      () => MEMBERSHIP,
    )
    await editing.open()
    const boxes = [{ label: 'Front office', 'entity-ids': ['APP@1.a'] }]
    expect(await editing.restate((now) => ({ ...now, groupings: boxes }))).toBe(true)
    expect(await editing.save()).toBe(true)
    expect(written).toHaveLength(1)
    expect(written[0].authored_groupings).toEqual(boxes)
    expect(sent).toHaveLength(0)
    expect(getDiagram).toHaveBeenCalledOnce()
    expect(editing.statedGroupings()).toEqual(stated)
  })
})

describe('an element added at a point', () => {
  const added: LayoutGeometry = {
    ...geometry, elements: [...geometry.elements, element('N', 'APP@9.n', at(250, 200, 350, 240))],
  }
  const adding = () => overDiagram(
    { ...service, previewLayoutGeometry: () => Effect.succeed(added) },
    () => MEMBERSHIP,
  )

  it('is laid out by PlantUML on an automatic picture, wherever it was dropped', async () => {
    const editing = adding()
    await editing.open()
    await editing.add('APP@9.n', 'New', 'application-component', { x: 40, y: 300 })
    expect(editing.session.placement.value?.elements.get('N')).toEqual(at(250, 200, 350, 240))
  })

  it('lands where it was dropped on a picture arranged by hand', async () => {
    const editing = adding()
    await editing.open()
    move(editing, 'C', 30)
    await editing.add('APP@9.n', 'New', 'application-component', { x: 40, y: 300 })
    expect(editing.session.placement.value?.elements.get('N')).not.toEqual(at(250, 200, 350, 240))
  })
})

describe('the names a session lists', () => {
  it('are the elements\' names in the model, not the labels the picture draws with their «type»', async () => {
    const pictured: LayoutGeometry = {
      ...geometry,
      elements: geometry.elements.map((one) => ({ ...one, label: `«application component»\n${one.alias}` })),
    }
    const context = {
      entities: [
        { artifact_id: 'APP@1.a', name: 'Portal', artifact_type: 'application-component' },
        { artifact_id: 'APP@3.c', name: 'Ledger', artifact_type: 'application-component' },
      ],
      suggested_entities: [], diagram: { diagram_entities: {} },
    } as unknown as DiagramContext
    const named = overDiagram(
      { ...service, readLayoutGeometry: () => Effect.succeed(pictured) },
      () => MEMBERSHIP, { context: () => context },
    )
    await named.open()
    move(named, 'C', 30)
    expect(named.changes.value.map((change) => change.text)).toEqual(['Layout changed'])
    expect(named.undoStep.value).toBe('Arranged: Ledger')
    named.remove(['A'])
    expect(named.undoStep.value).toBe('Removed from the diagram: Portal — it stays in the model')
  })
})

describe('a save the server refuses', () => {
  it('says why, from the error envelope, rather than showing the response body', async () => {
    const why = "Diagram 'ARC@1.a.test' has a picture drawn by hand: it draws what a generated picture would not: boxes \"Team A\""
    const envelope = JSON.stringify({ detail: { code: 'validation_error', message: why, details: null } })
    const refusing = {
      ...service,
      editDiagram: () => Effect.fail(new NetworkError({ status: 400, message: envelope })),
    } as unknown as ModelService
    const editing = overDiagram(refusing, () => MEMBERSHIP)
    await editing.open()
    editing.remove(['C'])
    expect(await editing.save()).toBe(false)
    expect(editing.error.value).toBe(why)
  })
})

describe('a preview the server refuses as it would the save', () => {
  it('says the save\'s reason, draws nothing it would not save, and leaves the session where it was', async () => {
    const why = "Diagram 'ARC@1.a.test' has a picture drawn by hand: it draws what a generated picture would not: boxes \"Team A\""
    const envelope = JSON.stringify({ detail: { code: 'validation_error', message: why, details: null } })
    const refusing = {
      ...service,
      previewLayoutGeometry: () => Effect.fail(new NetworkError({ status: 400, message: envelope })),
    } as unknown as ModelService
    const editing = overDiagram(refusing, () => MEMBERSHIP)
    await editing.open()
    const before = editing.session.state.value

    await editing.add('APP@9.n', 'New', 'application-component')

    expect(editing.error.value).toBe(why)
    expect(editing.session.state.value).toBe(before)
    expect(editing.changes.value).toEqual([])
  })
})

describe('a save over a diagram changed since it was read', () => {
  const read = { ...geometry, revision: 'r-read' }
  const refusing = {
    ...service,
    readLayoutGeometry: () => Effect.succeed(read),
    editDiagram: (_id: string, body: DiagramReplaceBody) => {
      written.push(body)
      return Effect.fail(new NetworkError({ status: 409, message: 'The diagram changed since it was read.' }))
    },
  } as unknown as ModelService

  it('sends the revision it read, and is told it is stale and offered a reload, writing nothing', async () => {
    const editing = overDiagram(refusing, () => MEMBERSHIP)
    await editing.open()
    editing.remove(['C'])
    expect(await editing.save()).toBe(false)
    expect(written[0]).toMatchObject({ base_revision: 'r-read' })
    expect(editing.stale.value).toBe(true)
    expect(editing.error.value).toContain('changed since it was read')
    expect(await editing.reload()).toBe(true)
    expect(editing.stale.value).toBe(false)
    expect(editing.changes.value).toEqual([])
  })

  it('arranging alone does not move the revision a later save sends', async () => {
    const reading = { ...service, readLayoutGeometry: () => Effect.succeed(read) } as unknown as ModelService
    const editing = overDiagram(reading, () => MEMBERSHIP)
    await editing.open()
    move(editing, 'C', 30)
    expect(await editing.save()).toBe(true)
    editing.remove(['A'])
    expect(await editing.save()).toBe(true)
    expect(written[0]).toMatchObject({ base_revision: 'r-read' })
  })
})
