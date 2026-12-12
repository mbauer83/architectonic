/**
 * Which edit session a diagram's page is in, and leaving it: the arranging canvas (`useDiagramEditMode`) or the
 * canvas over the diagram's own content (`useStructureCanvasEntry`), whichever the type offers.
 *
 * Done, and opening another page — another diagram included — with unsaved edits ask first, in the session's
 * own edit bar; saving or discarding there goes on to where the reader was going. Entering or leaving the
 * arranging canvas, and a new geometry while in it, frame the diagram again.
 */
import { computed, watch, type ComputedRef, type Ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, type RouteLocationNormalized, type Router } from 'vue-router'

/** What leaving an edit session asks of it. */
interface EditSession {
  mayLeave: (then: () => void) => boolean
  done: () => void
}

interface ArrangingCanvas extends EditSession {
  active: Readonly<Ref<boolean>>
  enter: () => void
  session: { geometry: Readonly<Ref<unknown>> }
}

interface ContentCanvas {
  offered: Readonly<Ref<boolean>>
  active: Readonly<Ref<boolean>>
  enter: () => void
}

export function useDiagramPageEditing(parts: {
  edit: ArrangingCanvas
  structureCanvas: ContentCanvas
  /** The content canvas's editor while it is open; its session then is the page's. */
  structureEditor: Readonly<Ref<EditSession | null>>
  router: Router
  frame: () => unknown
}): {
  editing: ComputedRef<boolean>; inEditMode: ComputedRef<boolean>; enterEdit: () => void; editSession: () => EditSession
} {
  const { edit, structureCanvas, structureEditor, router } = parts
  const editing = computed(() => edit.active.value)
  const inEditMode = computed(() => editing.value || structureCanvas.active.value)
  const enterEdit = () => (structureCanvas.offered.value ? structureCanvas.enter() : edit.enter())
  const editSession = (): EditSession => (structureCanvas.active.value ? structureEditor.value : null) ?? edit
  const askBeforeLeaving = (to: RouteLocationNormalized) => editSession().mayLeave(() => void router.push(to.fullPath))
  onBeforeRouteLeave(askBeforeLeaving)
  onBeforeRouteUpdate((to, from) => to.params.artifactId === from.params.artifactId || askBeforeLeaving(to))
  watch(editing, () => { void parts.frame() })
  watch(() => edit.session.geometry.value, () => { if (editing.value) void parts.frame() })
  return { editing, inEditMode, enterEdit, editSession }
}
