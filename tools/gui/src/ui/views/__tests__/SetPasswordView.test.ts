// @vitest-environment jsdom
//
// The page a password link leads to: it takes the secret out of the address, says whose password it
// sets, and reads the same for every link that cannot be used.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import SetPasswordView from '../SetPasswordView.vue'
import { resetAccessForTest } from '../../composables/useAccess'

let app: App | null = null
let host: HTMLDivElement

const settle = async () => {
  for (let turn = 0; turn < 4; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}

type Fetched = ReturnType<typeof vi.fn<(address: string, init?: RequestInit) => Promise<Response>>>

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })
const refusal = (status: number, code: string, message: string) => json(status, {
  detail: { code, message, details: null, request_id: 'req_1' },
})

const shown = async (fragment: string, answers: Response[]): Promise<Fetched> => {
  const fetched: Fetched = vi.fn(() => Promise.resolve(answers.shift() ?? new Response(null, { status: 500 })))
  vi.stubGlobal('fetch', fetched)
  window.history.replaceState(null, '', `/access/set-password${fragment}`)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)', component: { render: () => null } }],
  })
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(SetPasswordView) })
  app.use(router).mount(host)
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
afterEach(() => {
  app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals()
  window.history.replaceState(null, '', '/')
})

describe('a link that can be used', () => {
  it('is taken out of the address and asked about in a header', async () => {
    const fetched = await shown('#arch_pwl_secret', [json(200, { kind: 'invite', login: 'ada' })])

    expect(window.location.hash).toBe('')
    expect(window.location.pathname).toBe('/access/set-password')
    const [address, init] = fetched.mock.calls[0] ?? []
    expect(address).not.toContain('arch_pwl_secret')
    expect(new Headers(init?.headers).get('X-Password-Link')).toBe('arch_pwl_secret')
    expect(host.querySelector('[data-testid="link-account"]')?.textContent).toContain('ada')
    expect(host.querySelector('[data-testid="link-account"]')?.textContent).toContain('new account')
  })

  it('sets the password and sends the reader on to log in, without logging them in', async () => {
    const fetched = await shown('#arch_pwl_secret', [
      json(200, { kind: 'reset', login: 'ada' }), new Response(null, { status: 204 }),
    ])
    type('password', 'nine amber lanterns')
    type('repeated', 'nine amber lanterns')

    await submit()

    expect(fetched.mock.calls[1]?.[1]).toMatchObject({
      method: 'PUT', body: JSON.stringify({ link: 'arch_pwl_secret', password: 'nine amber lanterns' }),
    })
    expect(host.querySelector('[data-testid="password-set"]')).not.toBeNull()
    expect(host.querySelector('input[name="password"]')).toBeNull()
  })

  it('asks the server nothing while the two entries differ', async () => {
    const fetched = await shown('#arch_pwl_secret', [json(200, { kind: 'reset', login: 'ada' })])
    type('password', 'nine amber lanterns')
    type('repeated', 'nine amber lantern')

    await submit()

    expect(fetched).toHaveBeenCalledTimes(1)
    expect(host.querySelector('[role="alert"]')?.textContent).toContain('not the same')
  })

  it("shows the server's words for a password it does not accept, and keeps the form", async () => {
    await shown('#arch_pwl_secret', [
      json(200, { kind: 'reset', login: 'ada' }),
      refusal(422, 'validation_error', 'A password has at least 12 characters.'),
    ])
    type('password', 'short')
    type('repeated', 'short')

    await submit()

    expect(host.querySelector('[role="alert"]')?.textContent).toContain('at least 12 characters')
    expect(host.querySelector('input[name="password"]')).not.toBeNull()
  })
})

describe('a link that cannot be used', () => {
  const unusable = () => refusal(404, 'not_found', 'This link cannot be used. Ask for a new one.')

  it('reads the same whether it is unknown, used or expired', async () => {
    await shown('#arch_pwl_used', [unusable()])

    expect(host.querySelector('[data-testid="link-unusable"]')).not.toBeNull()
    expect(host.querySelector('form')).toBeNull()
  })

  it('reads so as well when it ran out between opening the page and setting the password', async () => {
    await shown('#arch_pwl_secret', [json(200, { kind: 'reset', login: 'ada' }), unusable()])
    type('password', 'nine amber lanterns')
    type('repeated', 'nine amber lanterns')

    await submit()

    expect(host.querySelector('[data-testid="link-unusable"]')).not.toBeNull()
  })

  it('is what an address without a secret is, and the server is not asked', async () => {
    const fetched = await shown('', [])

    expect(fetched).not.toHaveBeenCalled()
    expect(host.querySelector('[data-testid="link-unusable"]')).not.toBeNull()
  })
})
