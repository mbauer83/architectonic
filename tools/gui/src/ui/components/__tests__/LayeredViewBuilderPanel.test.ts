// @vitest-environment jsdom
//
// The layered view renders from a starting point the reader chose. Empty criteria used to start from every element
// of the repository — an answer the server refuses as too large on the self-model — so Render waits, and says what it
// waits for, until there is a criterion or a picked element.

import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import type { CriteriaCatalog } from '../../../domain'
import LayeredViewBuilderPanel from '../LayeredViewBuilderPanel.vue'

// The picker searches the server; here it is a button that picks one element.
vi.mock('../EntityPickerInput.vue', () => ({
  default: defineComponent({
    emits: ['select'],
    setup: (_props, { emit }) => () => h('button', {
      type: 'button',
      'data-testid': 'pick',
      onClick: () => emit('select', {
        artifact_id: 'PRC@1.a.root', name: 'Root', artifact_type: 'process', domain: 'business', subdomain: '',
        status: 'active', display_alias: 'Root', element_type: 'process', element_label: 'Process',
        diagram_internal: false,
      }),
    }, 'pick'),
  }),
}))

const CATALOG: CriteriaCatalog = {
  entity_types: ['process'],
  connection_types: ['archimate-serving'],
  specialization_slugs: [],
  entity_attribute_types: {},
  connection_attribute_types: {},
  entity_attribute_enums: { domain: ['business', 'technology'] },
  connection_attribute_enums: {},
  symmetric_connection_types: [],
  reserved_entity_paths: ['id', 'name', 'type', 'specialization', 'group', 'domain', 'subdomain', 'status', 'version'],
  reserved_connection_paths: ['id', 'type', 'specialization'],
  depth_cap: 4,
  entity_type_domains: { process: 'business' },
  bindings: { select: ['entities', 'connections'], aggregate: ['count'], result_types: [] },
  parameters: { types: ['string'] },
  derived: { traversal: ['direct', 'derived'], certainty: ['certain', 'potential'], reduce: ['count'] },
  connection_derivation: {},
}

let app: App | null = null
let host: HTMLDivElement
const rendered: unknown[] = []

const mount = async () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(LayeredViewBuilderPanel, { catalog: CATALOG, onRender: (p: unknown) => rendered.push(p) }) })
  app.mount(host)
  await nextTick()
}

afterEach(() => { app?.unmount(); app = null; host.remove(); rendered.length = 0 })

const button = (name: string) =>
  [...host.querySelectorAll('button')].find((b) => b.textContent?.trim() === name) as HTMLButtonElement
const hint = () => host.querySelector('.render-hint')?.textContent?.trim() ?? null
const click = async (element: HTMLElement) => { element.click(); await nextTick() }

describe('the layered view builder', () => {
  it('waits for a picked element before it renders, and says so', async () => {
    await mount()
    expect(button('Render').disabled).toBe(true)
    expect(hint()).toBe('Pick elements to start from.')

    await click(host.querySelector('[data-testid="pick"]') as HTMLElement)

    expect(button('Render').disabled).toBe(false)
    expect(hint()).toBeNull()
  })

  it('selects nothing by empty criteria: Render waits for a criterion', async () => {
    await mount()
    await click(button('By criteria'))
    expect(button('Render').disabled).toBe(true)
    expect(hint()).toBe('Add a criterion to choose where the view starts.')
    await click(button('Render'))
    expect(rendered).toEqual([])

    // The root criteria builder is the last on the page; the first is the neighbour kind's.
    const addCondition = [...host.querySelectorAll('button')].filter((b) => b.textContent?.trim() === '+ Add condition')
    await click(addCondition[addCondition.length - 1])

    expect(button('Render').disabled).toBe(false)
    expect(hint()).toBeNull()
    await click(button('Render'))
    expect(rendered).toHaveLength(1)
  })

  it('does not count a group left empty as a criterion', async () => {
    await mount()
    await click(button('By criteria'))
    const addGroup = [...host.querySelectorAll('button')].filter((b) => b.textContent?.trim() === '+ Add group (AND/OR)')
    await click(addGroup[addGroup.length - 1])
    expect(button('Render').disabled).toBe(false)

    // A new group comes with one condition; removing it leaves a group that states nothing.
    const removes = host.querySelectorAll<HTMLButtonElement>('[aria-label="Remove condition"]')
    await click(removes[removes.length - 1])

    expect(button('Render').disabled).toBe(true)
  })
})
