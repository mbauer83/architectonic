// @vitest-environment jsdom
//
// A step the author must choose how to take (CC-B11): Cancel holds the focus on arrival, the first option is chosen,
// an option needing a value is completed by its list, and the red action takes the chosen option as one step.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import type { ChoicePrompt } from '../../../domain/canvasMenu'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import CanvasChoicePrompt from '../CanvasChoicePrompt.vue'

let app: App | null = null
let host: HTMLDivElement
const decided: (readonly PartCommand[])[] = []
let cancelled = 0

const remove = (to: string | null): readonly PartCommand[] => [{ op: 'diagram.part.remove', node: 'id',
  resolution: to ? { choice: 'retarget-references', to } : { choice: 'clear-references' } }]
const prompt: ChoicePrompt = {
  title: 'Delete Id?', lead: '1 field on this diagram is typed by it:',
  items: [{ name: 'Artifact.artifact_id', rest: ' : Id {id}' }], question: 'What should the fields be typed by?',
  options: [
    { label: 'Leave them untyped', detail: 'no type until you choose one', commands: remove(null) },
    { label: 'Retype them to…', detail: null, values: [{ label: 'Artifact', commands: remove('art') },
      { label: 'Diagram', commands: remove('dia') }] },
  ],
  action: 'Delete Id',
}

const mount = async () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasChoicePrompt, { prompt, onDecide: (commands: readonly PartCommand[]) =>
    decided.push(commands), onCancel: () => { cancelled += 1 } }) })
  app.mount(host)
  await nextTick()
  await nextTick()
}
const action = () => host.querySelector<HTMLButtonElement>('[data-testid="choice-action"]')

afterEach(() => { app?.unmount(); app = null; host.remove(); decided.length = 0; cancelled = 0 })

describe('a choice before a step (CC-B11)', () => {
  it('lists what it is about, focuses Cancel, and takes the first option by default', async () => {
    await mount()

    expect(host.querySelector('li')?.textContent).toBe('Artifact.artifact_id : Id {id}')
    expect(document.activeElement?.textContent?.trim()).toBe('Cancel')
    action()?.click()
    expect(decided).toEqual([remove(null)])
  })

  it('takes an option completed by the value chosen in its list', async () => {
    await mount()
    const select = host.querySelector<HTMLSelectElement>('[data-testid="choice-value"]')
    if (!select) throw new Error('no list')
    select.value = '1'
    select.dispatchEvent(new Event('change'))
    await nextTick()

    expect(host.querySelectorAll('.choice__option.chosen')[0]?.textContent).toContain('Retype them to…')
    action()?.click()
    expect(decided).toEqual([remove('dia')])
  })

  it('cancels with Esc, taking nothing', async () => {
    await mount()
    host.querySelector('[role="alertdialog"]')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape',
      bubbles: true }))

    expect(cancelled).toBe(1)
    expect(decided).toEqual([])
  })
})
