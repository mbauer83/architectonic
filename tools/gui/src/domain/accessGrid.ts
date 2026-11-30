import type { MaskCell } from './schemas/access'

/**
 * The scope mask as a grid a person reads: one row per place — the engagement outside any space, each
 * of its spaces, the enterprise baseline — and one column per kind of artifact, each cell saying whether
 * the place's content of that kind is read, written, or neither.
 */

/** The enterprise repository's name as a mask cell names it (`policy_model.ENTERPRISE`). */
export const ENTERPRISE_REPOSITORY = 'enterprise'

export interface GridPlace {
  readonly key: string
  readonly repository: string
  readonly space: string | null
}

export interface AccessGrid {
  readonly places: readonly GridPlace[]
  readonly kinds: readonly string[]
  readonly at: (place: GridPlace, kind: string) => MaskCell | undefined
}

const placeKey = (repository: string, space: string | null): string => `${repository}|${space ?? ''}`

/** The engagement as a whole first, then its spaces by name, then the enterprise baseline. */
const placeOrder = (place: GridPlace): [number, string] => {
  if (place.repository === ENTERPRISE_REPOSITORY) return [2, '']
  return place.space === null ? [0, ''] : [1, place.space]
}

/** The kinds in the order the application's navigation names them; any other after them. */
const KIND_ORDER: readonly string[] = [
  'entity', 'connection', 'diagram', 'document', 'candidate-architecture', 'scratchpad', 'icon',
]
const kindRank = (kind: string): number => {
  const rank = KIND_ORDER.indexOf(kind)
  return rank === -1 ? KIND_ORDER.length : rank
}

export const accessGrid = (cells: readonly MaskCell[]): AccessGrid => {
  const kindLevel = cells.filter((cell) => cell.type === '')
  const byPlace = new Map<string, GridPlace>()
  const byCell = new Map<string, MaskCell>()
  const kinds: string[] = []
  for (const cell of kindLevel) {
    const key = placeKey(cell.repository, cell.space)
    if (!byPlace.has(key)) byPlace.set(key, { key, repository: cell.repository, space: cell.space })
    if (!kinds.includes(cell.kind)) kinds.push(cell.kind)
    byCell.set(`${key}|${cell.kind}`, cell)
  }
  kinds.sort((a, b) => kindRank(a) - kindRank(b) || a.localeCompare(b))
  const places = [...byPlace.values()].sort((a, b) => {
    const [rankA, nameA] = placeOrder(a)
    const [rankB, nameB] = placeOrder(b)
    return rankA - rankB || nameA.localeCompare(nameB)
  })
  return { places, kinds, at: (place, kind) => byCell.get(`${place.key}|${kind}`) }
}

const KIND_NAMES: Readonly<Record<string, string>> = {
  entity: 'Entities', connection: 'Connections', diagram: 'Diagrams', document: 'Documents',
  icon: 'Icons', 'candidate-architecture': 'Candidate architectures', scratchpad: 'Scratchpads',
}

/** A kind of artifact as a column heading: `diagram` is *Diagrams*. */
export const kindName = (kind: string): string => KIND_NAMES[kind] ?? kind

/** A place as a row heading. */
export const placeName = (place: GridPlace): string => {
  if (place.repository === ENTERPRISE_REPOSITORY) return 'Enterprise baseline'
  return place.space === null ? `${place.repository}, not in a space` : `Space: ${place.space}`
}

/** What a cell allows, in words: "read · write", "read", or nothing. */
export const cellWords = (cell: MaskCell | undefined): string => {
  if (cell === undefined || !cell.read) return '—'
  return cell.write ? 'read · write' : 'read'
}

/** Kinds of artifact in the order the grid shows them. */
export const orderedKinds = (kinds: Iterable<string>): string[] =>
  [...new Set(kinds)].sort((a, b) => kindRank(a) - kindRank(b) || a.localeCompare(b))

/** Why an action is refused, as the explanation names it (`application/access/explanation.py`), in words. */
const REFUSALS: Readonly<Record<string, string>> = {
  not_permitted: 'No role here gives it.',
  policy_error: 'A policy failed to evaluate, and a failure refuses.',
  token_scope: 'It is beyond what the token may do.',
}
export const refusalWords = (reason: string | null): string =>
  reason === null ? 'No role here gives it.' : (REFUSALS[reason] ?? reason.replaceAll('_', ' '))
