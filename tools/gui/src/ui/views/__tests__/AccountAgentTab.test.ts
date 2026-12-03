// @vitest-environment jsdom
//
// Connecting an agent: the token step offers nothing until the account's tokens are read. It offered
// "Make a token" while they loaded, so a click in that moment led an account that had tokens to a token
// page whose form stays closed behind "New token".

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import AccountAgentTab from '../account/AccountAgentTab.vue'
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
const token = {
  id: 'tok_1', name: 'laptop agent', created_at: NOW - 100, expires_at: NOW + 1000, revoked_at: null,
  last_used_at: null, last_address: null, used_from_a_new_address: false, addresses: [],
  scope: { engagements: ['ENG-A'], write: true, spaces: [], assurance: false, destructive: false },
}
const state = {
  mode: 'required', transport: 'http', authenticated: true, client_address: null, notices: [], mask: null,
  sso: null, engagements: ['ENG-A'], grants: null, engagement: 'ENG-A',
  principal: {
    id: 'usr_1', login: 'ada', display_name: 'Ada', system_administrator: false, credential: 'session',
    password_change_required: false, profile: null,
  },
  password_rule: { minimum_length: 15, maximum_length: 1024, conditions: [] },
}

/** The tab, its server answering the access state and then the tokens only when `release` is called. */
const shown = async () => {
  let release: (items: unknown[]) => void = () => undefined
  const tokens = new Promise<Response>((resolve) => {
    release = (items) => resolve(json(200, { items, next_cursor: null, total: items.length }))
  })
  vi.stubGlobal('fetch', vi.fn((address: string) => {
    if (address.includes('/access/tokens')) return tokens
    if (address.includes('client-configuration')) return Promise.resolve(json(200, { items: [] }))
    return Promise.resolve(json(200, state))
  }))
  await loadAccess()
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: AccountAgentTab }] })
  await router.push('/account/agent')
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(AccountAgentTab) })
  app.use(router)
  app.mount(host)
  await settle()
  return release
}

const makeLink = () => [...host.querySelectorAll('a')].find((link) => link.textContent?.trim() === 'Make a token')

beforeEach(() => resetAccessForTest())
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('the token step of connecting an agent', () => {
  it('offers no new token while the tokens are being read', async () => {
    const release = await shown()

    expect(makeLink()).toBeUndefined()

    release([token])
    await settle()
    expect(makeLink()).toBeUndefined()
    expect(host.querySelector('select[aria-label="Token"]')).not.toBeNull()
  })

  it('offers a new token once it has read that there is none', async () => {
    const release = await shown()

    release([])
    await settle()

    expect(makeLink()).not.toBeUndefined()
  })
})
