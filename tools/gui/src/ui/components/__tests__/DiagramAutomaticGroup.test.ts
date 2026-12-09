// @vitest-environment jsdom
//
// B200 test 13: the Automatic group draws a checkbox per box switch the type declares (short label on the bar,
// full name as accessible name). Unchecking stages the option as one step and asks nothing; re-checking over
// own boxes the session changed asks first, naming them, while re-checking straight after the uncheck asks
// nothing.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, ref, type App } from 'vue'
import DiagramAutomaticGroup from '../DiagramAutomaticGroup.vue'
import type { DiagramEditMode } from '../../composables/useDiagramEditMode'
import type { AuthoredGrouping } from '../../../domain/authoredGrouping'

const LAYERS = {
  name: 'layer_boxes', label: 'Draw layer boxes automatically', description: 'Layer boxes.', default: 'automatic',
  values: [{ value: 'automatic', label: 'Automatically' }, { value: 'own', label: 'Own' }],
  switch: { on: 'automatic', off: 'own', short_label: 'Layer boxes', computes: 'domain' },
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

describe('the Automatic group', () => {
  it('draws the switch with its short label and its full name as accessible name', async () => {
    const { host } = await mounted([])
    const box = host.querySelector<HTMLInputElement>('[data-testid="automatic-layer_boxes"]')
    expect(box?.checked).toBe(true)
    expect(box?.getAttribute('aria-label')).toBe('Draw layer boxes automatically')
    expect(box?.parentElement?.textContent).toContain('Layer boxes')
  })

  it('stages an uncheck as one step and asks nothing', async () => {
    const { host, steps } = await mounted([])
    host.querySelector<HTMLInputElement>('[data-testid="automatic-layer_boxes"]')?.click()
    await settle()
    expect(steps.map((one) => one.options)).toEqual([{ layer_boxes: 'own' }])
    expect(host.querySelector('[data-testid="automatic-question"]')).toBeNull()
  })

  it('asks before replacing own boxes the session did not just write down, naming them', async () => {
    const { host, steps } = await mounted([{ ...BUSINESS, label: 'Core business' }], { layer_boxes: 'own' })
    host.querySelector<HTMLInputElement>('[data-testid="automatic-layer_boxes"]')?.click()
    await settle()
    expect(steps).toEqual([])
    expect(host.querySelector('[data-testid="automatic-question"]')?.textContent)
      .toContain('Draw layer boxes automatically again? The diagram\'s own layer boxes are replaced: Core business.')
    host.querySelector<HTMLButtonElement>('[data-testid="automatic-question-confirm"]')?.click()
    await settle()
    expect(steps.map((one) => one.options)).toEqual([{ layer_boxes: 'automatic' }])
  })

  it('asks nothing when re-checking straight after the uncheck', async () => {
    const { host, steps } = await mounted([])
    const box = () => host.querySelector<HTMLInputElement>('[data-testid="automatic-layer_boxes"]')
    box()?.click()
    await settle()
    box()?.click()
    await settle()
    expect(host.querySelector('[data-testid="automatic-question"]')).toBeNull()
    expect(steps.map((one) => one.options)).toEqual([{ layer_boxes: 'own' }, { layer_boxes: 'automatic' }])
  })
})
