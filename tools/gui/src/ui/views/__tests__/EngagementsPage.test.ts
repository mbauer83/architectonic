// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import EngagementsPage from '../administration/EngagementsPage.vue'

/** An engagement waiting for its upgrade is not served: it is said so, and only its review is offered. */

let app: App | null = null
let host: HTMLElement = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

const settle = async () => {
  for (let turn = 0; turn < 6; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}
const engagement = (name: string, over: Record<string, unknown>) => ({
  name, address: `/e/${name}/`, origin: 'attached', source: 'folder old', read_only: false, pending_upgrade: false,
  awaiting_merge: null,
  format_contract: '3', spaces: [], administrators: [], attached_at: 1, attached_by: null, ...over,
})
const page = (items: unknown[]) => new Response(JSON.stringify({ items, next_cursor: null, total: items.length }), { status: 200 })

const mount = async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { render: () => null } }],
  })
  await router.push('/')
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(EngagementsPage) })
  app.use(router)
  app.mount(host)
  await settle()
}

describe('the engagements page', () => {
  it('shows an engagement waiting for its upgrade as not served, offering only its review', async () => {
    vi.stubGlobal('fetch', vi.fn((input: string) => Promise.resolve(input.includes('/engagements')
      ? page([engagement('OLD', { pending_upgrade: true, read_only: true }), engagement('NEW', {})])
      : page([]))))
    await mount()

    const rows = [...host.querySelectorAll('[data-testid="engagements"] > li')]
    const buttons = (row: Element | undefined) =>
      [...(row?.querySelectorAll('.actions button') ?? [])].map((button) => button.textContent?.trim())
    expect(rows[0]?.querySelector('[data-testid="pending-upgrade"]')).not.toBeNull()
    expect(rows[0]?.querySelector('a')).toBeNull()
    expect(buttons(rows[0])).toEqual(['Review upgrade'])
    expect(buttons(rows[1])).toEqual(['Detach…'])
  })

  it('keeps waiting when upstream still lacks the upgrade and shows a refusal on a subsequent check', async () => {
    const waiting = engagement('OLD', {
      read_only: true, awaiting_merge: { branch: 'arch-upgrade/format-3', commit: 'abcdef012345', since: 1700000000 },
    })
    let acceptances = 0
    const fetch = vi.fn((input: string, init?: RequestInit): Promise<Response> => {
      if (input.endsWith('/OLD/upgrade')) {
        if (init?.method === 'GET') {
          return Promise.resolve(Response.json({
            name: 'OLD', from_format: '3', to_format: '3', digest: 'reviewed', steps: [],
          }))
        }
        acceptances += 1
        return Promise.resolve(acceptances === 1
          ? Response.json({ decision: 'accept', read_only: true, published: 'branch', branch: 'arch-upgrade/format-3' })
          : new Response(null, { status: 409, statusText: 'Upgrade changed' }))
      }
      return Promise.resolve(input.includes('/engagements') ? page([waiting]) : page([]))
    })
    vi.stubGlobal('fetch', fetch)
    await mount()

    const check = () => host.querySelector<HTMLButtonElement>('[data-testid="awaiting-merge"] button')
    check()?.click()
    await settle()
    expect(acceptances).toBe(1)
    expect(check()?.disabled).toBe(false)

    check()?.click()
    await settle()
    expect(acceptances).toBe(2)
    expect(host.querySelector('[role="alert"]')?.textContent).toContain('Upgrade changed')
    expect(check()?.disabled).toBe(false)
  })
})
