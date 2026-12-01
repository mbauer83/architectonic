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

describe('the engagements page', () => {
  it('shows an engagement waiting for its upgrade as not served, offering only its review', async () => {
    vi.stubGlobal('fetch', vi.fn((input: string) => Promise.resolve(input.includes('/engagements')
      ? page([engagement('OLD', { pending_upgrade: true, read_only: true }), engagement('NEW', {})])
      : page([]))))
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: { render: () => null } }] })
    await router.push('/')
    host = document.createElement('div')
    document.body.appendChild(host)
    app = createApp({ render: () => h(EngagementsPage) })
    app.use(router)
    app.mount(host)
    await settle()

    const rows = [...host.querySelectorAll('[data-testid="engagements"] > li')]
    const buttons = (row: Element | undefined) => [...(row?.querySelectorAll('button') ?? [])].map((button) => button.textContent?.trim())
    expect(rows[0]?.querySelector('[data-testid="pending-upgrade"]')).not.toBeNull()
    expect(rows[0]?.querySelector('a')).toBeNull()
    expect(buttons(rows[0])).toEqual(['Review upgrade'])
    expect(buttons(rows[1])).toEqual(['Detach…'])
  })
})
