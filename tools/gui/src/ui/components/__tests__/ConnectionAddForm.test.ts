// @vitest-environment jsdom
//
// The type list of the relationship editor says what the ontology answers for the pair: a derived
// type a model may store is offered and marked, a derived one it may not is shown apart with its
// reason, and the pair is asked in the order the relationship will run.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import type { OntologyPair } from '../../../domain'
import { modelServiceKey } from '../../keys'
import ConnectionAddForm from '../ConnectionAddForm.vue'

let app: App | null = null
let host: HTMLDivElement
const asked: [string, string][] = []

const pair: OntologyPair = {
  source_type: 'component', target_type: 'component',
  connection_types: ['archimate-composition', 'archimate-serving'],
  symmetric: [], relationship_kind_map: {},
  derivation: {
    direct: ['archimate-composition'],
    derived: [
      { connection_type: 'archimate-serving', storable: true, routes: ['component serving interface'] },
      { connection_type: 'archimate-flow', storable: false, routes: ['component assignment function'] },
    ],
  },
}

const settle = async () => {
  for (let i = 0; i < 4; i += 1) await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 0))
}

const mount = async (direction: 'outgoing' | 'incoming') => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(ConnectionAddForm, {
      entityId: 'APP@1.a', entityType: 'component', typeKey: 'service', direction,
      symmetricConnTypes: new Set<string>(), guidance: null,
    }),
  })
  app.provide(modelServiceKey, {
    getOntologyPair: (source: string, target: string) => { asked.push([source, target]); return Effect.succeed(pair) },
    // The target search loads its filters when mounted; this form's type list does not wait for them.
    getWriteHelp: () => Effect.never,
  } as never)
  app.mount(host)
  await settle()
}

afterEach(() => {
  app?.unmount()
  host.remove()
  asked.length = 0
})

describe('the relationship editor\'s type list', () => {
  it('offers a derived type a model may store, marked as derived', async () => {
    await mount('outgoing')
    const options = [...host.querySelectorAll('.conn-type-select option:not([disabled])')].map((o) => o.textContent?.trim())
    expect(options).toEqual(['composition', 'serving (derived)'])
  })

  it('says what a chosen derived type stands for', async () => {
    await mount('outgoing')
    const select = host.querySelector('.conn-type-select') as HTMLSelectElement
    expect(host.querySelector('[data-testid="connection-type-derived"]')).toBeNull()
    select.value = 'archimate-serving'
    select.dispatchEvent(new Event('change'))
    await settle()
    expect(host.querySelector('[data-testid="connection-type-derived"]')?.textContent)
      .toContain('It stands for component serving interface.')
  })

  it('shows a derived type a model may not store apart, with the reason, and never offers it', async () => {
    await mount('outgoing')
    const refused = host.querySelector('[data-testid="connection-types-refused"]')
    expect(refused?.textContent).toContain('flow')
    expect(refused?.textContent).toContain('it follows from component assignment function')
    expect(host.querySelector('.conn-type-select option[value="archimate-flow"]')).toBeNull()
  })

  it('asks the pair in the order the relationship will run', async () => {
    await mount('outgoing')
    await mount('incoming')
    expect(asked).toEqual([['component', 'service'], ['service', 'component']])
  })
})
