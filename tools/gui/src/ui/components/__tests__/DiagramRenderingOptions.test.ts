// @vitest-environment jsdom
//
// B200 test 12: an option the type declares as a switch is drawn as a checkbox in the *Automatic* group,
// beside *Arrange automatically*, and any other option as a choice under *Drawing* — built from the
// declaration, with no option named in the component.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import DiagramRenderingOptions from '../DiagramRenderingOptions.vue'
import type { RenderingOption } from '../../../domain/schemas/diagramStructure'

const CHOICE: RenderingOption = {
  name: 'direction', label: 'Direction', description: 'Which way it reads.', default: 'down', switch: null,
  values: [{ value: 'down', label: 'Down' }, { value: 'across', label: 'Across' }],
}
const SWITCH: RenderingOption = {
  name: 'any_boxes', label: 'Draw some boxes automatically', description: 'Boxes.', default: 'auto',
  values: [{ value: 'auto', label: 'Automatically' }, { value: 'mine', label: 'Mine' }],
  switch: { on: 'auto', off: 'mine', short_label: 'Some boxes', computes: 'type' },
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
  it('draws a switch as a checkbox in the Automatic group and a choice under Drawing', async () => {
    const host = await mounted({}, [])

    const automatic = host.querySelector('[data-testid="diagram-automatic-options"]')
    const box = automatic?.querySelector<HTMLInputElement>('[data-testid="rendering-option-any_boxes"]')
    expect(box?.type).toBe('checkbox')
    expect(box?.checked).toBe(true)
    expect(automatic?.textContent).toContain('Draw some boxes automatically')
    const arrange = automatic?.querySelector<HTMLInputElement>('[data-testid="automatic-arrange"]')
    expect(arrange?.checked && arrange.disabled).toBe(true)
    const drawing = host.querySelector('[data-testid="diagram-rendering-options"]')
    expect(drawing?.querySelector('select[data-testid="rendering-option-direction"]')).not.toBeNull()
    expect(drawing?.querySelector('[data-testid="rendering-option-any_boxes"]')).toBeNull()
  })

  it('chooses the off value when unchecked and the on value when checked', async () => {
    const chosen: [string, string][] = []
    const host = await mounted({ any_boxes: 'mine' }, chosen)
    const box = host.querySelector<HTMLInputElement>('[data-testid="rendering-option-any_boxes"]')
    expect(box?.checked).toBe(false)

    box?.click()
    await nextTick()

    expect(chosen).toEqual([['any_boxes', 'auto']])
  })
})
