/**
 * A menu whose entries the type's rules judge before one is chosen (AC-17, CC-B7): the menu opens at once, and once
 * the server's answer arrives each entry it warns of is marked — drawn dimmed with the warning, and still choosable,
 * as a warning never blocks. A menu that asks for no judging is never judged, and an answer for a menu since closed
 * changes nothing.
 */
import { describe, expect, it, vi } from 'vitest'
import type { AddEntry } from '../../../domain/partCommands'
import { addEntryItems } from '../../components/canvasMenu'
import { useCanvasMenus } from '../useCanvasMenus'

const target = (label: string): AddEntry => ({ kind: 'action', label, commands: [
  { op: 'diagram.part.connect', link: label, connection: 'step-flow', source: 'w', target: label }] })
const entries = [target('Ask'), target('Check')]
const flushed = () => new Promise((done) => setTimeout(done, 0))

describe('a judged canvas menu', () => {
  it('marks the entries the rules warn of once the answer arrives; they are dimmed and still chosen', async () => {
    const apply = vi.fn()
    const menus = useCanvasMenus(apply, vi.fn(), (_entries, codes) =>
      Promise.resolve(codes.includes('W049') ? ['W049 · Steps w, a form a loop', null] : []))

    menus.follow(1, 2, { menu: { heading: 'Connect W to', entries, judgedBy: ['W049'] } })
    await flushed()

    const open = menus.open.value
    const shown = open && 'menu' in open ? open.menu.entries : []
    expect(shown.map((one) => one.warns ?? null)).toEqual(['W049 · Steps w, a form a loop', null])
    expect(addEntryItems(shown)[0]).toMatchObject({ hint: 'W049 · Steps w, a form a loop', dimmed: true })
    menus.choose(shown[0])
    expect(apply).toHaveBeenCalledWith(entries[0].commands, null, null, null, undefined)
  })

  it('judges no menu that does not ask, and lets an answer for a closed menu go', async () => {
    const judge = vi.fn(() => Promise.resolve(['W049 · late']))
    const menus = useCanvasMenus(vi.fn(), vi.fn(), judge)

    menus.show(0, 0, { heading: 'Here', entries })
    expect(judge).not.toHaveBeenCalled()
    menus.show(0, 0, { heading: 'Connect', entries, judgedBy: ['W049'] })
    menus.close()
    await flushed()

    expect(menus.open.value).toBeNull()
  })
})
