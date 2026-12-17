/**
 * The words a diagram's reading and its window are offered in: the reach, the flow, the lists of what a selection
 * reaches, and the zoom cluster.
 *
 * Said once, for the diagram page's controls (`ReadingReachControl`, `ReadingFlowToggle`, `DiagramReaderPanel`,
 * `DiagramViewportControls`) and for a portable file's reader, which draws the same controls without Vue. The file
 * had its own words for each — "Leads here", "Show flow", a bare step count — so a reader moving between the two
 * met one reading under two vocabularies.
 */
import type { ReachSteps } from '../../domain/diagramReading'

/** The reach's two ways, by the key a `Reach` holds each under, with the word each is offered as. */
export const REACH_WAYS = [['incoming', 'Incoming'], ['outgoing', 'Outgoing']] as const

/** How a number of steps is offered. */
export const stepsWord = (steps: ReachSteps): string =>
  (steps === 'all' ? 'all' : steps === 0 ? 'none' : steps === 1 ? '1 step' : `${steps} steps`)

/** The flow toggle: what its row is called, what it says off and on, and what it does. */
export const FLOW_WORDS = {
  label: 'Flow',
  off: '▶ Animate',
  on: '■ Animating',
  title: 'Animate the direction of flow along the reading; stays on until switched off',
} as const

/** The list of what a selection reaches along what the picture draws. */
export const DRAWN_HERE = 'Drawn here'

/** The Reading panel's heading. */
export const READING_TITLE = 'Reading'

/** What a reading is of: the one element by name, several by their number. */
export const readingSubject = (names: readonly string[]): string =>
  names.length === 1 ? names[0] ?? '' : `${names.length} elements`

/** The heading over what a selected diagram element says it corresponds to in the model. */
export const MODEL_CORRESPONDENCE = 'Model correspondence'

/** What the list says when the reach finds nothing either way. */
export const NOTHING_REACHED = 'Nothing within this reach.'

/** How many a selection reaches each way, as the list's heading counts them. */
export const reachedCount = (incoming: number, outgoing: number): string =>
  `${incoming} incoming · ${outgoing} outgoing`

/** The zoom cluster's buttons: the glyph each shows, and the name and tooltip it is given. */
export const ZOOM_WORDS = {
  out: { glyph: '−', label: 'Zoom out', title: 'Zoom out (−)' },
  in: { glyph: '+', label: 'Zoom in', title: (keys: string) => `Zoom in (${keys})` },
  fit: { glyph: '⊙', label: 'Fit the diagram', title: 'Fit the diagram (0)' },
  group: 'Zoom',
} as const

/** What a diagram's window answers to in view mode, as its hint names it; the page adds what it alone offers. */
export const VIEW_HINT = 'Scroll to zoom · Drag to pan · Click entity to inspect · 0 fits'

/** How a selected relation is read, on the page's sidebar and in a portable file: its ends, and its label. */
export const RELATION_WORDS = {
  ends: (source: string, target: string): string => `${source} → ${target}`,
  label: 'Diagram label',
  /** The words a relation the diagram holds writes on its own line. */
  stated: 'Label',
  /** What a held relation says of itself: a data-type relation's note, under the name every surface gives it. */
  description: 'Description',
  /** One end, named by its element: the role and the multiplicity stated there. */
  end: (name: string): string => `At ${name}`,
  navigability: 'Navigability',
  /** A relation navigable one way only, towards the end named. */
  oneWay: (name: string): string => `Navigable towards ${name} only`,
  qualifiers: 'Qualifiers',
  /** The qualifiers at one end, by name: "Qualified at Bank by account number". */
  qualified: (name: string, by: readonly string[]): string => `Qualified at ${name} by ${by.join(', ')}`,
} as const

/** One qualifier at a relation's end, as the page's row and a portable file carry it. */
export interface QualifierWords {
  readonly name: string
  readonly type: string
}

/** What a selected relation's line states, as the page's row and a portable file carry it; absent where none. */
export interface LineWords {
  readonly source_name: string
  readonly target_name: string
  readonly label?: string | null
  readonly src_role?: string | null
  readonly src_multiplicity?: string | null
  readonly tgt_role?: string | null
  readonly tgt_multiplicity?: string | null
  readonly note?: string | null
  readonly src_navigable?: boolean | null
  readonly tgt_navigable?: boolean | null
  readonly src_qualifiers?: readonly QualifierWords[] | null
  readonly tgt_qualifiers?: readonly QualifierWords[] | null
}

const joined = (...words: readonly (string | null | undefined)[]): string =>
  words.flatMap((word) => (word?.trim() ? [word.trim()] : [])).join(' · ')

/** Navigability where it says something: one way only. Navigable both ways, or neither stated, is the default. */
const navigability = (relation: LineWords): string =>
  relation.tgt_navigable && !relation.src_navigable ? RELATION_WORDS.oneWay(relation.target_name)
    : relation.src_navigable && !relation.tgt_navigable ? RELATION_WORDS.oneWay(relation.source_name)
      : ''

const qualifiedAt = (name: string, qualifiers: readonly QualifierWords[] | null | undefined): string[] => {
  const by = (qualifiers ?? []).flatMap((qualifier) => [qualifier.name.trim() || qualifier.type.trim()])
    .filter((word) => word !== '')
  return by.length > 0 ? [RELATION_WORDS.qualified(name, by)] : []
}

/**
 * What a selected relation's line states, as pairs of a heading and its words, for the page's sidebar and a
 * portable file's panel alike: its description, its label, each end's role and multiplicity, then — for a data-type
 * relation — its navigability where it is one way and its qualifiers where it has any. Only what is stated is listed.
 */
export const lineFacts = (relation: LineWords): readonly (readonly [string, string])[] => ([
  [RELATION_WORDS.description, joined(relation.note)],
  [RELATION_WORDS.stated, joined(relation.label)],
  [RELATION_WORDS.end(relation.source_name), joined(relation.src_role, relation.src_multiplicity)],
  [RELATION_WORDS.end(relation.target_name), joined(relation.tgt_role, relation.tgt_multiplicity)],
  [RELATION_WORDS.navigability, navigability(relation)],
  [RELATION_WORDS.qualifiers, [
    ...qualifiedAt(relation.source_name, relation.src_qualifiers),
    ...qualifiedAt(relation.target_name, relation.tgt_qualifiers),
  ].join('; ')],
] as const).filter(([, words]) => words !== '')
