// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import EngagementSwitcher from '../EngagementSwitcher.vue'
import { loadAccess, resetAccessForTest } from '../../composables/useAccess'
import { sectionOf } from '../../router/engagementAddress'

/** The engagement a page is in is always shown where there is a choice, and never where there is none. */

let app: App | null = null
let host: HTMLElement = document.createElement('div')

const shown = async (engagements: string[], engagement: string | null) => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({
    password_rule: { minimum_length: 15, maximum_length: 128, conditions: [] },
    mode: 'required', transport: 'https', authenticated: true, principal: null, client_address: null,
    notices: [], mask: null, sso: null, engagements, grants: null, engagement,
  }), { status: 200 }))))
  await loadAccess()
  host = document.createElement('div')
  document.body.appendChild(host)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: { render: () => null } }] })
  await router.push('/')
  app = createApp({ render: () => h(EngagementSwitcher) })
  app.use(router)
  app.mount(host)
  await nextTick()
  return host
}

beforeEach(() => resetAccessForTest())
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

describe('the engagement switcher', () => {
  it('names the engagement the page is in and lists only the ones the reader may open', async () => {
    const page = await shown(['ENG-A', 'ENG-B'], 'ENG-B')
    const toggle = page.querySelector<HTMLButtonElement>('[aria-haspopup="menu"]')
    expect(toggle?.textContent).toContain('ENG-B')

    toggle?.click()
    await nextTick()

    expect([...page.querySelectorAll('[role="menuitem"]')].map((item) => item.textContent?.replace('current', '').trim()))
      .toEqual(['ENG-A', 'ENG-B'])
  })

  it('opens the same section of the engagement chosen, as a new document', async () => {
    const page = await shown(['ENG-A', 'ENG-B'], 'ENG-B')
    const assign = vi.fn<(address: string) => void>()
    vi.stubGlobal('location', { ...window.location, assign })
    page.querySelector<HTMLButtonElement>('[aria-haspopup="menu"]')?.click()
    await nextTick()

    page.querySelector<HTMLButtonElement>('[role="menuitem"]')?.click()

    expect(assign).toHaveBeenCalledWith('/e/ENG-A/')
  })

  it('is the name alone on an installation with one engagement', async () => {
    const page = await shown(['ENG-A'], 'ENG-A')

    expect(page.querySelector('[data-testid="engagement-switcher"]')?.textContent?.trim()).toBe('ENG-A')
    expect(page.querySelector('[aria-haspopup="menu"]')).toBeNull()
  })
})

describe('the section an address is in', () => {
  it.each([
    ['/diagrams/DIA@1.a', '/diagrams'],
    ['/account/tokens', '/account'],
    ['/', '/'],
  ])('is the first segment of %s', (path, section) => {
    expect(sectionOf(path)).toBe(section)
  })
})
