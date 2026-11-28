// @vitest-environment jsdom
//
// DT-14: a one-line entry says while typing why what is typed cannot be taken, as a refusal under the line, and
// `Enter` keeps nothing then; once the text may stand the refusal goes and `Enter` keeps it.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import type { LineEntry } from '../../../domain/canvasMenu'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import CanvasLineEntry from '../CanvasLineEntry.vue'

let app: App | null = null
let host: HTMLDivElement
const kept: (readonly PartCommand[])[] = []

const edit = (value: string): readonly PartCommand[] => [{ op: 'diagram.part.edit', node: 'c1', fields: { m: value } }]
const entry: LineEntry = {
  title: 'Multiplicity at Artifact', placeholder: 'n..m', initial: '1', keys: [], suggest: () => [], warn: () => null,
  refuses: (typed) => (typed === '*' ? 'at most 1' : null),
  make: (typed) => (typed === '*' ? { refused: 'at most 1' } : { commands: edit(typed) }),
}

const mount = async () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasLineEntry, { entry, onKeep: (commands: readonly PartCommand[]) =>
    kept.push(commands) }) })
  app.mount(host)
  await nextTick()
  return host.querySelector('input') as HTMLInputElement
}
const type = async (input: HTMLInputElement, text: string) => {
  input.value = text
  input.dispatchEvent(new Event('input'))
  await nextTick()
}
const press = (input: HTMLInputElement) => input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))

afterEach(() => { app?.unmount(); app = null; host.remove(); kept.length = 0 })

describe('a one-line entry refusing while typing (DT-14)', () => {
  it('says the refusal under the line as soon as it is typed, and keeps nothing on Enter', async () => {
    const input = await mount()
    await type(input, '*')

    expect(host.querySelector('[data-testid="line-entry-refused"]')?.textContent?.trim()).toBe('at most 1')
    press(input)
    expect(kept).toEqual([])
  })

  it('drops the refusal once the text may stand, and keeps it on Enter', async () => {
    const input = await mount()
    await type(input, '*')
    await type(input, '0..1')

    expect(host.querySelector('[data-testid="line-entry-refused"]')).toBeNull()
    press(input)
    expect(kept).toEqual([edit('0..1')])
  })

  it('forgets what Enter refused once the line changes, however it changes (pasted, filled)', async () => {
    const input = await mount()
    await type(input, '*')
    press(input)
    await nextTick()
    await type(input, '0..1')

    expect(host.querySelector('[data-testid="line-entry-refused"]')).toBeNull()
  })
})
