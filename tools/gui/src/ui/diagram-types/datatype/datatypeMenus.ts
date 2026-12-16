/**
 * What a data-type canvas offers at a place (sketch 01, DT-1 … DT-3, DT-17, DT-20 … DT-22, finding 7): on the paper
 * the classifier kinds and a package; on a card, `cardMenu`; in a package, a class inside it; on a relation, an
 * association class and deleting it; on an n-ary diamond, the same. A selection of cards may be joined by an n-ary
 * association or put in a new package; generalizations to one general may be put in a set. Relations are drawn by
 * dragging from a card, so they are not on the paper's menu.
 */
import { connectionTypeLabel } from '../../../domain/connectionTypeLabel'
import type { MenuFollow } from '../../../domain/canvasMenu'
import type { AddEntry } from '../../../domain/partCommands'
import { capitalised } from '../../../domain/words'
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { CanvasMenu, CanvasSession, CanvasWhere } from '../../lib/structureCanvases'
import {
  CLASSIFIER, CLASSIFIER_KINDS, KIND_NAMES, MEMBER, NARY, NARY_END, PACKAGE, createClassifier, createRow, freshName,
  linkOf, named, nameOf,
} from './datatypeContent'
import { cardMenu } from './datatypeCardMenus'
import { deletionBlocked } from './classifierUses'
import { rowMenu } from './datatypeRows'
import { ENDED, endEntries } from './datatypeEnds'
import { arrangingEntries } from './datatypeArranging'
import type { PictureReading } from '../../../domain/canvasPicture'

const has = (session: CanvasSession, kind: string): boolean => session.structure.kinds.includes(kind)

/** A new card named in place where it is drawn; `inside` puts it in a package. */
const cardHere = (session: CanvasSession, kind: typeof CLASSIFIER_KINDS[number], inside: string | null): AddEntry => {
  const made = createClassifier(session, kind)
  const into = inside === null ? [] : [{ op: 'diagram.part.connect' as const, link: session.mint(MEMBER),
    connection: MEMBER, source: made.node, target: inside }]
  return { kind, label: `${KIND_NAMES[kind]} here`, names: made.node, commands: [made, ...into] }
}

const paperEntries = (session: CanvasSession): readonly AddEntry[] => {
  if (!has(session, CLASSIFIER)) return []
  const first = createClassifier(session, 'class')
  const primitive = session.primitives[0]
  const field = createRow(session, { id: first.node, kind: CLASSIFIER, fields: first.fields ?? {} },
    { name: 'field', type: primitive ? { kind: 'primitive', name: primitive } : undefined }, null)
  const pkg = session.mint(PACKAGE)
  return [
    ...CLASSIFIER_KINDS.map((kind) => cardHere(session, kind, null)),
    ...(has(session, PACKAGE) ? [{ kind: PACKAGE, label: 'Package here', names: pkg, commands: [{
      op: 'diagram.part.create' as const, node: pkg, kind: PACKAGE, fields: { label: freshName(session.content,
        'Package') } }] }] : []),
    { kind: 'class', label: 'Class here, with a first field', names: first.node,
      commands: [first, ...(field ? [field] : [])] },
  ]
}

const packageMenu = (session: CanvasSession, pkg: StructureNode): CanvasMenu => ({
  heading: `Inside ${nameOf(pkg)}`,
  entries: [
    ...CLASSIFIER_KINDS.map((kind) => cardHere(session, kind, pkg.id)),
    { kind: PACKAGE, label: `Delete package ${nameOf(pkg)}`, danger: true, key: 'Del',
      commands: [{ op: 'diagram.part.remove', node: pkg.id }], tells: `Package ${nameOf(pkg)} deleted.` },
  ],
})

/** "Attach an association class…" (DT-22, finding 7): a class standing for the association, named in place. */
const associationClass = (session: CanvasSession, of: string): AddEntry[] => {
  if (session.content.nodes.some((node) => node.fields['association_class_of'] === of)) return []
  const made = createClassifier(session, 'class', { association_class_of: of })
  return [{ kind: 'class', label: 'Attach an association class', names: made.node, commands: [made] }]
}

const relationMenu = (session: CanvasSession, link: StructureLink): CanvasMenu => ({
  heading: `${named(session.content, link.source)} — ${connectionTypeLabel(link.connection)} → ${
    named(session.content, link.target)}`,
  entries: [
    ...endEntries(session, link),
    ...(ENDED.includes(link.connection) ? associationClass(session, link.id) : []),
    { kind: CLASSIFIER, label: 'Delete relation', danger: true, key: 'Del',
      commands: [{ op: 'diagram.part.disconnect', link: link.id }],
      tells: `${capitalised(connectionTypeLabel(link.connection))} deleted.` },
  ],
})

const naryMenu = (session: CanvasSession, node: StructureNode): CanvasMenu => ({
  heading: 'N-ary association',
  entries: [
    ...associationClass(session, node.id),
    { kind: NARY, label: 'Delete n-ary association', danger: true, key: 'Del',
      commands: [{ op: 'diagram.part.remove', node: node.id }], tells: 'N-ary association deleted, with its ends.' },
  ],
})

/** The menu at a place of a data-type picture. */
export const datatypeMenuAt = (where: CanvasWhere, session: CanvasSession): CanvasMenu => {
  const id = where.place?.node ?? where.point?.container ?? null
  const row = id === null ? null : rowMenu(session, id)
  if (row) return row
  const node = id === null ? null : session.content.nodes.find((one) => one.id === id) ?? null
  const link = id === null || node ? null : linkOf(session.content, id)
  if (node?.kind === CLASSIFIER) return cardMenu(session, node, where.point)
  if (node?.kind === PACKAGE) return packageMenu(session, node)
  if (node?.kind === NARY) return naryMenu(session, node)
  if (link) return relationMenu(session, link)
  return { heading: 'Here', entries: paperEntries(session) }
}

/** "Join 3 classifiers…" (DT-21): an n-ary diamond with an end to each selected card. */
const joinEntry = (session: CanvasSession, cards: readonly StructureNode[]): AddEntry[] => {
  if (cards.length < 3 || !has(session, NARY)) return []
  const node = session.mint(NARY)
  return [{ kind: NARY, label: `Join ${cards.length} classifiers in an n-ary association`, commands: [{
    op: 'diagram.part.create', node, kind: NARY,
    ends: cards.map((card) => ({ connection: NARY_END, node: card.id, link: session.mint(NARY_END) })),
  }] }]
}

/** "Put in a new package…" (DT-20): the package and the memberships, one step, the package named in place. */
const newPackageEntry = (session: CanvasSession, cards: readonly StructureNode[]): AddEntry[] => {
  if (!has(session, PACKAGE)) return []
  const pkg = session.mint(PACKAGE)
  const leaving = session.content.links.filter((link) => link.connection === MEMBER
    && cards.some((card) => card.id === link.source))
  return [{ kind: PACKAGE, label: 'Put in a new package', names: pkg, commands: [
    { op: 'diagram.part.create', node: pkg, kind: PACKAGE, fields: { label: freshName(session.content, 'Package') } },
    ...leaving.map((link) => ({ op: 'diagram.part.disconnect' as const, link: link.id })),
    ...cards.map((card) => ({ op: 'diagram.part.connect' as const, link: session.mint(MEMBER), connection: MEMBER,
      source: card.id, target: pkg })),
  ] }]
}

/** "Put in a generalization set…" (DT-17): generalizations sharing one general, grouped by a new set. */
const generalizationSet = (session: CanvasSession, links: readonly StructureLink[]): AddEntry[] => {
  const general = links[0]?.target
  if (links.length < 2 || !links.every((link) => link.connection === 'dt-generalization' && link.target === general)
    || !has(session, 'generalization_set')) return []
  const set = session.mint('generalization_set')
  return [{ kind: 'generalization_set', label: 'Put in a generalization set', commands: [
    { op: 'diagram.part.create', node: set, kind: 'generalization_set', fields: { is_covering: false,
      is_disjoint: true } },
    ...links.map((link) => ({ op: 'diagram.part.edit' as const, node: link.id, fields: { generalization_set: set } })),
  ] }]
}

/** A selection holding a card another diagram types by is not deleted: the first such card's refusal (DT-24). */
const blockedOf = (cards: readonly StructureNode[]): { readonly follow?: MenuFollow } => {
  const blocked = cards.map(deletionBlocked).find((one) => one !== null)
  return blocked ? { follow: { blocked } } : {}
}

/** The menu for several selected cards or relations. */
export const datatypeSelectionMenu = (
  nodes: readonly string[], session: CanvasSession, reading: PictureReading | null = null,
): CanvasMenu | null => {
  const cards = session.content.nodes.filter((node) => node.kind === CLASSIFIER && nodes.includes(node.id))
  const links = session.content.links.filter((link) => nodes.includes(link.id))
  const entries = [
    ...(cards.length === nodes.length ? [...joinEntry(session, cards), ...newPackageEntry(session, cards)] : []),
    ...(links.length === nodes.length ? generalizationSet(session, links) : []),
    ...arrangingEntries(nodes, session, reading),
    { kind: CLASSIFIER, label: `Delete ${nodes.length} parts`, danger: true, key: 'Del', ...blockedOf(cards),
      commands: [
      ...links.map((link) => ({ op: 'diagram.part.disconnect' as const, link: link.id })),
      ...nodes.filter((id) => !links.some((link) => link.id === id))
        .map((node) => ({ op: 'diagram.part.remove' as const, node })),
    ], tells: `${nodes.length} parts deleted.` },
  ]
  return { heading: `${nodes.length} selected`, entries }
}
