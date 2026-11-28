// @vitest-environment jsdom
//
// A label typed in place keeps what is typed; where the part has a list to choose from as it is named (a lifeline's
// kinds, SQ-2), the list is under the field, ↑/↓ in the field move through it, and the choice is kept with the label.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import CanvasLabelForm from '../CanvasLabelForm.vue'

let app: App | null = null
let host: HTMLDivElement
const kept: Array<[string, string | null]> = []

const mount = async (props: Record<string, unknown>) => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasLabelForm, { title: 'Name lifeline', value: 'Lifeline 1', field: 'Name',
    ...props, onKeep: (text: string, chosen: string | null) => kept.push([text, chosen]) }) })
  app.mount(host)
  await nextTick()
  return host.querySelector('input') as HTMLInputElement
}

afterEach(() => { app?.unmount(); app = null; host.remove(); kept.length = 0 })

describe('a label typed in place', () => {
  it('keeps the label alone where there is nothing to choose', async () => {
    const input = await mount({})
    input.value = 'Shop'
    input.dispatchEvent(new Event('input'))
    host.querySelector('form')?.dispatchEvent(new Event('submit'))

    expect(kept).toEqual([['Shop', null]])
    expect(host.querySelector('[role="listbox"]')).toBeNull()
  })

  it('lists the choices under the field and keeps the one moved to with ↓ (SQ-2)', async () => {
    const input = await mount({ choices: ['participant', 'actor', 'database'], chosen: 'participant',
      choiceField: 'Kind' })
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }))
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }))
    await nextTick()
    host.querySelector('form')?.dispatchEvent(new Event('submit'))

    expect([...host.querySelectorAll('[role="option"]')].map((one) => one.textContent?.trim()))
      .toEqual(['participant', 'actor', 'database'])
    expect(host.querySelector('[aria-selected="true"]')?.textContent?.trim()).toBe('database')
    expect(kept).toEqual([['Lifeline 1', 'database']])
  })

  it('says a warning about what is typed under the field, and still keeps it on Enter (DT-6)', async () => {
    const input = await mount({ warn: (typed: string) => (typed === 'Entity' ? 'A classifier named Entity' : null) })
    expect(host.querySelector('[data-testid="label-form-warning"]')).toBeNull()
    input.value = 'Entity'
    input.dispatchEvent(new Event('input'))
    await nextTick()

    expect(host.querySelector('[data-testid="label-form-warning"]')?.textContent?.trim())
      .toBe('A classifier named Entity')
    host.querySelector('form')?.dispatchEvent(new Event('submit'))
    expect(kept).toEqual([['Entity', null]])
  })
})
