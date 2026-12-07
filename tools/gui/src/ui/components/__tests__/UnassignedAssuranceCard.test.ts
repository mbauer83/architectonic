// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import UnassignedAssuranceCard from '../administration/UnassignedAssuranceCard.vue'

/** The items with no engagement: counted and listed, given to a served engagement after a confirmation. */

let app: App | null = null
let host = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

const settle = async () => {
  for (let turn = 0; turn < 6; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}
const page = (items: unknown[], total = items.length, limited = false) =>
  Response.json({ items, next_cursor: null, total, visibility_limited: limited })
const analysis = (id: string, name: string) => ({
  analysis_id: id, group_id: null, name, method: 'STPA', architecture_anchor_id: '', status: 'draft',
  tlp: 'TLP:AMBER', created_at: '2026-01-01', updated_at: '2026-01-01', engagement: null,
})
const engagement = (name: string, pendingUpgrade = false) => ({
  name, address: `/e/${name}/`, origin: 'attached', source: null, read_only: false, pending_upgrade: pendingUpgrade,
  awaiting_merge: null, format_contract: '3', spaces: [], administrators: [], attached_at: 1, attached_by: null,
})

interface Unassigned {
  analyses: unknown[]
  nodes: number
  groups?: number
  snapshots?: number
  assessments?: number
  limited?: boolean
  outside?: number
}

const mount = async (unassigned: Unassigned) => {
  const posted: unknown[] = []
  let left = unassigned
  vi.stubGlobal('fetch', vi.fn((input: string, init?: RequestInit) => {
    if (input.includes('/assurance/assign-engagement')) {
      const body = JSON.parse(init?.body as string) as { engagement: string, dry_run: boolean }
      const answer = {
        engagement: body.engagement, assigned: left.analyses.length + left.nodes, edges_assigned: 1,
        groups_assigned: left.groups ?? 0,
        snapshots_assigned: left.snapshots ?? 0, assessments_assigned: left.assessments ?? 0,
        outside_view: unassigned.outside ?? 0, dry_run: body.dry_run, message: 'unused',
      }
      if (!body.dry_run) {
        posted.push(body)
        left = { analyses: [], nodes: 0 }
      }
      return Promise.resolve(Response.json(answer))
    }
    if (input.includes('/assurance/analyses')) {
      expect(input).toContain('unassigned=true')
      return Promise.resolve(page(left.analyses))
    }
    if (input.includes('/assurance/nodes')) {
      expect(input).toContain('unassigned=true')
      return Promise.resolve(page([], left.nodes, unassigned.limited))
    }
    if (input.includes('/engagements')) {
      return Promise.resolve(page([engagement('ENG-A'), engagement('ENG-B'), engagement('ENG-OLD', true)]))
    }
    return Promise.resolve(page([]))
  }))
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(UnassignedAssuranceCard) })
  app.mount(host)
  await settle()
  return posted
}
const dialogButton = (label: string) => [...document.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')]
  .find((candidate) => candidate.textContent?.trim() === label)

describe('the assurance items with no engagement', () => {
  it('counts and lists them, and offers only the engagements served', async () => {
    await mount({ analyses: [analysis('ana_1', 'Old hazard analysis')], nodes: 4 })

    expect(host.querySelector('[data-testid="unassigned-count"]')?.textContent?.trim())
      .toBe('1 analysis and 4 nodes record no engagement.')
    expect(host.querySelector('[data-testid="unassigned-analyses"]')?.textContent).toContain('Old hazard analysis')
    expect([...host.querySelectorAll('select[name="engagement"] option')].map((option) => option.textContent))
      .toEqual(['ENG-A', 'ENG-B'])
  })

  it('names a level stored under TLP:WHITE, the 1.0 name, as TLP:CLEAR', async () => {
    await mount({ analyses: [{ ...analysis('ana_1', 'Old hazard analysis'), tlp: 'TLP:WHITE' }], nodes: 0 })

    const listed = host.querySelector('[data-testid="unassigned-analyses"]')?.textContent ?? ''
    expect(listed).toContain('TLP:CLEAR')
    expect(listed).not.toContain('TLP:WHITE')
  })

  it('gives them to the chosen engagement only after a confirmation, then shows that none are left', async () => {
    const posted = await mount({ analyses: [analysis('ana_1', 'Old hazard analysis')], nodes: 2 })
    const select = host.querySelector<HTMLSelectElement>('select[name="engagement"]')
    if (select === null) throw new Error('no engagement picker')
    select.value = 'ENG-B'
    select.dispatchEvent(new Event('change'))
    await nextTick()

    host.querySelector<HTMLButtonElement>('.actions button')?.click()
    await settle()
    expect(document.querySelector('[role="dialog"]')?.textContent).toContain('cannot be taken back')
    expect(posted).toEqual([])

    dialogButton('Give them to ENG-B')?.click()
    await settle()
    expect(posted).toEqual([{ engagement: 'ENG-B', dry_run: false }])
    expect(host.querySelector('[role="status"]')?.textContent).toContain('Gave 3 items and 1 edge to ENG-B.')
    expect(host.querySelector('[data-testid="unassigned-none"]')).not.toBeNull()
  })

  it('says how many items above the administrator’s view were left unassigned', async () => {
    await mount({ analyses: [analysis('ana_1', 'Old hazard analysis')], nodes: 0, limited: true, outside: 2 })
    host.querySelector<HTMLButtonElement>('.actions button')?.click()
    await settle()
    dialogButton('Give them to ENG-A')?.click()
    await settle()

    expect(host.querySelector('[role="status"]')?.textContent)
      .toContain('Gave 1 item and 1 edge to ENG-A. 2 items above what you may read were left as they were.')
  })

  it('counts the security records with no engagement, and offers the act when they are all there is', async () => {
    const posted = await mount({ analyses: [], nodes: 0, snapshots: 2, assessments: 1 })

    expect(host.querySelector('[data-testid="unassigned-none"]')).toBeNull()
    expect(host.querySelector('[data-testid="unassigned-count"]')?.textContent?.trim())
      .toBe('2 security snapshots and 1 VEX assessment record no engagement.')
    expect(posted).toEqual([])

    host.querySelector<HTMLButtonElement>('.actions button')?.click()
    await settle()
    dialogButton('Give them to ENG-A')?.click()
    await settle()

    expect(host.querySelector('[role="status"]')?.textContent)
      .toContain('Gave 2 security snapshots, 1 VEX assessment and 1 edge to ENG-A.')
    expect(host.querySelector('[data-testid="unassigned-none"]')).not.toBeNull()
  })

  it('counts the groups with no engagement, and says they were given', async () => {
    await mount({ analyses: [], nodes: 0, groups: 2 })

    expect(host.querySelector('[data-testid="unassigned-count"]')?.textContent?.trim())
      .toBe('2 groups record no engagement.')

    host.querySelector<HTMLButtonElement>('.actions button')?.click()
    await settle()
    dialogButton('Give them to ENG-A')?.click()
    await settle()

    expect(host.querySelector('[role="status"]')?.textContent).toContain('Gave 2 groups and 1 edge to ENG-A.')
  })

  it('says so when every item records its engagement', async () => {
    await mount({ analyses: [], nodes: 0 })

    expect(host.querySelector('[data-testid="unassigned-none"]')).not.toBeNull()
    expect(host.querySelector('select')).toBeNull()
    expect(host.querySelector('[data-testid="unassigned-limited"]')).toBeNull()
  })

  it('says that items the reader may not see are not counted', async () => {
    await mount({ analyses: [], nodes: 0, limited: true })

    expect(host.querySelector('[data-testid="unassigned-limited"]')?.textContent).toContain('leaves those as they are')
  })

  it('shows the server’s refusal when the store cannot be read', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(Response.json(
      { detail: { code: 'assurance_store_locked', message: 'The assurance store is locked.', request_id: 'r1' } },
      { status: 423 },
    ))))
    host = document.createElement('div')
    document.body.appendChild(host)
    app = createApp({ render: () => h(UnassignedAssuranceCard) })
    app.mount(host)
    await settle()

    expect(host.querySelector('[role="alert"]')?.textContent).toContain('locked')
  })
})
