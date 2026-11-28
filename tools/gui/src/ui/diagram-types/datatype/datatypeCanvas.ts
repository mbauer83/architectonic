/**
 * The data-type diagram's canvas (canvas stage 4a): its picture read by `readDatatypePicture`, its menus by
 * `datatypeMenuAt`, its Shapes panel in the sketch's groups (the classifier kinds and a package; inside a card a field
 * or a literal), the short text a refused drag shows (OD-refused-drop), its hint line (CC-L11), its reading order —
 * cards, then packages, diamonds and relations — and its Properties panel.
 */
import type { CanvasMenu, CanvasSession, StructureCanvas } from '../../lib/structureCanvases'
import {
  CLASSIFIER, CLASSIFIER_KINDS, KIND_NAMES, NARY, PACKAGE, kindOf, nameOf, rowCollection,
} from './datatypeContent'
import { readDatatypePicture } from './datatypePicture'
import { datatypeMenuAt, datatypeSelectionMenu } from './datatypeMenus'
import { addRowEntry } from './datatypeCardMenus'
import { datatypeNaming, datatypeProperties } from './datatypeSheet'
import { datatypeNudge, datatypePressAt } from './datatypeGestures'
import { datatypeHandles } from './datatypeResize'
import { datatypeNotices } from './datatypeNotices'
import {
  datatypeInside, datatypeOutside, rowNeighbour, rowOf, rowStep, rowsMenu,
} from './datatypeRows'
import { readClassifierUses } from './classifierUses'
import { readWorkspaceClassifiers } from './workspaceClassifiers'

const LABELS: Readonly<Record<string, string>> = { ...KIND_NAMES, attribute: 'Field', literal: 'Literal' }

/** Where each kind goes, said while a drag of it is over a place that does not take it. */
const refusalOf = (kind: string, card: ReturnType<typeof kindOf> | null): string => {
  if (kind === 'attribute') {
    return card === 'primitive' ? 'a primitive holds no fields — make it a data type first'
      : card === 'enumeration' ? 'an enumeration holds literals, not fields' : 'a field goes inside a card'
  }
  if (kind === 'literal') return 'a literal goes inside an enumeration'
  return 'drop it on the paper, or in a package'
}

const order = (session: CanvasSession): readonly string[] => [
  ...[CLASSIFIER, PACKAGE, NARY].flatMap((kind) => session.content.nodes.filter((node) => node.kind === kind)
    .map((node) => node.id)),
  ...session.content.links
    .filter((link) => link.connection.startsWith('dt-') && link.connection !== 'dt-package-member')
    .map((link) => link.id),
]

/** `N`: a new row at the card's end, or right after the row in focus. */
const newAt = (node: string, session: CanvasSession): CanvasMenu => {
  const row = rowOf(session, node)
  const card = row?.card ?? session.content.nodes.find((one) => one.id === node && one.kind === CLASSIFIER)
  const entry = card ? addRowEntry(session, card, row ? row.index + 1 : null) : null
  return { heading: card ? `New in ${nameOf(card)}` : 'Here', entries: entry ? [entry] : [] }
}

export const datatypeCanvas: StructureCanvas = {
  read: readDatatypePicture,
  menuAt: datatypeMenuAt,
  shapeGroups: (kinds) => [
    { key: 'cards', heading: null, labels: LABELS,
      kinds: [...(kinds.includes(CLASSIFIER) ? CLASSIFIER_KINDS : []), ...(kinds.includes(PACKAGE) ? [PACKAGE] : [])] },
    { key: 'inside', heading: 'Inside a card', labels: LABELS,
      kinds: kinds.includes(CLASSIFIER) ? ['attribute', 'literal'] : [] },
  ].filter((group) => group.kinds.length > 0),
  refusal: (kind, where, session) => {
    const card = session.content.nodes.find((node) => node.id === where.place?.node && node.kind === CLASSIFIER)
    return refusalOf(kind, card ? kindOf(card) : null)
  },
  hint: 'Drag a card to move it · drag from a card’s edge to draw a relation · + add field inside a card · '
    + 'right-click for what fits there',
  order,
  neighbour: (node, arrow, session) => {
    if (rowOf(session, node)) return rowNeighbour(node, arrow, session)
    const all = order(session)
    const at = all.indexOf(node)
    const next = arrow === 'ArrowDown' || arrow === 'ArrowRight' ? at + 1 : at - 1
    return at < 0 ? null : all[next] ?? null
  },
  step: rowStep,
  selectionMenu: (nodes, session, reading) => rowsMenu(session, nodes)
    ?? datatypeSelectionMenu(nodes, session, reading),
  newAt,
  keyRefusal: (key, nodes, session) => {
    const card = rowOf(session, nodes[0] ?? '')?.card ?? session.content.nodes.find((node) => node.id === nodes[0])
    return key.toLowerCase() === 'n' && card?.kind === CLASSIFIER && rowCollection(card) === null
      ? `${nameOf(card)} is a primitive: it holds no fields` : null
  },
  properties: datatypeProperties,
  naming: datatypeNaming,
  pressAt: datatypePressAt,
  nudge: datatypeNudge,
  handles: datatypeHandles,
  notices: datatypeNotices,
  inside: datatypeInside,
  outside: datatypeOutside,
  linkOf: () => null,
  opens: async (service, diagram) => readClassifierUses(service, diagram,
    await readWorkspaceClassifiers(service, diagram)),
}
