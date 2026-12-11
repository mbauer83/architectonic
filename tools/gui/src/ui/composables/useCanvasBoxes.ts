/**
 * The diagram's boxes edited on its canvas (D9, A-02.39), each edit one undoable step of the session:
 * a box renamed or deleted — never what it holds — a type box added inside one, and a new listed box round a
 * selection. What each edit makes of the groupings is `canvasBoxes`'s; this reads the session and steps it.
 *
 * An automatic box is edited as one of the diagram's own (B200 4.4): its kind's switch is turned off first —
 * the server writes the boxes of that kind down, the picture unchanged — and the edit applies to the box it
 * wrote, found by the labels of the boxes round it. Moving or sizing an automatic box is arranging only.
 *
 * A box the diagram states by an id is deleted as an intent the server compiles after the session's moves
 * into and out of boxes (`delete_grouping`), so a box those moves emptied or filled is deleted as it stands.
 */
import type { AuthoredGrouping } from '../../domain/authoredGrouping'
import {
  type Trail, boxIds, labelTrail, renamedBox, trailOf, trailOfLabels, withNewBox, withTypeBox, withoutBox,
} from '../../domain/layout/canvasBoxes'
import { childrenOf } from '../../domain/layout/canvasArrangement'
import type { DiagramEditing } from './useDiagramEditing'

export function useCanvasBoxes(editing: DiagramEditing) {
  /** The boxes as the session has them: its own once it edited one, else the diagram's. */
  const boxesNow = (): readonly AuthoredGrouping[] =>
    editing.session.state.value?.groupings ?? editing.statedGroupings()
  /** The switch that computes boxes of *kind*, turned off: its name and its off value; null where none does. */
  const switchOff = (kind: string): readonly [string, string] | null => {
    const option = editing.switches.value.find((one) => one.switch?.computes === kind)
    return option?.switch ? [option.name, option.switch.off] : null
  }

  /** The box *alias* changed by *change*; an automatic box made the diagram's own first, as its own step. */
  const edit = async (
    alias: string, change: (owned: readonly AuthoredGrouping[], trail: Trail) => AuthoredGrouping[],
  ): Promise<boolean> => {
    const picture = editing.session.geometry.value
    const box = picture?.boxes.find((one) => one.alias === alias)
    if (!picture || !box) return false
    if (box.kind === 'domain' || box.kind === 'type') {
      const off = switchOff(box.kind)
      const labels = labelTrail(picture, alias)
      if (!off || !await editing.restate((now) => ({ ...now, options: { ...now.options, [off[0]]: off[1] } }))) {
        return false
      }
      return editing.restate((now) => {
        const trail = trailOfLabels(boxesNow(), labels)
        return trail ? { ...now, groupings: change(boxesNow(), trail) } : null
      })
    }
    return editing.restate((now) => {
      const trail = trailOf(boxesNow(), picture, alias)
      return trail ? { ...now, groupings: change(boxesNow(), trail) } : null
    })
  }

  const remove = (alias: string): Promise<boolean> => {
    const box = editing.session.geometry.value?.boxes.find((one) => one.alias === alias)
    const id = box?.kind === 'authored-grouping' ? box.key : undefined
    return id !== undefined && boxIds(boxesNow()).includes(id)
      ? editing.restate((now) => ({
        ...now, regroupings: [...now.regroupings ?? [], { intent: 'delete_grouping', grouping: id }],
      }))
      : edit(alias, withoutBox)
  }
  /** Whether nothing is drawn in the box *alias*: the picture says so, or the session removed what it held. */
  const holdsNothing = (alias: string): boolean => {
    const picture = editing.session.geometry.value
    const box = picture?.boxes.find((one) => one.alias === alias)
    return Boolean(picture && box) && (box?.holds_nothing === true || !childrenOf(picture!).get(alias)?.length)
  }

  return {
    rename: (alias: string, label: string) => edit(alias, (owned, trail) => renamedBox(owned, trail, label)),
    remove,
    /**
     * The boxes among *aliases* that hold nothing, deleted where *permitted* — asked only when there is one:
     * what the Delete key does with a box. The key takes elements off the diagram, and there is nothing to
     * take off an empty box but the box. One that holds something stays.
     */
    removeEmpty: async (aliases: readonly string[], permitted: () => boolean): Promise<boolean> => {
      const empty = aliases.filter(holdsNothing)
      if (empty.length === 0 || !permitted()) return false
      let any = false
      for (const alias of empty) any = await remove(alias) || any
      return any
    },
    addTypeBox: (alias: string, type: string, label: string) =>
      edit(alias, (owned, trail) => withTypeBox(owned, trail, type, label)),
    /** A new listed box labelled *label* round the elements *aliases*. */
    newBox: (aliases: readonly string[], label: string) => editing.restate((now) => {
      const keys = (editing.session.geometry.value?.elements ?? [])
        .flatMap((one) => (aliases.includes(one.alias) && one.key !== undefined ? [one.key] : []))
      return keys.length && label.trim() ? { ...now, groupings: withNewBox(boxesNow(), keys, label.trim()) } : null
    }),
  }
}

export type CanvasBoxes = ReturnType<typeof useCanvasBoxes>
