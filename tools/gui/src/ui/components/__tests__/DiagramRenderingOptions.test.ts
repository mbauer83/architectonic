// @vitest-environment jsdom
//
// B200 test 12: an option the type declares as a switch is drawn in the *Automatic* group, beside *Arrange
// automatically*, as a choice between its two states in the declaration's words with its hint beneath — not as a
// checkbox — and any other option as a choice under *Drawing*. Built from the declaration, with no option named
// in the component.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import DiagramRenderingOptions from '../DiagramRenderingOptions.vue'
import type { RenderingOption } from '../../../domain/schemas/diagramStructure'

const CHOICE: RenderingOption = {
  name: 'direction', label: 'Direction', description: 'Which way it reads.', default: 'down', switch: null,
  values: [{ value: 'down', label: 'Down' }, { value: 'across', label: 'Across' }],
}
const SWITCH: RenderingOption = {
  name: 'any_boxes', label: 'Some boxes', description: 'Boxes.', default: 'auto',
  values: [{ value: 'auto', label: 'computed' }, { value: 'mine', label: 'mine' }],
  switch: { on: 'auto', off: 'mine', hint: 'Boxes that are mine can be renamed.', computes: 'type' },
}

let app: App | null = null

afterEach(() => {
  app?.unmount()
  app = null
  document.body.innerHTML = ''
})

const mounted = async (values: Record<string, string>, chosen: [string, string][]) => {
  const host = document.createElement('div')
  document.body.append(host)
  app = createApp({
    render: () => h(DiagramRenderingOptions, {
      options: [CHOICE, SWITCH],
      valueOf: (option: RenderingOption) => values[option.name] ?? option.default,
      arrange: { automatic: true, reason: 'Arranged on its canvas.' },
      onChoose: (name: string, value: string) => { chosen.push([name, value]) },
    }),
  })
  app.mount(host)
  await nextTick()
  return host
}

describe('DiagramRenderingOptions', () => {
  it('draws a switch as two states with its hint in the Automatic group and a choice under Drawing', async () => {
    const host = await mounted({}, [])

    const automatic = host.querySelector('[data-testid="diagram-automatic-options"]')
    const choice = automatic?.querySelector('[data-testid="rendering-option-any_boxes"]')
    expect(choice?.getAttribute('role')).toBe('radiogroup')
    expect(choice?.querySelector('.label')?.textContent).toBe('Some boxes')
    expect([...(choice?.querySelectorAll('label') ?? [])].map((one) => one.textContent.trim()))
      .toEqual(['computed', 'mine'])
    expect(choice?.querySelector('.hint')?.textContent).toBe('Boxes that are mine can be renamed.')
    const computed = automatic?.querySelector<HTMLInputElement>('[data-testid="rendering-option-any_boxes-auto"]')
    expect(computed?.type).toBe('radio')
    expect(computed?.checked).toBe(true)
    expect(automatic?.querySelector<HTMLInputElement>('[data-testid="rendering-option-any_boxes-mine"]')?.checked)
      .toBe(false)
    const arrange = automatic?.querySelector<HTMLInputElement>('[data-testid="automatic-arrange"]')
    expect(arrange?.checked && arrange.disabled).toBe(true)
    const drawing = host.querySelector('[data-testid="diagram-rendering-options"]')
    expect(drawing?.querySelector('select[data-testid="rendering-option-direction"]')).not.toBeNull()
    expect(drawing?.querySelector('[data-testid="rendering-option-any_boxes"]')).toBeNull()
  })

  it('chooses the value of the state clicked', async () => {
    const chosen: [string, string][] = []
    const host = await mounted({ any_boxes: 'mine' }, chosen)
    expect(host.querySelector<HTMLInputElement>('[data-testid="rendering-option-any_boxes-mine"]')?.checked)
      .toBe(true)

    host.querySelector<HTMLInputElement>('[data-testid="rendering-option-any_boxes-auto"]')?.click()
    await nextTick()

    expect(chosen).toEqual([['any_boxes', 'auto']])
  })
})
