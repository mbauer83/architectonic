// @vitest-environment jsdom
//
// A picture on screen can be selected in, whatever is being read behind it.
//
// A diagram's page reads the diagram again after every write the server completes — its own sidebar's, an
// agent's, another tab's. Three things went wrong with the picture then, and a reader met them as a click
// that did nothing:
//
// - the picture's listeners were taken away at the start of a mapping and given back a frame later, so a
//   click in between was heard by nothing;
// - the picture was mapped when its *text* changed, so the same picture mounted as a new element — after
//   the placeholder shown while it was drawn again — was never mapped, and stayed dead;
// - a picture mapped again did not show the selection it was mapped under.
//
// What maps an SVG to artifacts is the diagram type's own (`resolveElementMap`) and is stood in for here:
// the composable consumes the maps, and these are about when it asks for them and what it does with them.

import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, nextTick, ref } from 'vue'
import { Effect } from 'effect'
import type { DiagramConnection, DiagramContextEntity } from '../../../domain'

vi.mock('../../lib/diagramViewerExtensions', async (original) => ({
  ...(await original<typeof import('../../lib/diagramViewerExtensions')>()),
  resolveElementMap: (_type: string | undefined, svg: SVGSVGElement) => ({
    nodes: new Map(Array.from(svg.querySelectorAll('[data-fixture-entity]'))
      .map((drawn) => [drawn.getAttribute('data-fixture-entity')!, [drawn]])),
    edges: new Map(Array.from(svg.querySelectorAll('[data-fixture-relation]'))
      .map((drawn) => [drawn.getAttribute('data-fixture-relation')!, [drawn]])),
  }),
}))

const { useDiagramSvgSelection } = await import('../useDiagramSvgSelection')

const ENTITY_ID = 'APP@1000000001.aaaaaa.a-component'
const RELATION_ID = 'APP@1000000001.aaaaaa---APP@1000000002.bbbbbb@@serving'
const entity = () => ({ artifact_id: ENTITY_ID, name: 'A component' }) as unknown as DiagramContextEntity
const relation = () => ({ artifact_id: RELATION_ID }) as unknown as DiagramConnection
const SVG = `<svg xmlns="http://www.w3.org/2000/svg">
  <g data-fixture-entity="${ENTITY_ID}"><rect width="80" height="40"></rect></g>
  <g data-fixture-relation="${RELATION_ID}"><path d="M0,0 L10,10"></path></g>
</svg>`

/** A frame the test ends by hand, so what happens *within* a mapping's wait can be asked. */
const frames: FrameRequestCallback[] = []
/** Everything that waits on no frame has run: a mapping under way has reached its frame. */
const settled = async () => { for (let turn = 0; turn < 4; turn += 1) { await nextTick(); await Promise.resolve() } }
const nextFrame = async () => {
  await settled()
  for (const due of frames.splice(0)) due(0)
  await settled()
}
vi.stubGlobal('requestAnimationFrame', (due: FrameRequestCallback) => frames.push(due))
afterEach(() => { frames.length = 0; document.body.innerHTML = '' })

const mounted = (): HTMLElement => {
  const container = document.createElement('div')
  container.innerHTML = SVG
  document.body.appendChild(container)
  return container
}
const drawnEntity = (container: HTMLElement) => container.querySelector('[data-fixture-entity]')!
const drawnRelation = (container: HTMLElement) => container.querySelector('[data-fixture-relation]')!
const click = (target: Element) => target.dispatchEvent(new MouseEvent('click', { bubbles: true }))

const harness = async () => {
  const svgHtml = ref<string | null>(SVG)
  const diagramEntities = ref([entity()])
  const diagramConnections = ref([relation()])
  let selection!: ReturnType<typeof useDiagramSvgSelection>
  createApp(defineComponent({
    setup() {
      selection = useDiagramSvgSelection({
        svc: { getEntity: () => Effect.succeed({ artifact_id: ENTITY_ID }) } as never,
        router: { push: vi.fn() } as never,
        svgHtml,
        detail: ref({ diagram_type: 'fixture' }),
        diagramEntities,
        diagramConnections,
        drilldownByEntityId: ref({}),
        diagramId: ref('DGM@1'),
        viewport: ref(null),
        reload: vi.fn(),
      })
      return () => null
    },
  })).mount(document.createElement('div'))
  selection.svgContainer.value = mounted()
  await nextTick()
  await nextFrame()
  /** The diagram read again: the same content as new objects, which is what a read answers with. */
  const readAgain = async () => {
    diagramEntities.value = [entity()]
    diagramConnections.value = [relation()]
    await settled()
  }
  return { selection, readAgain, container: () => selection.svgContainer.value! }
}

describe('a picture that stays on screen while its diagram is read again', () => {
  it('hears a click made before the new mapping is in place', async () => {
    const { selection, readAgain, container } = await harness()

    await readAgain()
    click(drawnEntity(container()))

    expect(selection.selectedId.value).toBe(ENTITY_ID)
  })

  it('hears a click on a relation after it is mapped again', async () => {
    const { selection, readAgain, container } = await harness()

    await readAgain()
    await nextFrame()
    click(drawnRelation(container()))

    expect(selection.selectedConnection.value?.artifact_id).toBe(RELATION_ID)
  })

  it('is not left marked as under the pointer by the mapping it had', async () => {
    const { readAgain, container } = await harness()
    drawnEntity(container()).dispatchEvent(new MouseEvent('mouseenter'))
    expect(drawnEntity(container()).classList.contains('svg-hovered')).toBe(true)

    await readAgain()
    await nextFrame()
    drawnEntity(container()).dispatchEvent(new MouseEvent('mouseleave'))

    expect(drawnEntity(container()).classList.contains('svg-hovered')).toBe(false)
  })

  it('answers one click once, however often the picture was mapped', async () => {
    const { selection, readAgain, container } = await harness()
    await readAgain()
    await nextFrame()
    await readAgain()
    await nextFrame()

    // A relation shows a listener left behind by an earlier mapping: selecting a selected relation puts
    // it away, so a click heard twice selects nothing.
    click(drawnRelation(container()))

    expect(selection.selectedConnection.value?.artifact_id).toBe(RELATION_ID)
  })
})

describe('the same picture mounted as a new element', () => {
  it('is mapped, though its text did not change', async () => {
    const { selection } = await harness()

    selection.svgContainer.value = null
    await nextTick()
    await nextFrame()
    selection.svgContainer.value = mounted()
    await nextTick()
    await nextFrame()
    click(drawnEntity(selection.svgContainer.value))

    expect(selection.selectedId.value).toBe(ENTITY_ID)
  })

  it('shows the selection made on the element it replaces', async () => {
    const { selection, container } = await harness()
    click(drawnEntity(container()))
    await nextTick()
    expect(drawnEntity(container()).classList.contains('svg-selected')).toBe(true)

    selection.svgContainer.value = mounted()
    await nextTick()
    await nextFrame()

    expect(drawnEntity(selection.svgContainer.value).classList.contains('svg-selected')).toBe(true)
  })
})
