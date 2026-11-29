/**
 * What is selected on a structure canvas (canvas stage 4, CC-L8, CC-K1, CC-K7, CC-K8): the selected nodes in the
 * order they were chosen — a click selects one, `Shift`/`Ctrl`+click adds or takes one away — where they are drawn,
 * the Properties panel's sheet for one of them, and the naming open in place (SQ-2, `F2`).
 *
 * A node the session's steps took away leaves the selection with it. Names no type: the sheet, the naming and the
 * places are the registered canvas's and its picture reader's.
 */
import { computed, shallowRef, watch } from 'vue'
import type { PictureBox, PicturePlace, PictureReading } from '../../domain/canvasPicture'
import type { InPlaceNaming, PropertiesSheet } from '../../domain/canvasProperties'
import type { CanvasSession, StructureCanvas } from '../lib/structureCanvases'

interface Sources {
  readonly canvas: () => StructureCanvas | null
  readonly session: () => CanvasSession | null
  readonly reading: () => PictureReading | null
}

/** One node to name in place, and whether what is typed joins the step that created it (SQ-2) or is a step itself. */
interface Naming { readonly node: string; readonly joins: boolean }

const union = (boxes: readonly PictureBox[]): PictureBox | null => boxes.length === 0 ? null : boxes.reduce((a, b) => {
  const x = Math.min(a.x, b.x)
  const y = Math.min(a.y, b.y)
  return { x, y, width: Math.max(a.x + a.width, b.x + b.width) - x,
    height: Math.max(a.y + a.height, b.y + b.height) - y }
})

/**
 * Whether a right-click opens the menu of a selection of several shapes: the pointer is on one of them — on the shape
 * itself, or on a part inside it (a row of one of several selected cards). `pressed` is what is under the pointer: the
 * part, then the place it is in.
 */
export const opensSelectionMenu = (selected: readonly string[], pressed: readonly (string | undefined)[]): boolean =>
  selected.length > 1 && pressed.some((node) => node !== undefined && selected.includes(node))

export function useStructureSelection({ canvas, session, reading }: Sources) {
  const selected = shallowRef<readonly string[]>([])
  const naming = shallowRef<Naming | null>(null)

  const placesOf = (node: string): readonly PicturePlace[] =>
    [...reading()?.places ?? [], ...reading()?.parts ?? []].filter((one) => one.node === node)
  /** Where a node is drawn first (a lifeline's head before its stem): where its menu and its naming open. */
  const placeOf = (node: string): PicturePlace | null => placesOf(node)[0] ?? null

  const select = (node: string | null, extend = false) => {
    if (node === null) selected.value = []
    else if (!extend) selected.value = [node]
    else selected.value = selected.value.includes(node)
      ? selected.value.filter((one) => one !== node) : [...selected.value, node]
  }
  const clear = () => select(null)
  /** Add a part to the selection, or take it away (`Shift`+click on a row, DT-16): only parts of one node together. */
  const togglePart = (part: string) => {
    const type = canvas()
    const now = session()
    const parentOf = (id: string) => (type && now ? type.outside?.(id, now) ?? null : null)
    const parent = parentOf(part)
    const siblings = selected.value.filter((one) => parent !== null && parentOf(one) === parent)
    selected.value = siblings.includes(part) ? siblings.filter((one) => one !== part) : [...siblings, part]
  }

  /** The one node `Tab`, the arrows and the single-node keys act on: the last chosen. */
  const focus = computed(() => selected.value.at(-1) ?? null)
  const outlines = computed(() => selected.value.flatMap(placesOf))
  /** Where the selection is drawn, together: where a menu for it opens. */
  const bounds = computed(() => union(outlines.value.map((one) => one.box)))

  const sheet = computed((): PropertiesSheet | null => {
    const type = canvas()
    const now = session()
    return type && now && selected.value.length === 1 ? type.properties(selected.value[0], now) : null
  })

  const nameNow = computed((): InPlaceNaming | null => {
    const type = canvas()
    const now = session()
    const node = naming.value?.node
    return type && now && node ? type.naming(node, now) : null
  })
  /** Open naming on a node once it is drawn: right after the step that created it, or on `F2`. */
  const name = (node: string, joins: boolean) => {
    naming.value = { node, joins }
    selected.value = [node]
  }
  const stopNaming = () => { naming.value = null }

  // A node, link or part gone from the content (undone, deleted) leaves the selection and any naming with it.
  watch(() => session()?.content, (content) => {
    const now = session()
    if (!content || !now) return
    const inside = (node: string) => canvas()?.inside?.(node, now).map((part) => part.id) ?? []
    const present = new Set([...content.nodes.flatMap((node) => [node.id, ...inside(node.id)]),
      ...content.links.map((link) => link.id)])
    if (selected.value.some((one) => !present.has(one))) {
      selected.value = selected.value.filter((one) => present.has(one))
    }
  })

  return {
    selected, focus, outlines, bounds, sheet, select, clear, togglePart, placeOf,
    naming: computed(() => naming.value), nameNow, name, stopNaming,
  }
}

export type StructureSelection = ReturnType<typeof useStructureSelection>
