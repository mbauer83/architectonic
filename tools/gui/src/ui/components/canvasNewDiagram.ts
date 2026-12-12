/**
 * *New diagram…* on a canvas (B212): what was selected there starts a new diagram, drawn up in the create form
 * without leaving the canvas or the edits it holds.
 *
 * The host that can show the form provides how it is opened (`CanvasNewDiagram.vue`); a canvas whose host provides
 * none does not offer the entry. A scratchpad offers none either: its lift already draws a view of what it lifts,
 * and its notes are not model elements until then.
 */
import { inject, type InjectionKey } from 'vue'
import type { CanvasMenuItem } from './canvasMenu'
import type { AddEntry } from '../../domain/partCommands'
import type { StructureContent } from '../../domain/structureOffers'

/** Open the create form on these entities, by id. */
export type OpenNewDiagram = (entityIds: readonly string[]) => void
export const newDiagramKey: InjectionKey<OpenNewDiagram> = Symbol('newDiagram')

const LABEL = 'New diagram…'
const hintOf = (count: number): string =>
  (count ? 'starts with what is selected; this canvas stays as it is' : 'this canvas stays as it is')

/** The entry in a menu of `CanvasMenu.vue`; *count* is how many shapes it would start with. */
export const newDiagramItem = (count: number): CanvasMenuItem => ({
  id: 'new-diagram', label: LABEL, hint: hintOf(count), divider: true, testid: 'menu-new-diagram',
})

/** The entry in a structure canvas's menu: it changes nothing on the canvas, so it carries no command. */
export const NEW_DIAGRAM_ENTRY: AddEntry = { kind: '', label: LABEL, commands: [] }

/** The model elements the selected nodes of a structure canvas stand for (their *Represents* binding), once each. */
export const representedBy = (content: StructureContent, nodes: readonly string[]): readonly string[] => {
  const bound = content.nodes.filter((node) => nodes.includes(node.id)).map((node) => node.fields['entity_id'])
  return [...new Set(bound.filter((id): id is string => typeof id === 'string' && id !== ''))]
}

/** How the canvas's host opens the form, or null where it shows none. */
export const useNewDiagram = (): OpenNewDiagram | null => inject(newDiagramKey, null)

/**
 * The entry on a structure canvas: *offered* is a menu with the entry after its own, where the host shows the
 * form — the menu a right-click opens, not the one a "+" or a key opens to add at a place, which lists only what
 * may be added there; *taken* answers whether an entry chosen was this one, and then opens the form on what
 * *seed* names.
 */
export function useMenuNewDiagram(seed: () => readonly string[], close: () => void) {
  const open = useNewDiagram()
  const offered = <M extends { readonly entries: readonly AddEntry[] }>(menu: M | null): M | null =>
    (menu && open ? { ...menu, entries: [...menu.entries, NEW_DIAGRAM_ENTRY] } : menu)
  const taken = (entry: AddEntry): boolean => {
    if (entry !== NEW_DIAGRAM_ENTRY) return false
    close()
    open?.(seed())
    return true
  }
  return { offered, taken }
}
