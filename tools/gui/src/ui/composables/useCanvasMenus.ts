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

/** A menu: the heading naming the place, and its entries. */
export interface OpenMenu {
  readonly heading: string
  readonly entries: readonly AddEntry[]
}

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
export type ApplyStep = (commands: readonly PartCommand[], names: string | null, tells?: string | null) => void

/** A new diagram of a type, named as typed, created at Save: the placeholder its parts name it by until then. */
export type NewDiagram = (name: string, diagramType: string) => LinkedDiagram

export function useCanvasMenus(apply: ApplyStep, newDiagram: NewDiagram) {
  const open = shallowRef<OpenAtPointer | null>(null)
  const close = () => { open.value = null }
  const at = (): { x: number; y: number } => ({ x: open.value?.x ?? 0, y: open.value?.y ?? 0 })

  const show = (x: number, y: number, menu: OpenMenu) => { open.value = { x, y, menu } }
  /** Open what an entry leads to, where the pointer is. */
  const follow = (x: number, y: number, next: MenuFollow) => { open.value = { x, y, ...next } }

  /** Choose an entry: apply it as one step, or open what follows it in the same place. */
  const choose = (entry: AddEntry) => {
    if (entry.follow) {
      const { x, y } = at()
      follow(x, y, entry.follow)
      return
    }
    close()
    apply(entry.commands, entry.names ?? null, entry.tells ?? null)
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
