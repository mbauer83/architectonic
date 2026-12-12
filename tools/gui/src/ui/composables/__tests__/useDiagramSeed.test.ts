import { describe, expect, it } from 'vitest'
import { computed, nextTick, ref } from 'vue'
import { Effect } from 'effect'
import type { EntityDisplayInfo } from '../../../domain'
import type { ModelService } from '../../../application/ModelService'
import { useDiagramSeed } from '../useDiagramSeed'

const entity = (id: string, name: string, type: string) => ({ artifact_id: id, name, artifact_type: type }) as EntityDisplayInfo
const HELD = [entity('APP@1.a', 'Ledger', 'application-component'), entity('NOD@1.b', 'Rack', 'node')]
/** A model holding two entities, where only the application diagram draws components and none draws a node. */
const svc = {
  getEntityDisplayItem: (id: string) => {
    const found = HELD.find((one) => one.artifact_id === id)
    return found ? Effect.succeed(found) : Effect.fail(new Error('not held'))
  },
  searchEntityDisplay: ({ diagramType, entityTypes }: { diagramType?: string; entityTypes?: string[] }) =>
    Effect.succeed({
      items: diagramType === 'archimate-application' && entityTypes?.[0] === 'application-component' ? [HELD[0]] : [],
      next_cursor: null,
    }),
} as unknown as ModelService

const settle = async () => { for (let i = 0; i < 12; i += 1) { await Promise.resolve(); await nextTick() } }

const seeded = async (type: string, takesEntities = true) => {
  const taken = ref<EntityDisplayInfo[]>([])
  const diagramType = ref(type)
  const seeding = useDiagramSeed(
    svc, () => ['APP@1.a', 'NOD@1.b', 'APP@9.draft'], diagramType, ref(takesEntities),
    computed(() => new Set(taken.value.map((one) => one.artifact_id))),
    (one) => { taken.value = [...taken.value, one]; return Promise.resolve() },
  )
  await settle()
  return { taken, diagramType, left: seeding.left }
}

describe('what a new diagram starts with', () => {
  it('takes what the model holds and the type draws, and names the rest', async () => {
    const { taken, left } = await seeded('archimate-application')

    expect(taken.value.map((one) => one.name)).toEqual(['Ledger'])
    expect(left.value).toEqual(['Rack', 'APP@9.draft'])
  })

  it('takes nothing where the type has no list of entities', async () => {
    const { taken, left } = await seeded('sequence', false)

    expect(taken.value).toEqual([])
    expect(left.value).toEqual(['Ledger', 'Rack', 'APP@9.draft'])
  })

  it('reads the selection again for another type, without taking an entity twice', async () => {
    const { taken, diagramType, left } = await seeded('archimate-technology')
    expect(taken.value).toEqual([])

    diagramType.value = 'archimate-application'
    await settle()
    diagramType.value = 'archimate-application'
    await settle()

    expect(taken.value.map((one) => one.name)).toEqual(['Ledger'])
    expect(left.value).toEqual(['Rack', 'APP@9.draft'])
  })
})
