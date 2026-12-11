/**
 * A diagram open on its page while something else writes it — an MCP tool, a REST client, another tab
 * (B223 #74, #77). The page hears every completed write (`artifact_write_completed`, as the lists do), and:
 *
 * - **read**, the diagram is read again: the picture follows;
 * - **edited with nothing unsaved**, the page and then the session are read again: the canvas follows;
 * - **edited with unsaved changes**, nothing is taken away: the session says it is stale and offers Reload.
 *
 * Reading again reads the page before the session, because the session starts from what the page says the
 * diagram holds: opened again over the page as it was, its next save would have written that membership back.
 *
 * A session that went on from the picture it had opened kept its elements, its lines and whether the picture
 * is arranged by hand from before the change — on a picture read as automatic no line is shaped — and its save
 * was refused for what the stale layout named, never for being stale.
 */
import { Effect } from 'effect'
import { nextTick, onBeforeUnmount, onMounted, watch, type Ref } from 'vue'
import { apiUrl } from '../../adapters/http/apiAddress'
import { placingLayout } from '../../domain/layout/arrangementLayout'
import type { DiagramEditing } from './useDiagramEditing'
import type { PictureSource } from './pictureSource'

export const CHANGED_ELSEWHERE =
  'This diagram was changed elsewhere since it was read. Reload reads it as it is now; what is unsaved here is left.'

/** *value* spelled with its keys in order, so two readings of one stored block compare as text. */
const spelled = (value: unknown): string => JSON.stringify(value, (_key, held: unknown) =>
  (held && typeof held === 'object' && !Array.isArray(held)
    ? Object.fromEntries(Object.entries(held).sort(([one], [other]) => one.localeCompare(other))) : held))

/** Whether two readings of a diagram are of one stored state: what a replacement replaces, and its layout. */
export const sameStoredDiagram = (
  one: { readonly revision?: string; readonly layout?: unknown },
  other: { readonly revision?: string; readonly layout?: unknown },
): boolean => one.revision === other.revision && spelled(one.layout ?? null) === spelled(other.layout ?? null)

export function useDiagramChangedElsewhere(parts: {
  /** The session, whose `reload` reads it again and nothing else. */
  readonly editing: Pick<DiagramEditing, 'saving' | 'loading' | 'stale' | 'error' | 'changes' | 'reload' | 'readAs'>
  /** Whether the session is open; closed, the page is the reader's. */
  readonly active: Readonly<Ref<boolean>>
  readonly source: Pick<PictureSource, 'read'>
  /** Read the page again, and whether that read is still under way. */
  readonly reloadPage: () => void
  readonly pageLoading: Readonly<Ref<boolean>>
}) {
  const { editing } = parts
  let events: EventSource | null = null
  let asking = false

  const pageRead = async (): Promise<void> => {
    parts.reloadPage()
    await nextTick()
    if (!parts.pageLoading.value) return
    await new Promise<void>((resolve) => {
      const stop = watch(parts.pageLoading, (loading) => { if (!loading) { stop(); resolve() } })
    })
  }
  /** The page, then the session, read as the diagram is now. */
  const readAgain = async (): Promise<boolean> => {
    await pageRead()
    return editing.reload()
  }

  const written = async (): Promise<void> => {
    if (!parts.active.value) { parts.reloadPage(); return }
    // The session's own save is under way, or it has said it is stale already: nothing more to find out.
    if (asking || editing.saving.value || editing.loading.value || editing.stale.value) return
    asking = true
    try {
      const stored = await Effect.runPromise(parts.source.read())
      const now = { revision: stored.revision, layout: placingLayout(stored.layout) }
      if (!parts.active.value || editing.saving.value || sameStoredDiagram(now, editing.readAs())) return
      if (editing.changes.value.length === 0) await readAgain()
      else {
        editing.stale.value = true
        editing.error.value = CHANGED_ELSEWHERE
      }
    } catch {
      // Not read: the next write asks again, and a save over a changed diagram is refused as it was.
    } finally {
      asking = false
    }
  }

  onMounted(() => {
    events = new EventSource(apiUrl('/api/events'))
    events.addEventListener('artifact_write_completed', () => { void written() })
  })
  onBeforeUnmount(() => events?.close())

  return { readAgain, written }
}
