// @vitest-environment jsdom
//
// What deselects a diagram entity, and what does not.
//
// Clicking a shape twice used to clear the selection. A reader clicks the same shape twice while
// *reading* it — to bring the panel back into focus, or because the first click landed on a label
// rather than the body — so answering that by taking the panel away is a surprise. Deselection is now
// a click that lands on nothing selectable.
//
// These cover the two selection *rules*. That a background click in a real diagram reaches
// `clearSelection` is asserted in the browser suite instead: the listener only fires on elements the
// renderer's own mapping claims, so a hand-built SVG here would be testing a fixture's resemblance to
// a renderer rather than the behaviour.

import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, nextTick, ref } from 'vue'
import { Effect } from 'effect'
import { useDiagramSvgSelection, type DiagramSvgSelectionDetail } from '../useDiagramSvgSelection'
import { landsOnTheBackground } from '../../lib/diagramBackgroundClick'
import type { DiagramConnection, DiagramContextEntity } from '../../../domain'

const ENTITY_ID = 'ACT@1000000001.aaaaaa.a-step'

const ENTITIES: DiagramContextEntity[] = [
  {
    artifact_id: ENTITY_ID,
    name: 'A step',
    artifact_type: 'action',
    domain: 'business',
    status: 'draft',
    version: '0.1.0',
    host_diagram_id: null,
  } as unknown as DiagramContextEntity,
]

/**
 * One mapped shape plus a bare background rect the mapping never claims — the two things a click can
 * land on. `data-entity-id` is set by the composable, so the markup here carries only what a renderer
 * would emit.
 */
const SVG = `<svg xmlns="http://www.w3.org/2000/svg">
  <rect class="bg" width="400" height="300"></rect>
  <g id="step-a"><rect width="80" height="40"></rect><text>A step</text></g>
</svg>`

const harness = () => {
  const svgHtml = ref<string | null>(SVG)
  const container = document.createElement('div')
  container.innerHTML = SVG
  document.body.appendChild(container)

  const svc = {
    getEntity: vi.fn(() => Effect.succeed({ artifact_id: ENTITY_ID, name: 'A step' })),
  }
  const detail = ref<DiagramSvgSelectionDetail>({ diagram_type: 'activity' })

  let selection!: ReturnType<typeof useDiagramSvgSelection>
  const app = createApp(
    defineComponent({
      setup() {
        selection = useDiagramSvgSelection({
          svc: svc as never,
          router: { push: vi.fn() } as never,
          svgHtml,
          detail,
          diagramEntities: ref(ENTITIES),
          diagramConnections: ref([] as DiagramConnection[]),
          drilldownByEntityId: ref({}),
          diagramId: ref('DGM@1'),
          viewport: ref(null),
          reload: vi.fn(),
        })
        selection.svgContainer.value = container
        return () => null
      },
    }),
  )
  app.mount(document.createElement('div'))
  return { selection, unmount: () => app.unmount() }
}

describe('deselecting a diagram entity', () => {
  it('keeps the selection when the same entity is clicked again', async () => {
    const { selection } = harness()
    selection.selectEntity(ENTITY_ID)
    await nextTick()
    expect(selection.selectedId.value).toBe(ENTITY_ID)

    selection.selectEntity(ENTITY_ID)
    await nextTick()

    expect(selection.selectedId.value).toBe(ENTITY_ID)
    expect(selection.hasSelection.value).toBe(true)
  })

  it('clears everything on `clearSelection`', async () => {
    const { selection } = harness()
    selection.selectEntity(ENTITY_ID)
    await nextTick()

    selection.clearSelection()
    await nextTick()

    expect(selection.selectedId.value).toBeNull()
    expect(selection.hasSelection.value).toBe(false)
  })

  it('reports nothing selected before the reader has clicked anything', () => {
    const { selection } = harness()
    expect(selection.hasSelection.value).toBe(false)
  })

})

describe('what counts as a click on the background', () => {
  // The viewport as the page lays it out: the picture inside the moved canvas, a control over it, and the
  // sidebar the fullscreen dock puts inside the same element.
  const viewport = () => {
    const host = document.createElement('div')
    host.innerHTML = `<div class="pan-canvas"><div class="svg-wrap"><svg xmlns="http://www.w3.org/2000/svg">
      <rect class="box"></rect><g data-entity-id="E"><rect class="shape"></rect></g></svg></div></div>
      <button class="control"><span>fit</span></button><aside class="sidebar"><p>details</p></aside>`
    return { host, picture: host.querySelector('.svg-wrap')!, at: (selector: string) => host.querySelector(selector)! }
  }

  it('is the viewport beside the picture, the canvas that holds it, and a drawn box that is nothing selectable', () => {
    const { host, picture, at } = viewport()
    expect(landsOnTheBackground(host, picture)).toBe(true)
    expect(landsOnTheBackground(at('.pan-canvas'), picture)).toBe(true)
    expect(landsOnTheBackground(at('.box'), picture)).toBe(true)
  })

  it('is not an element, nor a control or a sidebar laid over the picture', () => {
    const { picture, at } = viewport()
    expect(landsOnTheBackground(at('.shape'), picture)).toBe(false)
    expect(landsOnTheBackground(at('.control span'), picture)).toBe(false)
    expect(landsOnTheBackground(at('.sidebar p'), picture)).toBe(false)
  })
})

describe('selecting several entities, as the diagram reader reads them together', () => {
  const OTHER = 'ACT@1000000002.bbbbbb.b-step'

  it('adds with Shift and takes away with Shift, showing details only while exactly one is selected', async () => {
    const { selection } = harness()
    selection.selectEntity(ENTITY_ID)
    selection.selectEntity(OTHER, true)
    await nextTick()
    expect(selection.selectedIds.value).toEqual([ENTITY_ID, OTHER])
    expect(selection.selectedId.value).toBeNull()
    expect(selection.hasSelection.value).toBe(true)

    selection.selectEntity(ENTITY_ID, true)
    await nextTick()
    expect(selection.selectedIds.value).toEqual([OTHER])
    expect(selection.selectedId.value).toBe(OTHER)
  })

  it('starts a selection with Shift when nothing is selected, and a plain click selects one alone', async () => {
    const { selection } = harness()
    selection.selectEntity(OTHER, true)
    selection.selectEntity(ENTITY_ID, true)
    await nextTick()
    expect(selection.selectedIds.value).toEqual([OTHER, ENTITY_ID])

    selection.selectEntity(OTHER)
    await nextTick()
    expect(selection.selectedIds.value).toEqual([OTHER])
  })
})
