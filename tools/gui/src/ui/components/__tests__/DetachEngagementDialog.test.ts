// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import DetachEngagementDialog from '../engagements/DetachEngagementDialog.vue'

/** Detaching says first what ends, and is done only with the engagement's name typed (EN.3). */

let app: App | null = null
let host: HTMLElement = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

const settle = async () => {
  for (let turn = 0; turn < 5; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}

describe('detaching an engagement', () => {
  it('lists what ends, and detaches only with the name typed, sending it', async () => {
    const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>()
    fetched.mockResolvedValueOnce(new Response(JSON.stringify({
      name: 'RETAIL', spaces: ['storefront'], groups: ['grp_arch'], tokens: 2,
      roles: [{ subject_kind: 'account', subject_id: 'usr_tom', role: 'writer', engagement: 'RETAIL', space: null, expires_at: null }],
    }), { status: 200 }))
    fetched.mockResolvedValueOnce(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetched)
    const detached = vi.fn()
    host = document.createElement('div')
    document.body.appendChild(host)
    app = createApp({ render: () => h(DetachEngagementDialog, { name: 'RETAIL', nameOf: (id: string) => id, onDetached: detached }) })
    app.mount(host)
    await settle()

    expect(fetched.mock.calls[0]?.[0]).toContain('preview=true')
    const preview = host.querySelector('[data-testid="detach-preview"]')?.textContent ?? ''
    expect(preview).toContain('storefront')
    expect(preview).toContain('2 tokens reach it')
    const detach = [...host.querySelectorAll('button')].find((button) => button.textContent?.trim() === 'Detach')
    expect(detach?.disabled).toBe(true)

    const typed = host.querySelector<HTMLInputElement>('input')
    if (typed === null) throw new Error('no field for the name')
    typed.value = 'RETAIL'
    typed.dispatchEvent(new Event('input'))
    await settle()
    detach?.click()
    await settle()

    expect(fetched.mock.calls[1]?.[0]).toContain('confirm=RETAIL')
    expect(detached).toHaveBeenCalledOnce()
  })
})
