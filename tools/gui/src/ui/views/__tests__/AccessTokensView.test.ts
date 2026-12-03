// @vitest-environment jsdom
//
// A user's own tokens: the form at once when there is none, a refusal on its field naming the limit, a
// new token shown once with Copy focused, and an ended token listed with a replacement offered.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import AccessTokensView from '../AccessTokensView.vue'
import { loadAccess, resetAccessForTest } from '../../composables/useAccess'

let app: App | null = null
let host: HTMLDivElement

const NOW = Math.floor(Date.now() / 1000)
const settle = async () => {
  for (let turn = 0; turn < 6; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })
const token = (over: Record<string, unknown> = {}) => ({
  id: 'tok_1', name: 'laptop agent', created_at: NOW - 100, expires_at: NOW + 1000, revoked_at: null,
  last_used_at: null, last_address: null, used_from_a_new_address: false, addresses: [],
  scope: { engagements: ['ENG-A'], write: true, spaces: [], assurance: false, destructive: false }, ...over,
})
const state = {
  mode: 'required', transport: 'http', authenticated: true, client_address: null, notices: [], mask: null,
  sso: null, engagements: ['ENG-A'], grants: null, engagement: 'ENG-A',
  principal: {
    id: 'usr_1', login: 'ada', display_name: 'Ada', system_administrator: false, credential: 'session',
    password_change_required: false, profile: null,
  },
  password_rule: { minimum_length: 15, maximum_length: 1024, conditions: [] },
}

/** The mask of an account that reads the engagement's spaces `front` and `back`, and not `closed`. */
const maskWithSpaces = {
  version: 'm1',
  cells: [
    { repository: 'ENG-A', space: null, kind: 'entity', type: '', read: true, write: true },
    { repository: 'ENG-A', space: 'front', kind: 'entity', type: '', read: true, write: true },
    { repository: 'ENG-A', space: 'back', kind: 'entity', type: '', read: true, write: false },
    { repository: 'ENG-A', space: 'closed', kind: 'entity', type: '', read: false, write: false },
  ],
}

/** The page, its server answering the access state and then `answers` in order. */
const shown = async (answers: Response[], access: Record<string, unknown> = state) => {
  const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>()
  fetched.mockResolvedValueOnce(json(200, access))
  for (const answer of answers) fetched.mockResolvedValueOnce(answer)
  vi.stubGlobal('fetch', fetched)
  await loadAccess()
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: AccessTokensView }] })
  await router.push('/account/tokens')
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(AccessTokensView) })
  app.use(router)
  app.mount(host)
  await settle()
  return fetched
}

const page = { items: (items: unknown[]) => json(200, { items, next_cursor: null, total: items.length }) }

beforeEach(() => resetAccessForTest())
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('the token page', () => {
  it('opens on the form when there is no token, with the reach restated', async () => {
    await shown([page.items([])])

    expect(host.querySelector('[data-testid="token-form"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="token-summary"]')?.textContent).toContain('Reads in ENG-A, for 30 days.')
  })

  it('lists the tokens before the form, which opens on New token', async () => {
    await shown([page.items([token()])])

    expect(host.querySelector('[data-testid="token-form"]')).toBeNull()
    expect(host.textContent).toContain('laptop agent')
  })

  it('shows a refused lifetime on its field, naming the limit', async () => {
    await shown([page.items([]), json(422, {
      detail: {
        code: 'validation_error', message: 'A token lives between 1 and 90 days.', request_id: 'r',
        details: { field_errors: [{ field: 'lifetime_days', message: 'A token lives between 1 and 90 days.' }] },
      },
    })])
    const form = host.querySelector<HTMLFormElement>('[data-testid="token-form"]')
    form?.dispatchEvent(new Event('submit'))
    await settle()

    expect(host.querySelector('[data-testid="lifetime-refused"]')?.textContent).toContain('between 1 and 90 days')
  })

  it('shows a new token once, with Copy focused', async () => {
    await shown([
      page.items([]),
      json(201, { token: 'arch_pat_secret', record: token() }),
      json(200, { snippets: [{ id: 'rest', title: 'REST', language: 'sh', text: 'curl -H "$ARCH_TOKEN"' }] }),
      page.items([token()]),
    ])
    host.querySelector<HTMLFormElement>('[data-testid="token-form"]')?.dispatchEvent(new Event('submit'))
    await settle()

    expect(host.querySelector('[data-testid="token-text"]')?.textContent).toBe('arch_pat_secret')
    expect(document.activeElement?.textContent?.trim()).toBe('Copy')
    expect(host.querySelector('[data-snippet="rest"]')?.textContent).not.toContain('arch_pat_secret')
  })

  it('offers no spaces where the account reads none', async () => {
    await shown([page.items([])])

    expect(host.querySelector('[data-testid="token-spaces"]')).toBeNull()
  })

  it('narrows a new token to the spaces chosen, and restates them', async () => {
    const fetched = await shown([
      page.items([]),
      json(201, { token: 'arch_pat_secret', record: token() }),
      json(200, { snippets: [] }),
      page.items([token()]),
    ], { ...state, mask: maskWithSpaces })
    const offered = [...host.querySelectorAll<HTMLInputElement>('[data-testid="token-spaces"] input')]
    expect(offered.map((input) => input.value)).toEqual(['back', 'front'])

    const front = offered.find((input) => input.value === 'front')
    if (front) { front.checked = true; front.dispatchEvent(new Event('change')) }
    await settle()
    expect(host.querySelector('[data-testid="token-summary"]')?.textContent)
      .toContain('Reads in ENG-A (space front only), for 30 days.')
    host.querySelector<HTMLFormElement>('[data-testid="token-form"]')?.dispatchEvent(new Event('submit'))
    await settle()

    const sent = fetched.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(sent?.[1]?.body as string)).toMatchObject({ engagements: ['ENG-A'], spaces: ['front'] })
  })

  it('shows the spaces a listed token is narrowed to', async () => {
    await shown([page.items([token({
      scope: { engagements: ['ENG-A'], write: true, spaces: ['front'], assurance: false, destructive: false },
    })])])

    expect(host.textContent).toContain('ENG-A (space front only) · read and write')
  })

  it('keeps a token that expired lately, greyed, with a replacement offered', async () => {
    await shown([page.items([token({ expires_at: NOW - 60 })])])

    expect(host.textContent).toContain('expired')
    expect([...host.querySelectorAll('button')].some((button) => button.textContent?.includes('Create a replacement')))
      .toBe(true)
  })
})
