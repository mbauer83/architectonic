// @vitest-environment jsdom
//
// The keyboard of a structure canvas (CC-K1, CC-K4 – CC-K8): `Tab` walks the type's reading order while the picture
// has the focus, arrows move along it, `Alt`+arrows take the type's step or say its refusal, a letter key applies the
// entry of the selection's menu that carries it (or says why there is none), `F2` names in place, `[` says once that
// order is meaning, `Esc` clears the selection before it leaves.
import { describe, expect, it } from 'vitest'
import type { AddEntry } from '../../../domain/partCommands'
import type { CanvasMenu, CanvasSession, StructureCanvas } from '../../lib/structureCanvases'
import { useStructureSelection } from '../useStructureSelection'
import { useStructureKeys } from '../useStructureKeys'

const activate: AddEntry = { kind: 'k', label: 'Activate B', key: 'A', commands: [{ op: 'diagram.part.edit',
  node: 'm', fields: { on: true } }] }
const canvas = {
  order: () => ['h1', 'h2', 'm'],
  neighbour: (node: string, arrow: string) => (node === 'h1' && arrow === 'ArrowRight' ? 'h2' : null),
  step: (node: string) => (node === 'h1' ? { refused: 'h1 is boxed' }
    : { commands: [{ op: 'diagram.part.move', node, at: { index: 0 } }], says: 'h2 → position 1 (was 2)' }),
  selectionMenu: () => null,
  newAt: (node: string): CanvasMenu => ({ heading: `New after ${node}`, entries: [] }),
  keyRefusal: (key: string) => (key === '⇧A' ? 'nothing open to close' : null),
  naming: () => null,
  properties: () => null,
} as unknown as StructureCanvas
const session = { content: { nodes: [], links: [] } } as unknown as CanvasSession

const setup = (focused = true) => {
  const selection = useStructureSelection({ canvas: () => canvas, session: () => session, reading: () => null })
  const calls = { applied: [] as AddEntry[], menus: [] as string[], said: [] as string[], left: 0,
    history: [] as string[] }
  const keys = useStructureKeys({
    canvas: () => canvas, session: () => session, selection, listening: () => true, focused: () => focused,
    apply: (entry) => calls.applied.push(entry), openMenu: (menu) => calls.menus.push(menu.heading),
    menuAtNode: (node) => ({ heading: node, entries: node === 'm' ? [activate] : [] }),
    paperMenu: () => calls.menus.push('paper'), say: (text) => calls.said.push(text), undo: () => calls.history.push('undo'),
    redo: () => calls.history.push('redo'),
    leave: () => { calls.left += 1 }, ordered: () => true,
  })
  const press = (key: string, more: KeyboardEventInit = {}) => {
    const event = new KeyboardEvent('keydown', { key, cancelable: true, ...more })
    keys.onKey(event)
    return event.defaultPrevented
  }
  return { selection, calls, press }
}

describe('the structure canvas keyboard', () => {
  it('walks the reading order with Tab and lets the focus leave past its end (CC-K8)', () => {
    const { selection, press } = setup()

    expect(press('Tab')).toBe(true)
    expect(selection.focus.value).toBe('h1')
    press('Tab')
    press('Tab')
    expect(selection.focus.value).toBe('m')
    expect(press('Tab')).toBe(false)
    press('Tab', { shiftKey: true })
    expect(selection.focus.value).toBe('h2')
  })

  it('leaves Tab to the page while the picture does not have the focus', () => {
    const { selection, press } = setup(false)

    expect(press('Tab')).toBe(false)
    expect(selection.focus.value).toBeNull()
  })

  it('moves the focus along the axis, and reorders with Alt — saying where, or why not (CC-K5)', () => {
    const { selection, calls, press } = setup()
    selection.select('h1')

    press('ArrowRight')
    expect(selection.focus.value).toBe('h2')
    press('ArrowLeft', { altKey: true })
    expect(calls.applied.map((one) => one.commands[0]?.op)).toEqual(['diagram.part.move'])
    // The step is named in the change list by what it said (AC-29).
    expect(calls.applied[0]?.says).toBe('h2 → position 1 (was 2)')
    expect(calls.said).toEqual(['h2 → position 1 (was 2)'])
    selection.select('h1')
    press('ArrowRight', { altKey: true })
    expect(calls.said.at(-1)).toBe('h1 is boxed')
  })

  it('applies the selection menu’s entry for a letter key, and says why where none fits (SQ-18, SQ-20)', () => {
    const { selection, calls, press } = setup()
    selection.select('m')

    press('a')
    expect(calls.applied).toEqual([activate])
    press('A', { shiftKey: true })
    expect(calls.said).toEqual(['nothing open to close'])
  })

  it('opens the menu at the selection with Menu or Shift+F10, and N on what may be added (CC-K1, SQ-10)', () => {
    const { selection, calls, press } = setup()
    press('ContextMenu')
    selection.select('m')
    press('F10', { shiftKey: true })
    press('n')

    expect(calls.menus).toEqual(['paper', 'm', 'New after m'])
  })

  it('names the focused part in place with F2 (CC-K7)', () => {
    const { selection, press } = setup()
    selection.select('h2')
    press('F2')

    expect(selection.naming.value).toEqual({ node: 'h2', joins: false })
  })

  it('says once that order is the meaning where [ or ] would reorder freely (CC-K4)', () => {
    const { calls, press } = setup()
    press('[')
    press(']')

    expect(calls.said).toEqual(['Order is the meaning here: Alt+arrows move along it'])
  })

  it('clears the selection with Esc before leaving with it', () => {
    const { selection, calls, press } = setup()
    selection.select('m')
    press('Escape')
    expect(selection.selected.value).toEqual([])
    expect(calls.left).toBe(0)
    press('Escape')
    expect(calls.left).toBe(1)
  })

  it('steps the history with the keys edit mode reads: Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y and Cmd alike', () => {
    const { calls, press } = setup()

    expect(press('z', { ctrlKey: true })).toBe(true)
    press('Z', { ctrlKey: true, shiftKey: true })
    press('y', { ctrlKey: true })
    press('z', { metaKey: true })
    expect(press('a', { ctrlKey: true })).toBe(false)

    expect(calls.history).toEqual(['undo', 'redo', 'redo', 'undo'])
  })

  it('goes into a node\'s parts with Enter, saying where it is, and back out with Esc (DT-27)', () => {
    const parted = { ...canvas,
      inside: (node: string) => (node === 'c' ? [{ id: 'c::1', says: 'In C, field 1 of 2' },
        { id: 'c::2', says: 'In C, field 2 of 2' }] : []),
      outside: (id: string) => (id.startsWith('c::') ? 'c' : null),
      neighbour: (node: string, arrow: string) => (node === 'c::1' && arrow === 'ArrowDown' ? 'c::2' : null),
    } as unknown as StructureCanvas
    const selection = useStructureSelection({ canvas: () => parted, session: () => session, reading: () => null })
    const said: string[] = []
    const keys = useStructureKeys({ canvas: () => parted, session: () => session, selection, listening: () => true,
      focused: () => true, apply: () => {}, openMenu: () => {}, menuAtNode: () => null, paperMenu: () => {},
      say: (text) => said.push(text), undo: () => {}, redo: () => {}, leave: () => {}, ordered: () => false })
    const press = (key: string) => {
      const event = new KeyboardEvent('keydown', { key, cancelable: true })
      keys.onKey(event)
      return event.defaultPrevented
    }

    selection.select('c')
    expect(press('Enter')).toBe(true)
    expect(selection.focus.value).toBe('c::1')
    press('ArrowDown')
    expect(selection.focus.value).toBe('c::2')
    expect(said).toEqual(['In C, field 1 of 2', 'In C, field 2 of 2'])
    press('Escape')
    expect(selection.selected.value).toEqual(['c'])
    selection.select('h1')
    expect(press('Enter')).toBe(false)
  })

  it('says a "+" Tab reaches, and opens its menu with Enter (AC-10)', () => {
    const selection = useStructureSelection({ canvas: () => canvas, session: () => session, reading: () => null })
    const opened: string[] = []
    const said: string[] = []
    const reached = () => (selection.focus.value === 'h2' ? 'In You, after ‘Ask’' : null)
    const keys = useStructureKeys({
      canvas: () => canvas, session: () => session, selection, listening: () => true, focused: () => true,
      apply: () => {}, openMenu: () => {}, menuAtNode: () => null, paperMenu: () => {}, say: (text) => said.push(text),
      undo: () => {}, redo: () => {}, leave: () => {}, ordered: () => true,
      reachedSays: reached, openReached: () => Boolean(reached() && opened.push(reached()!)),
    })
    const press = (key: string) => {
      const event = new KeyboardEvent('keydown', { key, cancelable: true })
      keys.onKey(event)
      return event.defaultPrevented
    }

    press('Tab')
    press('Tab')
    expect(said).toEqual(['In You, after ‘Ask’'])
    expect(press('Enter')).toBe(true)
    expect(opened).toEqual(['In You, after ‘Ask’'])
  })
})
