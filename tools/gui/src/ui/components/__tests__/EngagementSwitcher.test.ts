// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import EngagementSwitcher from '../EngagementSwitcher.vue'
import { loadAccess, resetAccessForTest } from '../../composables/useAccess'

/** The engagement a page is in is always shown where there is a choice, and never where there is none. */

let app: App | null = null
let host: HTMLElement = document.createElement('div')

const shown = async (engagements: string[], engagement: string | null) => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({
    password_rule: { minimum_length: 15, maximum_length: 128 },
    mode: 'required', transport: 'https', authenticated: true, principal: null, client_address: null,
    notices: [], mask: null, sso: null, engagements, grants: null, engagement,
  }), { status: 200 }))))
  await loadAccess()
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(EngagementSwitcher) })
  app.mount(host)
  await nextTick()
  return host
}

beforeEach(() => resetAccessForTest())
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('the engagement switcher', () => {
  it('names the engagement the page is in and lists the ones the reader may open', async () => {
    const page = await shown(['ENG-A', 'ENG-B'], 'ENG-B')

    const choice = page.querySelector<HTMLSelectElement>('select')
    expect(choice?.value).toBe('ENG-B')
    expect([...page.querySelectorAll('option')].map((option) => option.textContent?.trim())).toEqual(['ENG-A', 'ENG-B'])
  })

  it('opens the start page of the engagement chosen, as a new document', async () => {
    const page = await shown(['ENG-A', 'ENG-B'], 'ENG-B')
    const assign = vi.fn<(address: string) => void>()
    vi.stubGlobal('location', { ...window.location, assign })
    const choice = page.querySelector<HTMLSelectElement>('select')
    if (choice === null) throw new Error('no choice is shown')

    choice.value = 'ENG-A'
    choice.dispatchEvent(new Event('change'))

    expect(assign).toHaveBeenCalledWith('/e/ENG-A/')
  })

  it('is not there on an installation with one engagement', async () => {
    const page = await shown(['ENG-A'], 'ENG-A')

    expect(page.querySelector('[data-testid="engagement-switcher"]')).toBeNull()
  })
})
