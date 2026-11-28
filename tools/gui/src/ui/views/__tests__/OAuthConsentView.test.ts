// @vitest-environment jsdom
//
// The page where a reader allows or refuses an MCP client: it shows who asks, where the answer goes and
// what would be allowed, and the answer takes the browser where the server says.

import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import OAuthConsentView from '../OAuthConsentView.vue'

let app: App | null = null
let host: HTMLDivElement

const settle = async () => {
  for (let round = 0; round < 4; round += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}

const asked = (over: Record<string, unknown> = {}) => ({
  client_name: 'Example Agent', client_id: 'https://client.example/c.json', redirect_host: '127.0.0.1:7777',
  to_this_machine_only: true, resource: 'https://arch.example.org/mcp/write', scopes: ['arch:read', 'arch:write'],
  ...over,
})

const shown = async (...answers: Array<{ status: number, body: unknown }>) => {
  const queue = [...answers]
  const fetched = vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>(() => {
    const next = queue.shift() ?? { status: 500, body: {} }
    return Promise.resolve(new Response(JSON.stringify(next.body), { status: next.status }))
  })
  vi.stubGlobal('fetch', fetched)
  const assign = vi.fn()
  vi.stubGlobal('location', { ...window.location, assign })
  const router = createRouter({
    history: createMemoryHistory(), routes: [{ path: '/oauth/consent', component: OAuthConsentView }],
  })
  await router.push('/oauth/consent?request=req-1')
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(OAuthConsentView) })
  app.use(router).mount(host)
  await settle()
  return { page: host, fetched, assign }
}

const text = (page: HTMLElement, id: string) => page.querySelector(`[data-testid="${id}"]`)?.textContent ?? ''

afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('what the reader is shown', () => {
  it('names the client, the address it would use and where the answer is sent', async () => {
    const { page, fetched } = await shown({ status: 200, body: asked() })

    expect(fetched.mock.calls[0]?.[0] as string).toContain('/access/oauth/authorizations/req-1')
    expect(text(page, 'consent-client')).toBe('Example Agent')
    expect(text(page, 'consent-resource')).toBe('https://arch.example.org/mcp/write')
    expect(text(page, 'consent-redirect')).toBe('127.0.0.1:7777')
  })

  it('says in words what each scope allows', async () => {
    const { page } = await shown({ status: 200, body: asked() })

    expect(text(page, 'consent-scopes')).toContain('Read what you can read')
    expect(text(page, 'consent-scopes')).toContain('Change what you can change')
  })

  it('warns when the answer goes to a program on this computer, and not otherwise', async () => {
    const local = await shown({ status: 200, body: asked() })
    expect(text(local.page, 'consent-loopback')).toContain('this computer')
    app?.unmount(); app = null; host.remove()

    const remote = await shown({ status: 200, body: asked({ to_this_machine_only: false, redirect_host: 'app.example' }) })
    expect(remote.page.querySelector('[data-testid="consent-loopback"]')).toBeNull()
  })

  it('says so when the request is no longer waiting, and offers nothing to answer', async () => {
    const gone = { detail: { code: 'not_found', message: 'No such request is waiting.', details: null, request_id: 'r' } }
    const { page } = await shown({ status: 404, body: gone })

    expect(page.querySelector('[role="alert"]')?.textContent).toContain('No such request is waiting')
    expect(page.querySelector('[data-testid="consent-allow"]')).toBeNull()
  })
})

describe('the answer', () => {
  it.each([[true, 'consent-allow'], [false, 'consent-refuse']] as const)(
    'approved=%s is sent and the browser goes where the server says', async (approved, button) => {
      const { page, fetched, assign } = await shown(
        { status: 200, body: asked() },
        { status: 200, body: { redirect_to: 'http://127.0.0.1:7777/callback?code=c&state=s' } },
      )

      page.querySelector<HTMLButtonElement>(`[data-testid="${button}"]`)?.click()
      await settle()

      const sent = fetched.mock.calls[1]
      expect(sent?.[1]?.method).toBe('PUT')
      expect(JSON.parse(sent?.[1]?.body as string)).toEqual({ approved })
      expect(assign).toHaveBeenCalledWith('http://127.0.0.1:7777/callback?code=c&state=s')
    })
})
