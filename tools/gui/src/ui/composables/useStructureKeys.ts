/**
 * The keyboard of a structure canvas (CC-K1, CC-K3 – CC-K8, SQ-10, SQ-18, SQ-20, SQ-29): `Tab` through the type's
 * reading order, arrows along its axes, `Alt`+arrows reordering, `Menu` / `Shift`+`F10` the menu at the selection,
 * `N` what may be added there, `F2` naming in place, `Delete` and the letter keys the entry of the selection's menu
 * that carries that key — so a key does exactly what its entry would, and is refused in words where none fits.
 * `[` / `]` say once that order is meaning here. `Enter` goes into a node's parts (a card's rows) and `Esc` back out
 * of them. `Ctrl`+`Z` / `Ctrl`+`Y` step the history; `Esc` clears the selection, then leaves.
 *
 * Names no type: every answer is the registered canvas's.
 */
import type { AddEntry } from '../../domain/partCommands'
import type { PictureReading } from '../../domain/canvasPicture'
import type { CanvasArrow, CanvasMenu, CanvasSession, StructureCanvas } from '../lib/structureCanvases'
import { isTypingIn } from '../lib/keyboardScheme'
import { editKeyOf } from './editModeKeys'
import type { StructureSelection } from './useStructureSelection'

/** What the keys drive: the session's steps, the menus at a node, and what is said beside the selection. */
export interface StructureKeyActions {
  readonly canvas: () => StructureCanvas | null
  readonly session: () => CanvasSession | null
  readonly selection: StructureSelection
  /** Whether keys are the canvas's now (ready, and no menu, dialog or naming has them). */
  readonly listening: () => boolean
  /** Whether the picture itself has the focus: only then does `Tab` walk its parts. */
  readonly focused: () => boolean
  readonly apply: (entry: AddEntry) => void
  /** Open a menu at the selection (or the picture's centre where nothing is selected). */
  readonly openMenu: (menu: CanvasMenu) => void
  /** The menu at one node, as a right-click on it opens it. */
  readonly menuAtNode: (node: string) => CanvasMenu | null
  readonly paperMenu: () => void
  readonly say: (text: string) => void
  readonly undo: () => void
  readonly redo: () => void
  readonly leave: () => void
  /** Whether order on this canvas is meaning (ordinal, banded-flow): then `[` / `]` say so. */
  readonly ordered: () => boolean
  /** Where `Tab` reached an insertion point (AC-10): open its menu, true; false where the focus is on none. */
  readonly openReached?: () => boolean
  /** The heading of the insertion point `Tab` reached, said on arriving there; null where it reached none. */
  readonly reachedSays?: () => string | null
  /** The picture as read now: the "+"s a type may put in its `Tab` order. */
  readonly reading?: () => PictureReading | null
}

const ARROWS: readonly string[] = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']
const isArrow = (key: string): key is CanvasArrow => ARROWS.includes(key)

/** The key hint an entry would carry for this key press ("A", "⇧A", "Del", "G", "C"). */
const hintOf = (event: KeyboardEvent): string | null => {
  if (event.key === 'Delete' || event.key === 'Backspace') return 'Del'
  if (event.key.length !== 1 || !/[a-z]/i.test(event.key)) return null
  return `${event.shiftKey ? '⇧' : ''}${event.key.toUpperCase()}`
}

export function useStructureKeys(actions: StructureKeyActions) {
  const { selection } = actions
  let saidOrder = false

  const selectionMenu = (): CanvasMenu | null => {
    const ids = selection.selected.value
    const type = actions.canvas()
    const now = actions.session()
    if (!type || !now || ids.length === 0) return null
    return ids.length === 1 ? actions.menuAtNode(ids[0]) : type.selectionMenu(ids, now, actions.reading?.() ?? null)
  }

  const tab = (back: boolean): boolean => {
    const type = actions.canvas()
    const now = actions.session()
    const order = type && now ? type.order(now, actions.reading?.() ?? null) : []
    if (!order.length) return false
    const at = selection.focus.value ? order.indexOf(selection.focus.value) : -1
    const next = at < 0 ? (back ? order.length - 1 : 0) : at + (back ? -1 : 1)
    if (next < 0 || next >= order.length) return false
    selection.select(order[next])
    const heading = actions.reachedSays?.()
    if (heading) actions.say(heading)
    return true
  }

  const arrow = (key: CanvasArrow, reorder: boolean) => {
    const type = actions.canvas()
    const now = actions.session()
    const node = selection.focus.value
    if (!type || !now || !node) return
    const read = actions.reading?.() ?? null
    const nudged = !reorder && read && type.nudge ? type.nudge(node, key, now, read) : null
    if (nudged && 'commands' in nudged) {
      actions.apply({ kind: '', label: nudged.says, commands: nudged.commands, says: nudged.says,
        ...(nudged.layout ? { layout: nudged.layout } : {}) })
      return
    }
    if (!reorder) {
      const next = type.neighbour(node, key, now)
      if (next) selection.select(next)
      if (next) sayPart(next)
      return
    }
    const step = type.step(node, key, now)
    if (!step) return
    if ('refused' in step) return actions.say(step.refused)
    actions.apply({ kind: '', label: step.says, commands: step.commands, says: step.says,
      ...(step.layout ? { layout: step.layout } : {}) })
    actions.say(step.says)
  }

  /** A key carried by an entry of the selection's menu: applied on one node, the menu opened on several. */
  const entryKey = (hint: string): boolean => {
    const menu = selectionMenu()
    const entry = menu?.entries.find((one) => one.key === hint)
    if (menu && entry) {
      if (selection.selected.value.length > 1 && hint !== 'Del') actions.openMenu(menu)
      else actions.apply(entry)
      return true
    }
    const type = actions.canvas()
    const now = actions.session()
    const why = type && now && selection.selected.value.length
      ? type.keyRefusal(hint, selection.selected.value, now) : null
    if (why) actions.say(why)
    return why !== null
  }

  /** `Enter` goes into the focused node's parts (a card's rows): the first is selected, and said. */
  const into = (): boolean => {
    const type = actions.canvas()
    const now = actions.session()
    const node = selection.focus.value
    const first = type && now && node ? type.inside?.(node, now)[0] : undefined
    if (!first) return false
    selection.select(first.id)
    actions.say(first.says)
    return true
  }
  /** The node the focused part is inside, where the focus is a part: `Esc` goes back out to it. */
  const outOf = (): string | null => {
    const type = actions.canvas()
    const now = actions.session()
    const part = selection.focus.value
    return type && now && part ? type.outside?.(part, now) ?? null : null
  }
  /** Saying where an arrow moved the focus to, where it moved among a node's parts. */
  const sayPart = (part: string) => {
    const type = actions.canvas()
    const now = actions.session()
    const parent = type && now ? type.outside?.(part, now) ?? null : null
    const said = parent && type && now ? type.inside?.(parent, now).find((one) => one.id === part)?.says : undefined
    if (said) actions.say(said)
  }

  const opensMenu = (event: KeyboardEvent): boolean =>
    event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')

  /** `Ctrl`+`Z`, `Ctrl`+`Shift`+`Z` and `Ctrl`+`Y`, read as edit mode reads them (`editKeyOf`). */
  const history = (event: KeyboardEvent): boolean => {
    const kind = editKeyOf(event)?.kind
    if (kind === 'undo') actions.undo()
    else if (kind === 'redo') actions.redo()
    return kind === 'undo' || kind === 'redo'
  }

  const handled = (event: KeyboardEvent): boolean => {
    if (event.ctrlKey || event.metaKey) return history(event)
    if (event.key === 'Escape') {
      const out = outOf()
      if (out) selection.select(out)
      else if (selection.selected.value.length) selection.clear()
      else actions.leave()
      return true
    }
    if (event.key === 'Enter' && !event.altKey) return actions.focused() && (actions.openReached?.() || into())
    if (event.key === 'Tab') return actions.focused() && tab(event.shiftKey)
    if (isArrow(event.key)) {
      arrow(event.key, event.altKey)
      return true
    }
    if (opensMenu(event)) {
      const menu = selectionMenu()
      if (menu) actions.openMenu(menu)
      else actions.paperMenu()
      return true
    }
    if (event.key === '[' || event.key === ']') {
      if (actions.ordered() && !saidOrder) actions.say('Order is the meaning here: Alt+arrows move along it')
      saidOrder = true
      return actions.ordered()
    }
    if (event.key === 'F2') {
      const node = selection.focus.value
      if (node) selection.name(node, false)
      return node !== null
    }
    if (!event.altKey && !event.shiftKey && (event.key === 'n' || event.key === 'N')) {
      const type = actions.canvas()
      const now = actions.session()
      const node = selection.focus.value
      if (type && now && node) actions.openMenu(type.newAt(node, now))
      else actions.paperMenu()
      return true
    }
    const hint = hintOf(event)
    return hint !== null && selection.selected.value.length > 0 && entryKey(hint)
  }

  const onKey = (event: KeyboardEvent) => {
    if (!actions.listening() || isTypingIn(event.target)) return
    if (handled(event)) event.preventDefault()
  }

  return { onKey, selectionMenu }
}
