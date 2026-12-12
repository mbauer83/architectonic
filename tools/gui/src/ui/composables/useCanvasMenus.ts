/**
 * What a structure canvas has open at the pointer, and what choosing in it does (canvas stage 4): a menu whose
 * entries apply their commands as one step or open what follows them in the same place — a further menu, a chooser
 * (OD-chooser), a counted deletion (CC-B10), a choice between consequences (CC-B11), a choice of parts or of a
 * linked diagram. One thing is open at a time; choosing, `Esc` or Cancel closes it.
 *
 * Names no type: menus, choosers and confirmations arrive built by the type's canvas.
 */
import { shallowRef } from 'vue'
import type {
  BlockedStep, ChoicePrompt, Chooser, ChooserOption, Confirmation, DiagramLinkForm, LineEntry, LinkedDiagram,
  MenuFollow, PartsChoice,
} from '../../domain/canvasMenu'
import type { AddEntry } from '../../domain/partCommands'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import type { LayoutStep } from '../../domain/layout/sessionLayout'

/** A menu: the heading naming the place, and its entries — judged before one is chosen where it says so. */
export interface OpenMenu {
  readonly heading: string
  readonly entries: readonly AddEntry[]
  readonly judgedBy?: readonly string[]
}

/** What the rules of `codes` would say of each entry's step, in the entries' order; null where nothing. */
export type JudgeEntries = (entries: readonly AddEntry[], codes: readonly string[])
  => Promise<readonly (string | null)[]>

/** What is open, and where on the screen. */
export type OpenAtPointer = { readonly x: number; readonly y: number } & (
  | { readonly menu: OpenMenu }
  | { readonly chooser: Chooser }
  | { readonly confirm: Confirmation }
  | { readonly choice: ChoicePrompt }
  | { readonly blocked: BlockedStep }
  | { readonly link: DiagramLinkForm }
  | { readonly cover: PartsChoice }
  | { readonly entry: LineEntry }
)

/**
 * Apply one step; `names` is the node the step creates that is then named in place (SQ-2), else null; `tells` what
 * is said of it once taken, with Undo (CC-B9).
 */
export type ApplyStep = (commands: readonly PartCommand[], names: string | null, tells?: string | null,
  says?: string | null, layout?: LayoutStep) => void

/** A new diagram of a type, named as typed, created at Save: the placeholder its parts name it by until then. */
export type NewDiagram = (name: string, diagramType: string) => LinkedDiagram

/** What every menu an opener shows carries beyond the place's own entries (`canvasNewDiagram.ts`). */
export type MenuBeyond = (menu: OpenMenu) => OpenMenu

/**
 * *beyond* is applied to every menu an opener shows — a right-click, a key, a "+", a click on an empty picture — so
 * no opener offers less than another; what an entry leads to (`follow`) is that entry's and is shown as it is.
 */
export function useCanvasMenus(
  apply: ApplyStep, newDiagram: NewDiagram, judge: JudgeEntries | null = null, beyond: MenuBeyond = (menu) => menu,
) {
  const open = shallowRef<OpenAtPointer | null>(null)
  const close = () => { open.value = null }
  const at = (): { x: number; y: number } => ({ x: open.value?.x ?? 0, y: open.value?.y ?? 0 })

  /** A judged menu's entries marked with what they would bring, once the answer arrives and it is still open. */
  const judging = async (opened: OpenAtPointer, menu: OpenMenu, codes: readonly string[]) => {
    const warnings = await judge?.(menu.entries, codes).catch(() => null)
    if (!warnings || open.value !== opened) return
    const entries = menu.entries.map((entry, index) => {
      const warns = warnings[index]
      return warns ? { ...entry, warns } : entry
    })
    open.value = { x: opened.x, y: opened.y, menu: { ...menu, entries } }
  }
  const display = (x: number, y: number, menu: OpenMenu) => {
    const opened = { x, y, menu }
    open.value = opened
    if (menu.judgedBy?.length) void judging(opened, menu, menu.judgedBy)
  }
  /** Open a menu where an opener asks for it. */
  const show = (x: number, y: number, menu: OpenMenu) => display(x, y, beyond(menu))
  /** Open what an entry leads to, where the pointer is. */
  const follow = (x: number, y: number, next: MenuFollow) => {
    if ('menu' in next) return display(x, y, next.menu)
    open.value = { x, y, ...next }
  }

  /** Choose an entry: apply it as one step, or open what follows it in the same place. */
  const choose = (entry: AddEntry) => {
    if (entry.follow) {
      const { x, y } = at()
      follow(x, y, entry.follow)
      return
    }
    close()
    apply(entry.commands, entry.names ?? null, entry.tells ?? null, entry.says ?? null, entry.layout)
  }
  const chooseOption = (option: ChooserOption) => {
    if (option.refused !== null) return
    close()
    apply(option.commands, null)
  }
  const confirm = () => {
    const confirmed = open.value && 'confirm' in open.value ? open.value.confirm.commands : []
    close()
    apply(confirmed, null)
  }
  /** The parts and the diagram a link form was answered with. */
  const link = (parts: readonly string[], diagram: LinkedDiagram) => {
    const made = open.value && 'link' in open.value ? open.value.link.make(parts, diagram) : []
    close()
    apply(made, null)
  }
  /** The parts a link form was answered with, and the name of a new diagram to create at Save (SQ-26). */
  const linkNew = (parts: readonly string[], name: string) => {
    const form = open.value && 'link' in open.value ? open.value.link : null
    close()
    if (form) apply(form.make(parts, newDiagram(name, form.diagramType)), null)
  }
  /** The parts a parts choice was answered with. */
  const cover = (parts: readonly string[]) => {
    const made = open.value && 'cover' in open.value ? open.value.cover.make(parts) : []
    close()
    apply(made, null)
  }
  /** What a one-line entry made, or the option a choice was answered with: one step. */
  const enter = (commands: readonly PartCommand[]) => {
    close()
    apply(commands, null)
  }
  return { open, show, follow, choose, chooseOption, confirm, link, linkNew, cover, enter, close }
}
