// @vitest-environment jsdom
//
// The diagram page's relation panel lists what a held relation's line states as a portable file's panel does
// (`lineFacts`): a data-type relation's note under "Description", its navigability where it is one way, and its
// qualifiers where it has any. A default is not listed.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import RelationLineFacts from '../RelationLineFacts.vue'
import type { LineWords } from '../../lib/readingWords'

let app: App | null = null
let host: HTMLDivElement

const facts = async (relation: LineWords): Promise<(string | null)[]> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(RelationLineFacts, { relation }) })
  app.mount(host)
  await nextTick()
  return [...host.querySelectorAll('dt, dd')].map((one) => one.textContent)
}

afterEach(() => { app?.unmount(); app = null; host.remove() })

describe('a held data-type relation on the page', () => {
  it('lists its note as its description, its one-way navigability and its qualifiers at each end', async () => {
    expect(await facts({
      source_name: 'Bank', target_name: 'Account', note: 'Held per branch.', tgt_navigable: true,
      src_qualifiers: [{ name: 'account number', type: 'String' }], tgt_qualifiers: [{ name: '', type: 'Code' }],
    })).toEqual([
      'Description', 'Held per branch.', 'Navigability', 'Navigable towards Account only',
      'Qualifiers', 'Qualified at Bank by account number; Qualified at Account by Code',
    ])
  })

  it('lists no default: navigable both ways, or neither, and no qualifiers or note', async () => {
    expect(await facts({
      source_name: 'Bank', target_name: 'Account', note: '', src_navigable: true, tgt_navigable: true,
      src_qualifiers: [], tgt_qualifiers: null,
    })).toEqual([])
  })
})
