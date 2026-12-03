// @vitest-environment jsdom
//
// Where a reader replaces their own password, and is told why when somebody else chose the one they have.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import ChangePasswordView from '../ChangePasswordView.vue'
import { loadAccess, resetAccessForTest } from '../../composables/useAccess'

let app: App | null = null
let host: HTMLDivElement

const settle = async () => {
  for (let turn = 0; turn < 4; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}

const PROVIDER_PROFILE = {
  email: 'ada@example.org', origin: 'provider', provider: 'https://id.example', provider_label: 'Example ID',
  expires_at: null, groups: [],
}

const CONDITIONS = ['Not one of the most common passwords.', 'Not containing your login name.']

const stateOf = (required: boolean, profile: unknown = null) => ({
  password_rule: { minimum_length: 15, maximum_length: 128, conditions: CONDITIONS },
  mode: 'required', transport: 'https', authenticated: true, client_address: null, notices: [], mask: null,
  sso: null, engagements: [], grants: null, engagement: null,
  principal: {
    id: 'usr_1', login: 'ada', display_name: 'Ada', system_administrator: false, credential: 'session',
    password_change_required: required, profile,
  },
})

const shown = async (required: boolean, answers: Response[], profile: unknown = null) => {
  const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>()
  fetched.mockResolvedValueOnce(new Response(JSON.stringify(stateOf(required, profile)), { status: 200 }))
  for (const answer of answers) fetched.mockResolvedValueOnce(answer)
  vi.stubGlobal('fetch', fetched)
  await loadAccess()
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(ChangePasswordView) })
  app.mount(host)
  await settle()
  return fetched
}

const type = (name: string, value: string) => {
  const input = host.querySelector<HTMLInputElement>(`input[name="${name}"]`)
  if (input === null) throw new Error(`no input ${name}`)
  input.value = value
  input.dispatchEvent(new Event('input'))
}

const submit = async () => {
  host.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }))
  await settle()
}

beforeEach(() => resetAccessForTest())
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('changing a password', () => {
  it('states the rule under the new password, as the server checks it', async () => {
    await shown(false, [])

    expect(host.querySelector('[data-testid="password-rule"]')?.textContent).toBe('Between 15 and 128 characters.')
  })

  it('states each further condition under the length, as the server words it', async () => {
    await shown(false, [])

    const said = [...host.querySelectorAll('[data-testid="password-condition"]')].map((one) => one.textContent)
    expect(said).toEqual(CONDITIONS)
  })

  it('tells an account from the identity provider where its password is managed, and offers no form', async () => {
    await shown(false, [], PROVIDER_PROFILE)

    expect(host.querySelector('[data-testid="password-elsewhere"]')?.textContent).toContain('managed by Example ID')
    expect(host.querySelector('form')).toBeNull()
  })

  it('says why where somebody else chose the one the reader has, and offers to log out', async () => {
    await shown(true, [])

    expect(host.querySelector('[data-testid="password-change-required"]')?.textContent).toContain('set by someone else')
    expect(host.querySelector('.change-password-logout')).not.toBeNull()
  })

  it('says nothing of the kind to a reader who chose their own', async () => {
    await shown(false, [])

    expect(host.querySelector('[data-testid="password-change-required"]')).toBeNull()
    expect(host.querySelector('.change-password-logout')).toBeNull()
  })

  it('replaces it with the current one as proof and leaves for the login page as a new document', async () => {
    const fetched = await shown(true, [new Response(null, { status: 204 })])
    const assign = vi.fn<(address: string) => void>()
    vi.stubGlobal('location', { ...window.location, assign })
    type('current', 'four tin whistles')
    type('password', 'nine amber lanterns')
    type('repeated', 'nine amber lanterns')

    await submit()

    expect(fetched.mock.calls[1]?.[1]).toMatchObject({
      method: 'PUT', body: JSON.stringify({ current: 'four tin whistles', new: 'nine amber lanterns' }),
    })
    expect(assign).toHaveBeenCalledWith('/login?reason=signed-out')
  })

  it('asks the server nothing while the two entries differ', async () => {
    const fetched = await shown(false, [])
    type('current', 'four tin whistles')
    type('password', 'nine amber lanterns')
    type('repeated', 'something else')

    await submit()

    expect(fetched).toHaveBeenCalledTimes(1)
    expect(host.querySelector('[role="alert"]')?.textContent).toContain('not the same')
  })

  it("shows the server's words when the current password is incorrect, and stays", async () => {
    const refused = new Response(JSON.stringify({
      detail: {
        code: 'validation_error', message: 'The current password is incorrect.', request_id: 'req_1',
        details: null,
      },
    }), { status: 422 })
    await shown(false, [refused])
    type('current', 'not it')
    type('password', 'nine amber lanterns')
    type('repeated', 'nine amber lanterns')

    await submit()

    expect(host.querySelector('[role="alert"]')?.textContent).toContain('current password is incorrect')
  })
})
