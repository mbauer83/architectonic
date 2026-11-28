/**
 * The diagrams a structure canvas's parts link to (owner OD-ref, SQ-26): the one a selected part opens — on *Open ↗*,
 * a double-click or `Alt`+`Enter`, through `useStructureLinkOpening` — and Save, which leaves edit mode and opens the
 * new diagram it created, if it created one ("+ New sequence diagram '…', opened after Save"); and Back from a
 * diagram a link opened, which finds the selection and the scroll as they were left. A new diagram is not
 * opened before Save: until then it exists only as the session's placeholder. Names no type.
 */
import { computed, nextTick, type Ref } from 'vue'
import { clearReturnPoint, returnPointFor } from '../lib/diagramReturn'
import type { LinkedDiagram } from '../../domain/canvasMenu'
import type { CanvasSession, StructureCanvas } from '../lib/structureCanvases'
import type { EditSessionExits } from './useEditSessionExits'
import type { StructureEditing } from './useStructureEditing'
import { useStructureLinkOpening } from './useStructureLinkOpening'
import type { StructureSelection } from './useStructureSelection'
import type { useStructurePicture } from './useStructurePicture'

interface Sources {
  readonly diagramId: () => string
  readonly canvas: () => StructureCanvas | null
  readonly context: () => CanvasSession | null
  readonly session: StructureEditing
  readonly selection: StructureSelection
  readonly picture: ReturnType<typeof useStructurePicture>
  readonly stage: Readonly<Ref<HTMLElement | null>>
  readonly exits: EditSessionExits
  /** Edit mode is left: Save's own leaving. */
  readonly done: () => void
}

export function useStructureLinks({ diagramId, canvas, context, session, selection, picture, stage, exits, done }:
Sources) {
  /** Whether the session is still open: Back returns to edit mode only from a session left open (SQ-ref4). */
  let editing = true
  const links = useStructureLinkOpening(exits, () => ({
    diagramId: diagramId(), editing, unsaved: session.changes.value.length > 0, selection: selection.selected.value,
    scroll: { left: stage.value?.scrollLeft ?? 0, top: stage.value?.scrollTop ?? 0 },
  }))

  /** The stored diagram a part opens; none for a new one, which exists only once saved. */
  const linkOf = (node: string | null): LinkedDiagram | null => {
    const type = canvas()
    const now = context()
    const target = node && type && now ? type.linkOf(node, now) : null
    return target && !session.isNewDiagram(target.id) ? target : null
  }
  const selected = computed(() => (selection.selected.value.length === 1 ? linkOf(selection.focus.value) : null))

  const openAt = (event: MouseEvent) => {
    const target = linkOf(picture.whereAt(event.clientX, event.clientY).place?.node ?? null)
    if (target) links.open(target)
  }
  /** Save leaves edit mode, and opens the new diagram it created, if any. */
  const save = async () => {
    if (!await session.save()) return
    editing = false
    done()
    const made = session.created.value.at(-1)
    if (made) links.open(made)
  }

  /** Back from a diagram a link opened: the selection and the scroll as they were left (SQ-ref4). */
  const restore = async () => {
    const point = returnPointFor(diagramId())
    clearReturnPoint()
    if (!point) return
    await nextTick()
    selection.selected.value = point.selection
    stage.value?.scrollTo(point.scroll.left, point.scroll.top)
  }

  return { ...links, selected, openAt, save, restore }
}
