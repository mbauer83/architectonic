// @vitest-environment jsdom
//
// A data-type relation's `note` is one concept with one name: the relation panel shows it as "Description", and
// the editor's relation row labels the same field "Description" too. A classifier's note stays a note. The stored
// key is `note` on both.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import ConnRow from '../ConnRow.vue'
import DatatypeNoteSection from '../DatatypeNoteSection.vue'
import { modelServiceKey } from '../../../keys'
import type { ModelService } from '../../../../application/ModelService'

let app: App | null = null
let host: HTMLDivElement

const mount = async (render: () => ReturnType<typeof h>): Promise<HTMLDivElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render })
  // Neither end is bound to a model element, so the row asks the service nothing.
  app.provide(modelServiceKey, {} as ModelService)
  app.mount(host)
  await nextTick()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove() })

const classifiers = [
  { id: 'bank', classifier_kind: 'class' as const, label: 'Bank' },
  { id: 'account', classifier_kind: 'class' as const, label: 'Account' },
]

describe('a relation row\'s note', () => {
  it('is labelled Description, where the relation has one', async () => {
    const root = await mount(() => h(ConnRow, {
      conn: { id: 'as1', conn_type: 'dt-association', source: 'bank', target: 'account', note: 'Held per branch.' },
      classifiers, generalizationSets: [],
    }))

    expect(root.querySelector('.note-header span')?.textContent).toBe('Description')
    expect(root.querySelector('textarea')?.getAttribute('aria-label')).toBe('Description')
  })

  it('is offered as a Description to add, where it has none', async () => {
    const root = await mount(() => h(ConnRow, {
      conn: { id: 'as1', conn_type: 'dt-association', source: 'bank', target: 'account' },
      classifiers, generalizationSets: [],
    }))

    expect(root.querySelector('.add-note')?.textContent?.trim()).toBe('+ Description')
  })

  it('stays a Note on a classifier', async () => {
    const root = await mount(() => h(DatatypeNoteSection, { note: 'Drawn on the picture.' }))

    expect(root.querySelector('.note-header span')?.textContent).toBe('Note')
  })
})
