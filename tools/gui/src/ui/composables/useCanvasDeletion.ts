/**
 * Taking elements off a canvas, or deleting them from the model, one from its menu or several from a
 * selection's (sketch 03·6, B201): removing them from this diagram only, which asks nothing; which are being
 * asked about before a deletion, and deleting them at Save in the order the confirmation answers, or removing
 * them instead. Each is one undoable step.
 */
import { ref, type Ref } from 'vue'
import type { CanvasCommand } from '../../ports/diagramWriteBodies'
import type { CanvasPopoverLevel } from './useCanvasPopover'
import type { DiagramEditing } from './useDiagramEditing'

/** An element drawn on the canvas: its alias there, and its id and name in the model. */
interface Drawn {
  readonly alias: string
  readonly id: string
  readonly name: string
}

export function useCanvasDeletion(
  editing: DiagramEditing,
  members: Readonly<Ref<readonly Drawn[]>>,
  popover: {
    readonly mode: Ref<CanvasPopoverLevel | null>
    readonly close: (refocus: boolean) => void
    readonly settle: (step: Promise<boolean>) => Promise<boolean>
  },
) {
  /** The elements the confirmation asks about; empty while none is open. */
  const deleting = ref<readonly Drawn[]>([])

  /** Ask about deleting the elements drawn under *aliases*. */
  const ask = (aliases: readonly string[]) => {
    deleting.value = members.value.filter((one) => aliases.includes(one.alias))
    if (deleting.value.length) popover.mode.value = 'delete'
  }
  /** Delete *ids* from the model at Save, in that order. */
  const confirm = (ids: readonly string[]) => {
    const commands = ids.map((id): CanvasCommand => ({ op: 'model.element.delete', artifact_id: id }))
    void popover.settle(editing.propose(commands))
  }
  /** Take the elements drawn under *aliases* off this diagram; the model keeps them. */
  const remove = (aliases: readonly string[]) => {
    editing.remove(aliases)
    popover.close(true)
  }
  const removeInstead = () => remove(deleting.value.map((one) => one.alias))
  return { deleting, ask, confirm, remove, removeInstead }
}
