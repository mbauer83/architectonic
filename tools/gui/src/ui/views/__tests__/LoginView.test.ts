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

const stateOf = (sso: unknown, transport: 'http' | 'https') => ({
  password_rule: { minimum_length: 15, maximum_length: 128, conditions: [] },
  mode: 'required', transport, authenticated: false, principal: null, client_address: null, notices: [],
  mask: null, sso, engagements: [], grants: null, engagement: null,
})

const shown = async (sso: unknown, address = '/login', transport: 'http' | 'https' = 'https') => {
  const answer = JSON.stringify(stateOf(sso, transport))
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(answer, { status: 200 }))))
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

describe('the connection the password crosses', () => {
  // SC27: where the password crosses the network as typed, the page says so before anything is typed,
  // and asks for a password used nowhere else.
  const warning = (page: HTMLElement) => page.querySelector('[data-testid="unencrypted-warning"]')

  it('over plain HTTP, says it is not encrypted and asks for a password used nowhere else', async () => {
    const said = warning(await shown(null, '/login', 'http'))?.textContent?.replace(/\s+/g, ' ').trim()

    expect(said).toBe('Not encrypted. Use a password you use nowhere else.')
  })

  it('over HTTPS, says neither', async () => {
    expect(warning(await shown(null, '/login', 'https'))).toBeNull()
  })
})

describe('a deployment with one', () => {
  const everyone = { label: 'Example ID', password_login_for_everyone: true }
  const breakGlass = { label: 'Example ID', password_login_for_everyone: false }

  it('offers it by name, as a link that carries where the reader was going', async () => {
    const page = await shown(everyone, '/login?next=/entities%3Fdomain%3Dapplication')

    const link = page.querySelector<HTMLAnchorElement>('[data-testid="sso-login"]')
    expect(link?.textContent).toContain('Sign in with Example ID')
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

describe('a reader who has forgotten their password', () => {
  const answered = (delivery: 'mail' | 'none') => () =>
    Promise.resolve(new Response(JSON.stringify({ delivery }), { status: 200 }))
  const asked = async (
    delivery: 'mail' | 'none', name: string, answer: () => Promise<Response> = answered(delivery),
  ) => {
    const page = await shown(null)
    const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>(answer)
    vi.stubGlobal('fetch', fetched)
    const input = page.querySelector<HTMLInputElement>('input[name="login"]')
    if (input === null) throw new Error('no name field')
    input.value = name
    input.dispatchEvent(new Event('input'))
    page.querySelector<HTMLButtonElement>('[data-testid="forgot-password"]')?.click()
    await settle()
    return { page, fetched }
  }

  it('asks for a reset by name and is told the same whether or not the name is an account', async () => {
    const { page, fetched } = await asked('mail', 'ada')

    expect(fetched.mock.calls[0]?.[0]).toContain('/api/access/password-resets')
    expect(fetched.mock.calls[0]?.[1]).toMatchObject({ method: 'POST', body: JSON.stringify({ login: 'ada' }) })
    expect(page.querySelector('[data-testid="reset-asked"]')?.textContent).toContain('If that address has an account')
  })

  it('is told to ask an administrator where the deployment sends no such mail', async () => {
    const { page } = await asked('none', 'ada')

    expect(page.querySelector('[data-testid="reset-asked"]')?.textContent).toContain('Ask an administrator')
  })

  it("is shown the server's refusal, not told the server could not be reached", async () => {
    // The limit on what is asked before sign-in answers 429 with a sentence; it was shown as unreachable.
    const limited = {
      detail: {
        code: 'rate_limited', message: 'Too many requests; try again in 1 s.',
        details: { limit: 'address_sign_ins_per_minute', retry_after_seconds: 1 }, request_id: 'r1',
      },
    }
    const { page } = await asked('none', 'ada', () =>
      Promise.resolve(new Response(JSON.stringify(limited), { status: 429, headers: { 'Retry-After': '1' } })))

    expect(page.querySelector('[data-testid="reset-asked"]')?.textContent).toContain('Too many requests; try again in 1 s.')
  })

  it('is told the server could not be reached where it gave no answer', async () => {
    const { page } = await asked('none', 'ada', () => Promise.reject(new TypeError('Failed to fetch')))

    expect(page.querySelector('[data-testid="reset-asked"]')?.textContent).toContain('The server could not be reached.')
  })

  it('is asked for the address first, and the server is not asked without one', async () => {
    const { page, fetched } = await asked('mail', '  ')

    expect(fetched).not.toHaveBeenCalled()
    expect(page.querySelector('[data-testid="reset-asked"]')).toBeNull()
    expect(page.querySelector('[role="alert"]')?.textContent).toContain('Type your e-mail address first')
  })
})
