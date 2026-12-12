/**
 * One menu model for every opener (B212): what a canvas offers beyond a place's own entries — *New diagram…* — is
 * added to every menu an opener shows, whichever opened it, and to none an entry leads to.
 */
import { describe, expect, it, vi } from 'vitest'
import type { AddEntry } from '../../../domain/partCommands'
import { useCanvasMenus, type OpenMenu } from '../useCanvasMenus'

const own: AddEntry = { kind: 'lane', label: 'Lane at the right end', commands: [] }
const extra: AddEntry = { kind: '', label: 'New diagram…', commands: [] }
const beyond = (menu: OpenMenu): OpenMenu => ({ ...menu, entries: [...menu.entries, extra] })
const labels = (menus: ReturnType<typeof useCanvasMenus>) => {
  const open = menus.open.value
  return open && 'menu' in open ? open.menu.entries.map((one) => one.label) : []
}

describe('a canvas menu shown by an opener', () => {
  it('carries what the canvas offers beyond the place', () => {
    const menus = useCanvasMenus(vi.fn(), vi.fn(), null, beyond)
    menus.show(0, 0, { heading: 'Here', entries: [own] })
    expect(labels(menus)).toEqual(['Lane at the right end', 'New diagram…'])
  })

  it('and what an entry leads to is shown as it is', () => {
    const menus = useCanvasMenus(vi.fn(), vi.fn(), null, beyond)
    menus.follow(0, 0, { menu: { heading: 'Connect to', entries: [own] } })
    expect(labels(menus)).toEqual(['Lane at the right end'])
  })
})
