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
  /** One end, named by its element: the role and the multiplicity stated there. */
  end: (name: string): string => `At ${name}`,
} as const

/** What a selected relation's line states, as the page's row and a portable file carry it; absent where none. */
export interface LineWords {
  readonly source_name: string
  readonly target_name: string
  readonly label?: string | null
  readonly src_role?: string | null
  readonly src_multiplicity?: string | null
  readonly tgt_role?: string | null
  readonly tgt_multiplicity?: string | null
}

const joined = (...words: readonly (string | null | undefined)[]): string =>
  words.flatMap((word) => (word?.trim() ? [word.trim()] : [])).join(' · ')

/**
 * What a selected relation's line states, as pairs of a heading and its words, for the page's sidebar and a
 * portable file's panel alike: its label, then each end's role and multiplicity. Only what is stated is listed.
 */
export const lineFacts = (relation: LineWords): readonly (readonly [string, string])[] => ([
  [RELATION_WORDS.stated, joined(relation.label)],
  [RELATION_WORDS.end(relation.source_name), joined(relation.src_role, relation.src_multiplicity)],
  [RELATION_WORDS.end(relation.target_name), joined(relation.tgt_role, relation.tgt_multiplicity)],
] as const).filter(([, words]) => words !== '')
