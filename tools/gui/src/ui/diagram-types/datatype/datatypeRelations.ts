/**
 * Drawing a relation between two cards (DT-12, DT-13, CC-K6): the chooser titled by the pair, each choice a sentence
 * read from where the drag started, with its kind and which way it reads; the permitted ones first, the refused ones
 * collapsed at the bottom with why (OD-chooser, `connectRefusal`). A chosen association, aggregation or composition
 * is drawn with default multiplicities, which the author edits on its ends.
 */
import type { Chooser, ChooserOption } from '../../../domain/canvasMenu'
import { connectRefusal } from '../../../domain/connectOffers'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasSession } from '../../lib/structureCanvases'
import { CLASSIFIER, RELATIONS, classifiersOf, nameOf } from './datatypeContent'

type Relation = typeof RELATIONS[number]

interface Reading { readonly says: string; readonly kind: string; readonly way: string | null; readonly key: string }

const READINGS: Readonly<Record<Relation, Reading>> = {
  'dt-association': { says: 'is associated with', kind: 'association', way: null, key: 'A' },
  'dt-aggregation': { says: 'aggregates', kind: 'aggregation', way: 'whole → part', key: 'G' },
  'dt-composition': { says: 'is composed of', kind: 'composition', way: 'whole → part', key: 'O' },
  'dt-generalization': { says: 'specializes', kind: 'generalization', way: 'child → parent', key: 'S' },
  'dt-realization': { says: 'realizes', kind: 'realization', way: 'implementation → interface', key: 'R' },
  'dt-dependency': { says: 'depends on', kind: 'dependency', way: 'user → used', key: 'D' },
}

/** The ends a new whole–part or plain association starts with (DT-13): one whole, any number of parts. */
const DEFAULT_ENDS: Partial<Readonly<Record<Relation, Readonly<Record<string, string>>>>> = {
  'dt-association': { src_multiplicity: '1', tgt_multiplicity: '0..*' },
  'dt-aggregation': { src_multiplicity: '1', tgt_multiplicity: '0..*' },
  'dt-composition': { src_multiplicity: '1', tgt_multiplicity: '0..*' },
}

/** The words a relation is called by on this canvas ("composition"). */
export const relationWord = (connection: string): string => {
  const known = RELATIONS.find((one) => one === connection)
  return known ? READINGS[known].kind : connection.replace(/^dt-/, '').replace(/-/g, ' ')
}

const declared = (session: CanvasSession): readonly Relation[] =>
  RELATIONS.filter((one) => session.structure.connection_types.includes(one))

/** The chooser for a relation drawn from `source` to `target`. */
export const relationChooser = (session: CanvasSession, source: StructureNode, target: StructureNode): Chooser => ({
  title: `${nameOf(source)} → ${nameOf(target)}`,
  options: declared(session).map((connection): ChooserOption => {
    const reading = READINGS[connection]
    return {
      label: `${nameOf(source)} ${reading.says} ${nameOf(target)} · ${reading.kind}${reading.way ? ` · ${reading.way}`
        : ''}`,
      key: reading.key, advice: null, preselected: false,
      refused: connectRefusal(session.content, session.structure, connection, source, target, nameOf),
      commands: [{ op: 'diagram.part.connect', link: session.mint(connection), connection, source: source.id,
        target: target.id, ...(DEFAULT_ENDS[connection] ? { fields: DEFAULT_ENDS[connection] } : {}) }],
    }
  }),
})

/** "Connect Artifact to…" (CC-K6, `C`): the other cards, each opening the chooser for that pair. */
export const connectEntry = (session: CanvasSession, source: StructureNode): AddEntry | null => {
  const targets = classifiersOf(session.content).filter((one) => one.id !== source.id)
  return targets.length === 0 ? null : {
    kind: CLASSIFIER, label: `Connect ${nameOf(source)} to…`, key: 'C', commands: [],
    follow: { menu: { heading: `${nameOf(source)} to…`, entries: targets.map((target) => ({
      kind: CLASSIFIER, label: nameOf(target), commands: [],
      follow: { chooser: relationChooser(session, source, target) },
    })) } },
  }
}
