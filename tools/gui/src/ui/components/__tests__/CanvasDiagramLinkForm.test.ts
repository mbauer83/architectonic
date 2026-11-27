// @vitest-environment jsdom
//
// "Reference over…" finds the diagram it refers to by typing (SQ-26): the stored diagrams whose name holds what is
// typed, and — where none is named exactly that — "+ New sequence diagram '…', opened after Save", which is kept as a
// new diagram to create at Save rather than as a stored one.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import type { DiagramLinkForm } from '../../../domain/canvasMenu'
import { modelServiceKey } from '../../keys'
import CanvasDiagramLinkForm from '../CanvasDiagramLinkForm.vue'

let app: App | null = null
let host: HTMLDivElement
const events: Array<[string, readonly string[], unknown]> = []

const form: DiagramLinkForm = {
  title: 'Reference over', partsLabel: 'Covers', diagramType: 'sequence', diagramNoun: 'sequence diagram',
  current: null, make: () => [], parts: [{ id: 'a', label: 'Shop', checked: true }],
}
const stored = { items: [{ artifact_id: 'SEQ@1.a.stage', name: 'Stage and Commit a Change' },
  { artifact_id: 'SEQ@2.b.start', name: 'Start a Promotion' }] }

const settle = async () => {
  for (let i = 0; i < 4; i += 1) await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 0))
}
const mount = async () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasDiagramLinkForm, { form,
    onKeep: (parts: readonly string[], diagram: unknown) => events.push(['keep', parts, diagram]),
    onCreate: (parts: readonly string[], name: string) => events.push(['create', parts, name]) }) })
  app.provide(modelServiceKey, { listDiagrams: () => Effect.succeed(stored) } as never)
  app.mount(host)
  await settle()
  return host.querySelector('input[aria-label="Refers to"]') as HTMLInputElement
}
const type = async (input: HTMLInputElement, text: string) => {
  input.value = text
  input.dispatchEvent(new Event('input'))
  await nextTick()
}
const options = () => [...host.querySelectorAll('[role="option"]')].map((one) => one.textContent?.trim())
const press = async (input: HTMLInputElement, key: string) => {
  input.dispatchEvent(new KeyboardEvent('keydown', { key, cancelable: true }))
  await nextTick()
}

afterEach(() => { app?.unmount(); app = null; host.remove(); events.length = 0 })

describe('choosing what a reference refers to', () => {
  it('offers a new sequence diagram named as typed, after the stored ones that match', async () => {
    const input = await mount()
    await type(input, 'Sta')

    expect(options()).toEqual(['Stage and Commit a Change', 'Start a Promotion',
      '+ New sequence diagram “Sta”, opened after Save'])
  })

  it('keeps the new diagram to be created at Save, with the parts checked', async () => {
    const input = await mount()
    await type(input, 'Settle a Payment')
    expect(options()).toEqual(['+ New sequence diagram “Settle a Payment”, opened after Save'])

    await press(input, 'Enter')
    await press(input, 'Enter')

    expect(events).toEqual([['create', ['a'], 'Settle a Payment']])
  })

  it('does not offer a new one where a stored diagram is named exactly as typed', async () => {
    const input = await mount()
    await type(input, 'start a promotion')

    expect(options()).toEqual(['Start a Promotion'])
  })
})
