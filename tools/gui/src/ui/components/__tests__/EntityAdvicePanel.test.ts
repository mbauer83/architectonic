// @vitest-environment jsdom
//
// Advice on the entity page is as loud as the element's status says: on a draft a small marker with a
// count and no list in view, on an active element one summary line per kind that opens to its items.
// A derived relationship's item reads in words from its data. An accepted one is shown as
// "Accepted: …" in its place, and accepting or withdrawing emits the set to store.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import EntityAdvicePanel from '../EntityAdvicePanel.vue'
import { acknowledging, adviceCountLabel, adviceItemWords, hasAReason, withdrawing } from '../entityAdvice'
import type { EntityAdvice } from '../../../domain/schemas/entities'

const OPEN = {
  severity: 'advice' as const,
  code: 'A341',
  message: "'Handle Order' is a process, an ordered sequence, but nothing orders its 2 composed parts",
  details: { artifact_id: 'PRC@1.a.handle-order', name: 'Handle Order', status: 'draft', parts: ['a', 'b'] },
}
const A341 = { code: 'A341', count: 1, title: 'unordered', summary: '1 ordered sequence has unordered parts' }

const step = (connection_type: string, reaches: string, forward = true) => ({ connection_type, reaches, forward })
const derived = (name: string, held = false) => ({
  severity: 'advice' as const,
  code: 'A127',
  message: `'archimate-serving' from 'Backend' to '${name}' is a derived relationship: it stands for …`,
  details: {
    artifact_id: 'APP@1.a.backend', name: 'Backend', status: 'active', parts: [`APP@2.b.${name}`],
    relationship: {
      connection_type: 'archimate-serving',
      other_end: { artifact_id: `APP@2.b.${name}`, name },
      held,
      routes: [
        [step('archimate-aggregation', 'application-interface'), step('archimate-assignment', 'application-service'),
          step('archimate-serving', 'application-component')],
        [step('archimate-realization', 'application-service'), step('archimate-serving', 'application-component')],
      ],
    },
  },
})
const A127 = (count: number) => ({
  code: 'A127', count, title: 'derived', summary: `${count} relationships stand for chains of direct ones`,
})
const DERIVED = [derived('CLI Interface'), derived('Archive'), derived('Mailer')]

let app: App | null = null
let host: HTMLDivElement
let emitted: unknown[] = []

const mount = async (advice: EntityAdvice): Promise<HTMLDivElement> => {
  emitted = []
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(EntityAdvicePanel, { advice, onAcknowledge: (entries: unknown) => emitted.push(entries) }),
  })
  app.mount(host)
  await nextTick()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove() })

describe('advice by status', () => {
  it('is a small marker with a count on a draft, not a listing', async () => {
    const root = await mount({ presentation: 'marker', kinds: [A341], open: [OPEN], accepted: [] })

    const marker = root.querySelector('[data-testid="advice-marker"]')
    expect(marker?.tagName).toBe('DETAILS')
    expect(marker?.hasAttribute('open')).toBe(false)
    expect(root.querySelector('.marker-summary')?.textContent?.trim()).toBe('1 advice')
    expect(root.querySelector('[data-testid="advice-list"]')).toBeNull()
  })

  it('is a summary line on an active element, which opens to the finding', async () => {
    const root = await mount({ presentation: 'listed', kinds: [A341], open: [OPEN], accepted: [] })

    const list = root.querySelector('[data-testid="advice-list"]')
    expect(list).not.toBeNull()
    expect(list?.textContent).toContain('1 ordered sequence has unordered parts')
    expect(list?.textContent).not.toContain('nothing orders its 2 composed parts')
    expect(root.querySelector('[data-testid="advice-marker"]')).toBeNull()

    ;(root.querySelector('.kind-summary') as HTMLButtonElement).click()
    await nextTick()
    expect(list?.textContent).toContain('nothing orders its 2 composed parts')
  })

  it('shows an accepted advice as "Accepted: …" in its place', async () => {
    const root = await mount({
      presentation: 'listed', kinds: [], open: [], accepted: [{ code: 'A341', title: 'unordered', reason: 'A checklist.' }],
    })

    expect(root.querySelector('[data-testid="advice-accepted"]')?.textContent).toContain('Accepted: A checklist.')
    expect(root.querySelector('[data-testid="advice-list"]')).toBeNull()
  })

  it('renders nothing when there is nothing to say', async () => {
    const root = await mount({ presentation: 'listed', kinds: [], open: [], accepted: [] })

    expect(root.querySelector('[data-testid="entity-advice"]')).toBeNull()
  })

  it('emits the acknowledgement set when an advice is accepted with a reason', async () => {
    const root = await mount({ presentation: 'listed', kinds: [A341], open: [OPEN], accepted: [] })

    ;(root.querySelector('.kind-summary') as HTMLButtonElement).click()
    await nextTick()
    ;(root.querySelector('.accept-start') as HTMLButtonElement).click()
    await nextTick()
    const input = root.querySelector('.accept-reason') as HTMLInputElement
    input.value = '  A checklist.  '
    input.dispatchEvent(new Event('input'))
    await nextTick()
    ;(root.querySelector('.accept-form') as HTMLFormElement).dispatchEvent(new Event('submit'))
    await nextTick()

    expect(emitted).toEqual([[{ code: 'A341', reason: 'A checklist.' }]])
  })
})

describe('collapsed by kind', () => {
  it('renders one closed line per kind, with its count, and no items', async () => {
    const root = await mount({
      presentation: 'listed',
      kinds: [A127(3), A341],
      open: [...DERIVED, { ...OPEN, details: { ...OPEN.details, status: 'active' } }],
      accepted: [],
    })

    const lines = [...root.querySelectorAll('[data-testid="advice-kind"]')]
    expect(lines.map((line) => line.getAttribute('data-code'))).toEqual(['A127', 'A341'])
    expect(lines[0]?.textContent).toContain('3 relationships stand for chains of direct ones')
    expect([...root.querySelectorAll('.kind-summary')].map((b) => b.getAttribute('aria-expanded')))
      .toEqual(['false', 'false'])
    expect(root.querySelectorAll('[data-testid="advice-item"]')).toHaveLength(0)
  })

  it('opens one kind to its items and closes it again, by a real button', async () => {
    const root = await mount({ presentation: 'listed', kinds: [A127(3)], open: DERIVED, accepted: [] })
    const button = root.querySelector('.kind-summary') as HTMLButtonElement

    expect(button.tagName).toBe('BUTTON')
    expect(button.type).toBe('button')
    button.focus()
    expect(document.activeElement).toBe(button)
    button.click()
    await nextTick()
    expect(button.getAttribute('aria-expanded')).toBe('true')
    expect(root.querySelectorAll('[data-testid="advice-item"]')).toHaveLength(3)
    expect(root.querySelector(`#${button.getAttribute('aria-controls')}`)).not.toBeNull()

    button.click()
    await nextTick()
    expect(button.getAttribute('aria-expanded')).toBe('false')
    expect(root.querySelectorAll('[data-testid="advice-item"]')).toHaveLength(0)
  })

  it('accepts a kind once, from the opened list', async () => {
    const root = await mount({ presentation: 'listed', kinds: [A127(3)], open: DERIVED, accepted: [] })
    ;(root.querySelector('.kind-summary') as HTMLButtonElement).click()
    await nextTick()

    expect(root.querySelectorAll('.accept-start')).toHaveLength(1)
  })

  it('reads a derived relationship from its data, never from the message', async () => {
    const root = await mount({
      presentation: 'listed', kinds: [A127(1)], open: [derived('CLI Interface')], accepted: [],
    })
    ;(root.querySelector('.kind-summary') as HTMLButtonElement).click()
    await nextTick()

    const item = root.querySelector('[data-testid="advice-item"]')?.textContent ?? ''
    expect(item).toContain('serving → CLI Interface')
    expect(item).toContain(
      'stands for aggregation → application interface, assignment → application service, serving → CLI Interface',
    )
    expect(item).toContain('(or 1 other chain)')
    expect(item).not.toContain('archimate-')
  })
})

describe('an advice item in words', () => {
  it('says a held route is repeated, and a backwards step by its arrow', () => {
    const finding = derived('Ledger', true)
    const words = adviceItemWords({
      ...finding,
      details: { ...finding.details, relationship: { ...finding.details.relationship,
        routes: [[step('archimate-assignment', 'node'), step('archimate-realization', 'application-component', false)]] } },
    })

    expect(words.chain).toBe('repeats what the model holds: assignment → node, realization ← Ledger')
  })

  it('says so where the ontology names no chain for a derived relationship', () => {
    const finding = derived('Ledger')
    const words = adviceItemWords({
      ...finding, details: { ...finding.details, relationship: { ...finding.details.relationship, routes: [] } },
    })

    expect(words).toEqual({
      lead: 'serving → Ledger',
      chain: 'a derived relationship the ontology lets a model store; its rules name no chain for it',
    })
  })

  it('falls back to the message where the finding carries no relationship', () => {
    expect(adviceItemWords(OPEN)).toEqual({ lead: OPEN.message, chain: '' })
  })
})

describe('the acknowledgement set an edit sends', () => {
  const stored = [{ code: 'A341', title: 't', reason: 'old' }]

  it('replaces an earlier acknowledgement of the same code', () => {
    expect(acknowledging(stored, 'A341', ' new ')).toEqual([{ code: 'A341', reason: 'new' }])
  })

  it('withdraws one, leaving the rest', () => {
    expect(withdrawing(stored, 'A341')).toEqual([])
  })

  it('counts without listing', () => {
    expect(adviceCountLabel(1)).toBe('1 advice')
    expect(adviceCountLabel(3)).toBe('3 advice')
  })

  it('needs a reason', () => {
    expect(hasAReason('   ')).toBe(false)
    expect(hasAReason('deliberate')).toBe(true)
  })
})
