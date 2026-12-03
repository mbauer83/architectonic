// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import AccountMenu from '../AccountMenu.vue'
import { loadAccess, resetAccessForTest } from '../../composables/useAccess'

/**
 * The account control: the reader's roles here answer what they may do, and Administration is offered
 * only to those who administer something.
 */

let app: App | null = null
let host: HTMLElement = document.createElement('div')

const grant = (role: string) => ({
  subject_kind: 'account', subject_id: 'acc_1', role, engagement: 'ENG-A', space: null, expires_at: null,
})

const answer = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status: 200 }))

const shown = async (roles: string[], systemAdministrator = false, mode = 'required') => {
  vi.stubGlobal('fetch', vi.fn((input: string) => input.includes('/access/tokens')
    ? answer({ items: [], next_cursor: null, total: 0 })
    : answer({
      mode, transport: 'http', authenticated: true, client_address: null, notices: [], mask: null, sso: null,
      engagements: ['ENG-A'], engagement: 'ENG-A', password_rule: { minimum_length: 15, maximum_length: 1024, conditions: [] },
      principal: {
        id: 'acc_1', login: 'ada@example.org', display_name: 'Ada Brandt', system_administrator: systemAdministrator,
        credential: 'session', password_change_required: false, profile: null,
      },
      grants: { direct: roles.map(grant), through_groups: [] },
    })))
  await loadAccess()
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: { render: () => null } }] })
  await router.push('/')
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(AccountMenu) })
  app.use(router)
  app.mount(host)
  await nextTick()
  return host
}

const opened = async (page: HTMLElement) => {
  page.querySelector<HTMLButtonElement>('[aria-haspopup="menu"]')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }))
  await nextTick()
  await nextTick()
  return page
}

const entries = (page: HTMLElement) =>
  [...page.querySelectorAll('[role="menuitem"]')].map((item) => item.textContent?.replace(/\s+/g, ' ').trim())

beforeEach(() => resetAccessForTest())
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('the account control', () => {
  it('shows a reader their role and no Administration', async () => {
    const page = await opened(await shown(['reader']))

    expect(page.querySelector('[data-testid="roles-here"]')?.textContent).toContain('Reader')
    expect(entries(page).some((entry) => entry?.startsWith('Administration'))).toBe(false)
    expect(entries(page)).toContain('Connect an agent help')
  })

  it('offers an engagement admin Administration of their engagement, first among the entries', async () => {
    const page = await opened(await shown(['admin']))

    expect(entries(page)[0]).toBe('Administration ENG-A')
  })

  it('offers a system administrator Administration of the deployment', async () => {
    const page = await opened(await shown([], true))

    expect(page.querySelector('[data-testid="roles-here"]')?.textContent).toContain('System administrator')
    expect(entries(page)[0]).toBe('Administration deployment')
  })

  it('opens on its first entry from the keyboard, and Escape closes it and returns the focus', async () => {
    const page = await opened(await shown(['reader']))
    const toggle = page.querySelector<HTMLButtonElement>('[aria-haspopup="menu"]')
    expect(document.activeElement?.textContent).toContain('Your account')

    page.querySelector('[role="menu"]')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }))
    expect(document.activeElement?.textContent).toContain('Access tokens')
    page.querySelector('[role="menu"]')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()

    expect(page.querySelector('[role="menu"]')).toBeNull()
    expect(document.activeElement).toBe(toggle)
  })

  it('is not there on a single-user installation', async () => {
    const page = await shown([], true, 'none')

    expect(page.querySelector('[data-testid="account-control"]')).toBeNull()
  })
})
