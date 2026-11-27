/**
 * The sequence diagram's canvas (canvas stage 4b): its picture read by `readSequencePicture`, its menus by
 * `sequenceMenuAt`, its Shapes panel in the sketch's groups (—, Over time, Around lifelines, On a message), the short
 * text a refused drag shows (OD-refused-drop), and its hint line (CC-L11).
 */
import type { StructureCanvas } from '../../lib/structureCanvases'
import { LIFELINE } from './sequenceContent'
import { sequenceMenuAt } from './sequenceMenus'
import { readSequencePicture } from './sequencePicture'

interface Group { readonly key: string; readonly heading: string | null; readonly kinds: readonly string[] }

const GROUPS: readonly Group[] = [
  { key: 'heads', heading: null, kinds: [LIFELINE] },
  { key: 'time', heading: 'Over time', kinds: ['message', 'divider', 'delay'] },
  { key: 'around', heading: 'Around lifelines', kinds: ['note', 'interaction_use', 'participant_box'] },
  { key: 'message', heading: 'On a message', kinds: ['grouping'] },
]

/** Where each kind goes, said when a drag of it is over a place that does not take it. */
const GOES: Readonly<Record<string, string>> = {
  lifeline: 'a lifeline goes between two heads',
  grouping: 'a fragment groups messages: right-click a message',
  participant_box: 'a box frames lifelines next to each other: right-click a head',
}

export const sequenceCanvas: StructureCanvas = {
  read: readSequencePicture,
  menuAt: sequenceMenuAt,
  shapeGroups: (kinds) => GROUPS
    .map((group) => ({ ...group, kinds: group.kinds.filter((kind) => kinds.includes(kind)) }))
    .filter((group) => group.kinds.length > 0),
  refusal: (kind, where, session) => {
    const none = session.content.nodes.every((node) => node.kind !== LIFELINE)
    if (kind === LIFELINE && none) return 'drop it on the paper'
    return GOES[kind] ?? `a ${session.labelOf(kind).toLowerCase()} goes on a lifeline’s stem${
      where.point ? '' : ', between two messages'}`
  },
  hint: 'Right-click a lifeline, a message or the gap between two heads for what fits there · '
    + 'hover a stem or a gap for its + · ▤ Shapes to drag new kinds in',
}
