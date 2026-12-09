// @vitest-environment jsdom
//
// The list of a review's changes: a select-all box in its header, every included change saying why, and a
// change that cannot be accepted saying why in words, focusable, with no way to check it.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import ReviewChangeList from '../ReviewChangeList.vue'
import type { ReviewedChange } from '../../../domain/schemas/reviews'
import { EMPTY_SELECTION, choose, type ReviewSelection } from '../../../domain/reviewSelection'

const change = (artifact_id: string, kind: ReviewedChange['kind'], over: Partial<ReviewedChange> = {}): ReviewedChange => ({
  kind, artifact_id, name: artifact_id, status: 'added', standing: 'open', digest: `d-${artifact_id}`, fields: [],
  needs: [], needed_by: [], moves_with: [], blocked_by: null, ...over,
})
const gateway = change('Payment Gateway', 'entity')
const relation = change('Gateway → Ledger', 'relation', { needs: [{ kind: 'entity', artifact_id: 'Payment Gateway' }] })
const ledger = change('Ledger', 'entity', { standing: 'moved_upstream' })
const changes = [gateway, relation, ledger]

let app: App | null = null
let host: HTMLDivElement
const events: string[] = []

const mounted = async (selection: ReviewSelection): Promise<HTMLElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(ReviewChangeList, {
      changes, selection, focused: null, opened: new Set<string>(),
      onToggleAll: () => events.push('all'), onToggle: (one: ReviewedChange) => events.push(`toggle ${one.name}`),
    }),
  })
  app.mount(host)
  await nextTick()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove(); events.length = 0 })

describe('the list of a review’s changes', () => {
  it('offers to select every change that can be accepted, and says why the others cannot', async () => {
    const list = await mounted(EMPTY_SELECTION)
    const all = list.querySelector<HTMLInputElement>('[data-testid="review-select-all"]')!

    all.click()

    expect(all.parentElement?.textContent).toContain('Select all 2 that can be accepted')
    expect(list.textContent).toContain('Ledger: main changed it after it was proposed')
    expect(events).toEqual(['all'])
  })

  it('says why an included change is selected', async () => {
    const list = await mounted(choose(changes, EMPTY_SELECTION, relation))
    const row = [...list.querySelectorAll('[data-testid="review-change"]')].find((one) => one.textContent?.includes('Payment Gateway'))!

    expect(row.textContent).toContain('included: needed by Gateway → Ledger')
    expect(row.getAttribute('aria-selected')).toBe('true')
    expect(list.querySelector<HTMLInputElement>('[data-testid="review-select-all"]')!.indeterminate).toBe(false)
  })

  it('keeps a change that cannot be accepted focusable and unselectable, its reason tied to it', async () => {
    const list = await mounted(EMPTY_SELECTION)
    const row = [...list.querySelectorAll<HTMLElement>('[data-testid="review-change"]')].find((one) => one.querySelector('.review-row__name')?.textContent === 'Ledger')!

    expect(row.getAttribute('aria-disabled')).toBe('true')
    expect(row.querySelector<HTMLInputElement>('input')!.disabled).toBe(true)
    expect(document.getElementById(row.getAttribute('aria-describedby')!)?.textContent).toContain('main changed it')
  })
})
