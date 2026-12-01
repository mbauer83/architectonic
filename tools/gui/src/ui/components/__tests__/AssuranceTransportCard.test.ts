// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import AssuranceTransportCard from '../administration/AssuranceTransportCard.vue'

/** The plain-HTTP cap: shown with who set it, lowered at once, raised only after a confirmation naming the risk. */

let app: App | null = null
let host = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

const settle = async () => {
  for (let turn = 0; turn < 6; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}
const cap = (level: string, over: Record<string, unknown> = {}) =>
  ({ applies: true, level, default: 'TLP:GREEN', changed_at: null, changed_by: null, ...over })
const page = (items: unknown[]) => Response.json({ items, next_cursor: null, total: items.length })

const mount = async (initial: ReturnType<typeof cap>) => {
  const puts: unknown[] = []
  let current = initial
  vi.stubGlobal('fetch', vi.fn((input: string, init?: RequestInit) => {
    if (input.includes('/assurance-transport')) {
      if (init?.method === 'PUT') {
        const { level } = JSON.parse(init.body as string) as { level: string | null }
        puts.push(level)
        current = level === null ? cap('TLP:GREEN') : cap(level, { changed_at: 1_700_000_000, changed_by: 'usr_ada' })
      }
      return Promise.resolve(Response.json(current))
    }
    if (input.includes('/account-names')) {
      return Promise.resolve(page([{ id: 'usr_ada', login: 'ada@example.org', display_name: 'Ada Admin' }]))
    }
    return Promise.resolve(page([]))
  }))
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(AssuranceTransportCard) })
  app.mount(host)
  await settle()
  return puts
}

const choose = async (level: string) => {
  const select = host.querySelector<HTMLSelectElement>('select[name="level"]')
  if (select === null) throw new Error('no level select')
  select.value = level
  select.dispatchEvent(new Event('change'))
  await nextTick()
}
const button = (label: string) =>
  [...host.querySelectorAll<HTMLButtonElement>('button')].find((candidate) => candidate.textContent?.trim() === label)
const dialog = () => document.querySelector('[role="dialog"]')

describe('the plain-HTTP cap of the assurance store', () => {
  it('shows the level in force, that content above it is not served whatever the clearance, and who set it', async () => {
    await mount(cap('TLP:AMBER', { changed_at: 1_700_000_000, changed_by: 'usr_ada' }))

    const card = host.querySelector('[data-testid="assurance-transport"]')
    expect(card?.textContent).toContain('content above TLP:AMBER is not')
    expect(card?.textContent).toContain('whatever a person’s clearance')
    expect(card?.textContent).toContain('by Ada Admin; the default is TLP:GREEN.')
  })

  it('says the default where nobody stated a level, and that it does not hold where HTTP is not served', async () => {
    await mount(cap('TLP:GREEN', { applies: false }))

    expect(host.textContent).toContain('The default, TLP:GREEN.')
    expect(host.querySelector('[data-testid="transport-not-applied"]')).not.toBeNull()
    expect(button('Use the default')?.disabled).toBe(true)
  })

  it('lowers the level without asking', async () => {
    const puts = await mount(cap('TLP:GREEN'))
    await choose('TLP:CLEAR')
    button('Save')?.click()
    await settle()

    expect(dialog()).toBeNull()
    expect(puts).toEqual(['TLP:CLEAR'])
    expect(host.querySelector('[data-testid="transport-level"]')?.textContent).toBe('TLP:CLEAR')
  })

  it('raises the level only after a confirmation that names cleartext on the network', async () => {
    const puts = await mount(cap('TLP:GREEN'))
    await choose('TLP:RED')
    button('Save')?.click()
    await settle()

    expect(dialog()?.textContent).toContain('cross the network in cleartext')
    expect(puts).toEqual([])
    ;[...document.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')]
      .find((candidate) => candidate.textContent?.trim() === 'Cancel')?.click()
    await settle()
    expect(dialog()).toBeNull()
    expect(puts).toEqual([])

    button('Save')?.click()
    await settle()
    ;[...document.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')]
      .find((candidate) => candidate.textContent?.trim() === 'Raise to TLP:RED')?.click()
    await settle()
    expect(puts).toEqual(['TLP:RED'])
  })

  it('asks before going back to the default where that raises the level', async () => {
    const puts = await mount(cap('TLP:CLEAR', { changed_at: 1, changed_by: 'usr_ada' }))
    button('Use the default')?.click()
    await settle()

    expect(dialog()?.textContent).toContain('Serve up to TLP:GREEN over plain HTTP?')
    expect(puts).toEqual([])
  })
})
