// @vitest-environment jsdom
//
// B200 test 13: the Automatic group draws each box switch the type declares as a choice between its two states,
// in the declaration's words ("Layer boxes: automatic | own") with its hint as the tooltip — never as a checkbox,
// which reads as shown and hidden. Choosing own stages the option as one step and asks nothing; choosing
// automatic over own boxes the session changed asks first, naming them, while choosing it straight after the
// handover asks nothing.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, ref, type App } from 'vue'
import DiagramAutomaticGroup from '../DiagramAutomaticGroup.vue'
import type { DiagramEditMode } from '../../composables/useDiagramEditMode'
import type { AuthoredGrouping } from '../../../domain/authoredGrouping'

const LAYERS = {
  name: 'layer_boxes', label: 'Layer boxes', description: 'Layer boxes.', default: 'automatic',
  values: [{ value: 'automatic', label: 'automatic' }, { value: 'own', label: 'own' }],
  switch: { on: 'automatic', off: 'own', hint: 'Own layer boxes can be renamed.', computes: 'domain' },
}
const BUSINESS: AuthoredGrouping = { id: 'g-Biz001', label: 'Business', 'entity-ids': [], rule: { domain: 'business' } }

let app: App | null = null
afterEach(() => { app?.unmount(); app = null })

const settle = async () => { for (let i = 0; i < 5; i += 1) await nextTick() }

const mounted = async (groupings: readonly AuthoredGrouping[], stored: Record<string, string> = {}) => {
  const state = ref<Record<string, unknown>>({ byHand: false, groupings, arrangement: {} })
  const steps: Record<string, unknown>[] = []
  const editing = {
    session: { state, geometry: ref({ elements: [] }), change: () => undefined },
    statedGroupings: () => groupings,
    switches: ref([LAYERS]),
    storedOptions: () => stored,
    returnToAutomatic: () => undefined,
    restate: (change: (now: Record<string, unknown>) => Record<string, unknown>) => {
      const stated = change(state.value)
      // As the preview answers: an uncheck's boxes written down, adopted by the session.
      const writes = (stated.options as Record<string, string> | undefined)?.layer_boxes === 'own'
        && !(state.value.options as Record<string, string> | undefined)?.layer_boxes
      const next = writes ? { ...stated, groupings: [BUSINESS] } : stated
      steps.push(next)
      state.value = next
      return Promise.resolve(true)
    },
  }
  const host = document.createElement('div')
  document.body.append(host)
  app = createApp({ render: () => h(DiagramAutomaticGroup, {
    edit: { editing, session: editing.session } as unknown as DiagramEditMode,
  }) })
  app.mount(host)
  await settle()
  return { host, steps, state }
}

const state = (host: HTMLElement, value: string) =>
  host.querySelector<HTMLInputElement>(`[data-testid="box-switch-layer_boxes-${value}"]`)

describe('the Automatic group', () => {
  it('draws the switch as two states under the declared words, with the hint as its tooltip', async () => {
    const { host } = await mounted([])
    const choice = host.querySelector('[data-testid="box-switch-layer_boxes"]')
    expect(choice?.getAttribute('role')).toBe('radiogroup')
    expect(choice?.getAttribute('aria-label')).toBe('Layer boxes')
    expect(choice?.getAttribute('title')).toBe('Own layer boxes can be renamed.')
    expect(choice?.textContent.replace(/\s+/g, ' ').trim()).toBe('Layer boxes: automatic own')
    expect(state(host, 'automatic')?.type).toBe('radio')
    expect(state(host, 'automatic')?.checked).toBe(true)
    expect(state(host, 'own')?.checked).toBe(false)
    expect(host.querySelector('input[type="checkbox"][data-testid^="box-switch"]')).toBeNull()
  })

  it('stages the handover as one step and asks nothing', async () => {
    const { host, steps } = await mounted([])
    state(host, 'own')?.click()
    await settle()
    expect(steps.map((one) => one.options)).toEqual([{ layer_boxes: 'own' }])
    expect(host.querySelector('[data-testid="automatic-question"]')).toBeNull()
  })

  it('asks before replacing own boxes the session did not just write down, naming them', async () => {
    const { host, steps } = await mounted([{ ...BUSINESS, label: 'Core business' }], { layer_boxes: 'own' })
    state(host, 'automatic')?.click()
    await settle()
    expect(steps).toEqual([])
    expect(host.querySelector('[data-testid="automatic-question"]')?.textContent).toContain(
      'Layer boxes automatic again? This diagram\'s own layer boxes are replaced by computed ones: Core business.',
    )
    host.querySelector<HTMLButtonElement>('[data-testid="automatic-question-confirm"]')?.click()
    await settle()
    expect(steps.map((one) => one.options)).toEqual([{ layer_boxes: 'automatic' }])
  })

  it('asks nothing when automatic is chosen straight after the handover', async () => {
    const { host, steps } = await mounted([])
    state(host, 'own')?.click()
    await settle()
    state(host, 'automatic')?.click()
    await settle()
    expect(host.querySelector('[data-testid="automatic-question"]')).toBeNull()
    expect(steps.map((one) => one.options)).toEqual([{ layer_boxes: 'own' }, { layer_boxes: 'automatic' }])
  })
})
