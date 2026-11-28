/**
 * The activity diagram's canvas (canvas stage 4c): its picture read by `readActivityPicture`, its menus by
 * `activityMenuAt`, its Shapes panel in the sketch's groups (—, In a lane, Around steps), the short text a refused drag
 * shows (OD-refused-drop), its hint line (CC-L11), its reading order and steps along its axes, its selection menus and
 * its Properties panel. A step is dropped only on a "+": the flow is the layout (banded-flow).
 */
import type { StructureCanvas } from '../../lib/structureCanvases'
import { LANE, NOTE, PARTITION, REGION, lanesOf } from './activityContent'
import { activityMenuAt } from './activityMenus'
import { readActivityPicture } from './activityPicture'
import {
  activityKeyRefusal, activityNewAt, activitySelectionMenu, neighbourOf, readingOrder, stepOf,
} from './activityOrder'
import { activityNaming, activityProperties } from './activitySheet'
import { activityPressAt } from './activityGestures'
import { activityNotices } from './activityNotices'

interface Group { readonly key: string; readonly heading: string | null; readonly kinds: readonly string[] }

const GROUPS: readonly Group[] = [
  { key: 'lanes', heading: null, kinds: [LANE] },
  { key: 'flow', heading: 'In a lane', kinds: ['action', 'decision', 'switch', 'fork', 'object_node', 'end'] },
  { key: 'around', heading: 'Around steps', kinds: [NOTE, PARTITION, REGION] },
]

/** Where each kind goes, said when a drag of it is over a place that does not take it. */
const GOES: Readonly<Record<string, string>> = {
  [LANE]: 'a lane goes above the lanes: right-click there',
  [NOTE]: 'a note goes on a step: right-click the step',
  [PARTITION]: 'a partition groups steps that follow one another: select them, then G',
  [REGION]: 'a region groups steps: select them, then right-click',
}

export const activityCanvas: StructureCanvas = {
  read: readActivityPicture,
  menuAt: activityMenuAt,
  shapeGroups: (kinds) => GROUPS
    .map((group) => ({ ...group, kinds: group.kinds.filter((kind) => kinds.includes(kind)) }))
    .filter((group) => group.kinds.length > 0),
  refusal: (kind, _where, session) => lanesOf(session.content).length === 0 && kind !== LANE
    ? 'an activity needs its lanes first: right-click the paper'
    : GOES[kind] ?? 'drop it on a ⊕ to insert it into the flow',
  hint: 'Drop on a ⊕ to insert into the flow · drag a step sideways to change its lane · drag a lane header to reorder '
    + '· right-click for what fits there',
  order: readingOrder,
  neighbour: neighbourOf,
  step: stepOf,
  selectionMenu: activitySelectionMenu,
  newAt: activityNewAt,
  keyRefusal: activityKeyRefusal,
  properties: activityProperties,
  naming: activityNaming,
  pressAt: activityPressAt,
  notices: activityNotices,
  linkOf: () => null,
}
