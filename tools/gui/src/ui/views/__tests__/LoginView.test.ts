// @vitest-environment jsdom
//
// The login page where a deployment has an identity provider: single sign-on is offered first, as a link
// the browser follows, and the password form is kept for everyone or behind a link, as the server says.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import LoginView from '../LoginView.vue'
import { loadAccess, resetAccessForTest } from '../../composables/useAccess'

let app: App | null = null
let host: HTMLDivElement

const settle = async () => {
  await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
}

const stateOf = (sso: unknown) => ({
  mode: 'required', transport: 'https', authenticated: false, principal: null, client_address: null, notices: [],
  mask: null, sso, engagements: [], engagement: null,
})

const shown = async (sso: unknown, address = '/login') => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify(stateOf(sso)), { status: 200 }))))
  await loadAccess()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/login', component: LoginView }, { path: '/:rest(.*)', component: { render: () => null } }],
  })
  await router.push(address)
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(LoginView) })
  app.use(router).mount(host)
  await settle()
  return host
}

beforeEach(() => resetAccessForTest())
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('a deployment without an identity provider', () => {
  it('shows the password form and no single sign-on', async () => {
    const page = await shown(null)

    expect(page.querySelector('[data-testid="sso-login"]')).toBeNull()
    expect(page.querySelector('input[name="password"]')).not.toBeNull()
  })
})

describe('a deployment with one', () => {
  const everyone = { label: 'Example ID', password_login_for_everyone: true }
  const breakGlass = { label: 'Example ID', password_login_for_everyone: false }

  it('offers it by name, as a link that carries where the reader was going', async () => {
    const page = await shown(everyone, '/login?next=/entities%3Fdomain%3Dapplication')

    const link = page.querySelector<HTMLAnchorElement>('[data-testid="sso-login"]')
    expect(link?.textContent).toContain('Log in with Example ID')
    expect(link?.getAttribute('href')).toBe(
      `/api/access/sso/login?next=${encodeURIComponent('/entities?domain=application')}`,
    )
  })

  it('never carries an address outside the application to the provider round trip', async () => {
    const page = await shown(everyone, '/login?next=//evil.example/steal')

    expect(page.querySelector('[data-testid="sso-login"]')?.getAttribute('href')).toBe('/api/access/sso/login?next=%2F')
  })

  it('keeps the password form beside it where passwords are for everyone', async () => {
    const page = await shown(everyone)

    expect(page.querySelector('input[name="password"]')).not.toBeNull()
  })

  it('keeps the password form behind a link where passwords are for break-glass accounts', async () => {
    const page = await shown(breakGlass)
    expect(page.querySelector('input[name="password"]')).toBeNull()

    page.querySelector<HTMLButtonElement>('.login-local')?.click()
    await settle()

    expect(page.querySelector('input[name="password"]')).not.toBeNull()
  })

  it('says so when the provider round trip did not complete, without saying why', async () => {
    const page = await shown(everyone, '/login?sso=refused')

    expect(page.querySelector('[data-testid="sso-refused"]')?.textContent).toContain('did not complete')
  })
})
