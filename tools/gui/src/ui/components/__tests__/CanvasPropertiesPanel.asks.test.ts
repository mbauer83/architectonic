// @vitest-environment jsdom
//
// DT-7: a choice that takes other things away asks first — the panel hands the question on instead of applying the
// choice, and shows the value the part still holds; a choice that takes nothing is applied at once.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import type { Confirmation } from '../../../domain/canvasMenu'
import type { PropertiesSheet } from '../../../domain/canvasProperties'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import CanvasPropertiesPanel from '../CanvasPropertiesPanel.vue'

let app: App | null = null
let host: HTMLDivElement
const applied: (readonly PartCommand[])[] = []
const asked: Confirmation[] = []

const edit = (kind: string): readonly PartCommand[] => [{ op: 'diagram.part.edit', node: 'c', fields: { kind } }]
const question: Confirmation = { title: 'Make C an enumeration?', lead: 'C has 1 field:', items: ['a'], remains: null,
  action: 'Change kind and remove them', commands: edit('enumeration') }
const sheet: PropertiesSheet = { heading: 'C', kind: 'class', fields: [{ control: 'choice', key: 'kind', label: 'Kind',
  value: 'class', choices: [{ value: 'class', label: 'Class', commands: edit('class') },
    { value: 'datatype', label: 'Data type', commands: edit('datatype') },
    { value: 'enumeration', label: 'Enumeration', commands: edit('enumeration'), asks: question }] }] }

const mount = async () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasPropertiesPanel, { sheet, count: 1, node: 'c', findings: [],
    onApply: (commands: readonly PartCommand[]) => applied.push(commands),
    onAsk: (one: Confirmation) => asked.push(one) }) })
  app.mount(host)
  await nextTick()
}
const choose = async (value: string) => {
  const select = host.querySelector('select')
  if (!select) throw new Error('no select')
  select.value = value
  select.dispatchEvent(new Event('change'))
  await nextTick()
}

afterEach(() => { app?.unmount(); app = null; host.remove(); applied.length = 0; asked.length = 0
  window.localStorage.clear() })

describe('a choice in the Properties panel', () => {
  it('that takes other things away asks first and still shows the value held', async () => {
    await mount()
    await choose('enumeration')

    expect(asked).toEqual([question])
    expect(applied).toEqual([])
    expect(host.querySelector('select')?.value).toBe('class')
  })

  it('that takes nothing is applied at once', async () => {
    await mount()
    await choose('datatype')

    expect(applied).toEqual([edit('datatype')])
    expect(asked).toEqual([])
  })
})
