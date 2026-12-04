// @vitest-environment jsdom
/**
 * What a graph surface draws of the relations it holds, with and without the neighbour switch, and
 * where the switch's position is kept: in the view's address, beside its filter.
 */
import { describe, expect, it } from 'vitest'
import { createApp, defineComponent, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useNeighbourRelations } from '../useNeighbourRelations'

const relations = [
  { source: 'root', target: 'a' },
  { source: 'a', target: 'b' },
]
const nodes = [{ id: 'root', expanded: true }, { id: 'a', expanded: false }, { id: 'b', expanded: false }]

const surface = async (offered: boolean, address = '/graph') => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/graph', component: { render: () => null } }],
  })
  await router.push(address)
  let drawing!: ReturnType<typeof useNeighbourRelations<typeof relations[number]>>
  createApp(defineComponent({
    setup() {
      drawing = useNeighbourRelations({
        nodes: ref(nodes), edges: ref(relations), rootId: ref('root'), offered: ref(offered),
      })
      return () => null
    },
  })).use(router).mount(document.createElement('div'))
  const show = async (value: boolean) => {
    drawing.show(value)
    await new Promise((resolve) => { setTimeout(resolve) })
  }
  return { drawing, router, show }
}

describe('useNeighbourRelations', () => {
  it('draws only the explored entities\' relations by default', async () => {
    const { drawing } = await surface(true)
    expect(drawing.drawn.value).toEqual([{ source: 'root', target: 'a' }])
    expect(drawing.toggle.value).toEqual({ offered: true, shown: false })
  })

  it('draws the relations between neighbours once asked, and stops when un-asked', async () => {
    const { drawing, show } = await surface(true)
    await show(true)
    expect(drawing.drawn.value).toEqual(relations)
    await show(false)
    expect(drawing.drawn.value).toEqual([{ source: 'root', target: 'a' }])
  })

  it('draws everything where the choice is not offered, as for a viewpoint\'s population', async () => {
    const { drawing } = await surface(false)
    expect(drawing.drawn.value).toEqual(relations)
    expect(drawing.toggle.value.offered).toBe(false)
  })

  it('keeps the choice in the view\'s address, beside what the address already carries', async () => {
    const { router, show } = await surface(true, '/graph?hide=domain:motivation#legend')
    await show(true)
    expect(router.currentRoute.value.query).toEqual({ hide: 'domain:motivation', neighbours: 'shown' })
    expect(router.currentRoute.value.hash).toBe('#legend')

    await show(false)
    expect(router.currentRoute.value.query).toEqual({ hide: 'domain:motivation' })
  })

  it('opens with the relations between neighbours drawn where the address asks for them', async () => {
    const { drawing } = await surface(true, '/graph?neighbours=shown')
    expect(drawing.toggle.value).toEqual({ offered: true, shown: true })
    expect(drawing.drawn.value).toEqual(relations)
  })
})
