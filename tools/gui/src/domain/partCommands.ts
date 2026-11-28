/**
 * The part commands a canvas session proposes (plan §3.6): telling them from model commands, saying them in the
 * change list, building the one-step fix that creates a missing prerequisite with the thing asked for, and seeing
 * the content they make before Save — so the next menu offers what the session has already created.
 *
 * Names no diagram type: kinds and connections are the served declaration's.
 */
import type { LayoutStep } from './layout/sessionLayout'
import type { CanvasCommand, PartCommand, PartEnd, SaveCommand } from '../ports/diagramWriteBodies'
import type { DiagramStructure } from './schemas/diagramStructure'
import type { StructureContent } from './structureOffers'
import { startingCount } from './structureOffers'
import { capitalised, kindWords } from './words'
import type { MenuFollow } from './canvasMenu'

export const isPartCommand = (command: SaveCommand): command is PartCommand => command.op.startsWith('diagram.')
export const isModelCommand = (command: SaveCommand): command is CanvasCommand => !isPartCommand(command)

/** How the change list names a node (by its name) and a kind (by the type's own label for it). */
export interface PartNames {
  readonly node: (node: string) => string
  readonly kind: (kind: string) => string
  /** A part inside a node (an attribute, a literal) by its name. */
  readonly part: (node: string, part: string) => string
}

const itemName = (item: Readonly<Record<string, unknown>> | string): string =>
  typeof item === 'string' ? item : typeof item['name'] === 'string' ? item['name'] : ''

/** One row of the change list's *Diagram content* group, in the type's own words. */
export const partCommandText = (command: PartCommand, names: PartNames): string => {
  const named = names.node
  switch (command.op) {
    case 'diagram.part.create': {
      const label = command.fields?.['label']
      return `Add ${names.kind(command.kind).toLowerCase()}${typeof label === 'string' && label ? ` “${label}”` : ''}`
    }
    case 'diagram.part.edit': return `Edit ${named(command.node)}`
    case 'diagram.part.remove': return `Delete ${named(command.node)}`
    case 'diagram.part.connect': return `Connect ${named(command.source)} to ${named(command.target)}`
    case 'diagram.part.disconnect': return 'Remove a connection'
    case 'diagram.part.move': return `Move ${named(command.node)}`
    case 'diagram.subpart.create': return `Add “${itemName(command.item)}” to ${named(command.node)}`
    case 'diagram.subpart.edit': return `Edit ${named(command.node)}.${names.part(command.node, command.part)}`
    case 'diagram.subpart.remove': return `Remove ${named(command.node)}.${names.part(command.node, command.part)}`
    case 'diagram.subpart.move': return `Move ${named(command.node)}.${names.part(command.node, command.part)}`
  }
}

/** The content *commands* make of *content*, as far as a create, a connect and a removal change it. */
export const proposedContent = (content: StructureContent, commands: readonly SaveCommand[]): StructureContent =>
  commands.filter(isPartCommand).reduce<StructureContent>((now, command) => {
    switch (command.op) {
      case 'diagram.part.create': return {
        nodes: [...now.nodes, { id: command.node, kind: command.kind, fields: command.fields ?? {} }],
        links: [...now.links, ...(command.ends ?? []).map((end) => linkOf(command.node, end))],
      }
      case 'diagram.part.connect': return { ...now, links: [...now.links, { ...command, id: command.link }] }
      case 'diagram.part.remove': return {
        nodes: now.nodes.filter((node) => node.id !== command.node),
        links: now.links.filter((link) => link.source !== command.node && link.target !== command.node),
      }
      case 'diagram.part.disconnect': return { ...now, links: now.links.filter((link) => link.id !== command.link) }
      case 'diagram.part.edit': case 'diagram.part.move': return now
      default: return now
    }
  }, content)

const linkOf = (node: string, end: PartEnd) => end.direction === 'in'
  ? { id: end.link, connection: end.connection, source: end.node, target: node }
  : { id: end.link, connection: end.connection, source: node, target: end.node }

/** A new id for a part this session creates: the caller's to mint (`diagram_part_wire.py`). */
export type MintId = (kind: string) => string

/** A create of `kind`, placed in `container` through every placement it may have there. */
export const createIn = (
  structure: DiagramStructure, kind: string, container: { readonly id: string; readonly kind: string } | null,
  mint: MintId,
): PartCommand => {
  const node = mint(kind)
  const ends = container === null ? [] : structure.facets.flatMap((facet) =>
    facet.facet === 'end-bound' && facet.kind === kind && facet.role === 'placement' && facet.direction === 'out'
      && facet.ends.includes(container.kind)
      ? [{ connection: facet.connection, node: container.id, link: `${node}-${facet.connection}` }] : [])
  return { op: 'diagram.part.create', node, kind, ...(ends.length ? { ends } : {}) }
}

/**
 * One entry of a canvas menu: the kind whose glyph it shows, what it says, and the commands choosing it proposes as
 * one undoable step — or, with `follow`, what it opens instead (a further menu, a chooser, a confirmation).
 * `key` is the key hint shown at its right; `danger` draws it red (a deletion).
 */
export interface AddEntry {
  readonly kind: string
  readonly label: string
  readonly commands: readonly PartCommand[]
  readonly key?: string
  readonly danger?: boolean
  readonly follow?: MenuFollow
  /** The node this entry creates that is named in place once it is drawn (SQ-2): the name typed joins its step. */
  readonly names?: string
  /**
   * What the step did, said once it is taken in a notice offering Undo ("Field status deleted."): a deletion where
   * nothing else changes is made at once and said this way rather than asked first (CC-B9).
   */
  readonly tells?: string
  /** What the change list calls the step, where its commands would read as several rows (a step moved along its
   * flow, AC-29). */
  readonly says?: string
  /** What the type's rules would warn of, were it chosen ("W049 · …"): the entry is dimmed, saying it (AC-17). */
  readonly warns?: string
  /** Where the step puts things, on a type laid out freely (DT-28): a card moved by its arrows. */
  readonly layout?: LayoutStep
}

/**
 * The entry that creates `kind` at its declared minimum ("Two lanes here"), or, with `then`, also a node of
 * `then` placed in the first of them ("… with an action in it") — the prerequisite and the thing asked for in
 * one step (owner 2026-11-27; plan §3.3).
 */
export const creationEntry = (
  structure: DiagramStructure, kind: string, have: number, mint: MintId, then: string | null = null,
): AddEntry => {
  const count = Math.max(1, startingCount(structure, kind) - have)
  const made = Array.from({ length: count }, () => createIn(structure, kind, null, mint))
  const first = made[0]
  const inside = then === null || first.op !== 'diagram.part.create' ? []
    : [createIn(structure, then, { id: first.node, kind }, mint)]
  const amount = count === 1 ? capitalised(kindWords(kind)) : `${capitalised(numberWord(count))} ${kindWords(kind)}s`
  return {
    kind: then ?? kind,
    label: `${amount} here${then === null ? '' : withThen(then, count)}`,
    commands: [...made, ...inside],
  }
}

const withThen = (then: string, count: number): string =>
  `, with ${article(then)} ${kindWords(then)} in ${count === 1 ? 'it' : 'the first'}`
const numberWord = (count: number): string => ['', 'one', 'two', 'three', 'four'][count] ?? String(count)
const article = (kind: string): string => (/^[aeiou]/i.test(kind) ? 'an' : 'a')

/**
 * A step with more commands joined to it (a name typed in place joins the create it names, SQ-2): an edit of a node
 * the step creates is folded into that create's fields — a field set to null leaves them — so the change list says
 * one thing; anything else follows the step's commands.
 */
export const joinedStep = (step: readonly PartCommand[], more: readonly PartCommand[]): readonly PartCommand[] =>
  more.reduce<readonly PartCommand[]>((now, command) => {
    const created = command.op === 'diagram.part.edit'
      ? now.findIndex((one) => one.op === 'diagram.part.create' && one.node === command.node) : -1
    const target = now[created]
    if (command.op !== 'diagram.part.edit' || target?.op !== 'diagram.part.create') return [...now, command]
    const fields = Object.fromEntries(Object.entries({ ...target.fields, ...command.fields })
      .filter(([, value]) => value !== null))
    return now.map((one, index) => (index === created ? { ...target, fields } : one))
  }, step)

/**
 * The commands a step is named by in the change list (CC-B13: a compound step is one line): where it creates or deletes
 * a part, those and its edits of parts that were there before — the connections it lets go or makes, the moves, and
 * the edits of what it made itself are its means, not rows of their own (an insert into a flow lets the flow go
 * first). A step that neither creates nor deletes is named by its other commands, a connection it lets go only where
 * it lets nothing else happen (a flow re-pointed is named by where it now goes).
 */
export const namedBy = (step: readonly PartCommand[]): readonly PartCommand[] => {
  const creates = step.flatMap((one) => (one.op === 'diagram.part.create' ? [one] : []))
  if (!creates.length && !step.some((one) => one.op === 'diagram.part.remove')) {
    const rest = step.filter((one) => one.op !== 'diagram.part.disconnect')
    return rest.length ? rest : step
  }
  const made = new Set(creates.flatMap((one) => [one.node, ...(one.ends ?? []).map((end) => end.link)]))
  return step.filter((one) => one.op === 'diagram.part.create' || one.op === 'diagram.part.remove'
    || (one.op === 'diagram.part.edit' && !made.has(one.node)) || one.op.startsWith('diagram.subpart.'))
}
