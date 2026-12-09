// @vitest-environment jsdom
//
// The promotion plan names each relation that cannot go along and takes the choice for it; one with no
// choice stated is said to be owed, which is what keeps the promotion from being carried out.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import PromotionLeavingRelations from '../PromotionLeavingRelations.vue'
import type { PromotionLeavingRelation, RelationChoice } from '../../../domain'

const relation = (over: Partial<PromotionLeavingRelation>): PromotionLeavingRelation => ({
  connection_id: 'APP@1.a.billing---APP@2.b.ledger@@archimate-serving', source_id: 'APP@1.a.billing',
  source_name: 'Billing', target_id: 'APP@2.b.ledger', target_name: 'Ledger', connection_type: 'archimate-serving',
  choices: ['downgrade', 'leave_behind'], outcome: null, stand_in: 'archimate-association', ...over,
})

let app: App | null = null
let host: HTMLDivElement
const chosen: Array<[string, RelationChoice]> = []
const included: string[] = []

const mount = async (relations: readonly PromotionLeavingRelation[]): Promise<HTMLDivElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(PromotionLeavingRelations, {
      relations, loading: false,
      onChoose: (id: string, choice: RelationChoice) => { chosen.push([id, choice]) },
      onInclude: (one: PromotionLeavingRelation) => { included.push(one.target_id) },
    }),
  })
  app.mount(host)
  await nextTick()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove(); chosen.length = 0; included.length = 0 })

describe('relations that leave a promoted set', () => {
  it('offers both choices for a directed relation, preselects neither, and says a choice is owed', async () => {
    const root = await mount([relation({})])

    const radios = [...root.querySelectorAll<HTMLInputElement>('input[type="radio"]')]
    expect(radios.map((radio) => radio.value)).toEqual(['downgrade', 'leave_behind'])
    expect(radios.some((radio) => radio.checked)).toBe(false)
    expect(root.querySelector('[data-testid="promotion-leaving-owed"]')?.textContent).toContain('One relation still needs')
    expect(root.textContent).toContain('Replace with an association owned by Ledger')
  })

  it('reports the choice made, and the wish to promote the target as well', async () => {
    const root = await mount([relation({})])

    root.querySelector<HTMLInputElement>('input[value="leave_behind"]')?.dispatchEvent(new Event('change'))
    root.querySelector<HTMLButtonElement>('.btn-include')?.click()

    expect(chosen).toEqual([['APP@1.a.billing---APP@2.b.ledger@@archimate-serving', 'leave_behind']])
    expect(included).toEqual(['APP@2.b.ledger'])
  })

  it('asks nothing for a relation that is kept with the engagement element', async () => {
    const root = await mount([relation({ connection_type: 'archimate-association', choices: [], outcome: 'rehome', stand_in: null })])

    expect(root.querySelectorAll('input[type="radio"]')).toHaveLength(0)
    expect(root.querySelector('[data-testid="promotion-leaving-owed"]')).toBeNull()
    expect(root.textContent).toContain('Kept unchanged, stored with Ledger.')
  })

  it('offers only leaving behind where no association can be written, and says why', async () => {
    const root = await mount([relation({ choices: ['leave_behind'], stand_in: null })])

    expect([...root.querySelectorAll<HTMLInputElement>('input[type="radio"]')].map((radio) => radio.value)).toEqual(['leave_behind'])
    expect(root.textContent).toContain('No association can be written between these two elements here.')
  })

  it('shows the stated choice as chosen and owes nothing', async () => {
    const root = await mount([relation({ outcome: 'downgrade' })])

    expect(root.querySelector<HTMLInputElement>('input[value="downgrade"]')?.checked).toBe(true)
    expect(root.querySelector('[data-testid="promotion-leaving-owed"]')).toBeNull()
  })

  it('is absent when nothing leaves', async () => {
    const root = await mount([])

    expect(root.querySelector('[data-testid="promotion-leaving-relations"]')).toBeNull()
  })
})
