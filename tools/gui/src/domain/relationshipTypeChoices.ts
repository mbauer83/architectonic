/**
 * What a relationship editor offers between two element types, read from the pair answer.
 *
 * The ontology answers three things about a relationship type between an ordered pair: it holds
 * directly, it is derived and a model may store it, or it is derived and a model may not — a diagram
 * may draw that one, the model holds the direct relationships it follows from. An editor offers the
 * first two, marks the second, and shows the third with its reason instead of leaving the author to
 * wonder why a type is missing. The classification is the server's (`derivation`); nothing here
 * decides what is derived.
 */
import { connectionTypeLabel } from './connectionTypeLabel'
import type { OntologyPair } from './schemas/diagram-types'

/** How many of a derived relationship's routes a reason names before it counts the rest: an editor
 * has room for one, and the refusal of a write names the others. */
const ROUTES_NAMED = 1

export interface RelationshipTypeChoice {
  readonly type: string
  readonly derived: boolean
  /** For a derived type, the direct relationships it follows from, as one phrase; empty otherwise. */
  readonly follows: string
}

export interface RelationshipTypeChoices {
  /** The types a model may store between the pair, direct first, in the pair's own order. */
  readonly offered: readonly RelationshipTypeChoice[]
  /** The derived types a model may not store between the pair, each with what it follows from. */
  readonly refused: readonly RelationshipTypeChoice[]
}

const followsOf = (routes: readonly string[]): string => {
  // A route reads `type relation type + …`; each word is named as every other surface names it.
  const named = routes.slice(0, ROUTES_NAMED).join('; or ').split(' ').map(connectionTypeLabel).join(' ')
  const more = routes.length - ROUTES_NAMED
  return more > 0 ? `${named}; or ${more} other ${more === 1 ? 'chain' : 'chains'}` : named
}

/** The choices between a pair; *admits* narrows them to the types an editor's section is about. */
export const relationshipTypeChoices = (
  pair: OntologyPair, admits: (type: string) => boolean = () => true,
): RelationshipTypeChoices => {
  const derived = new Map(pair.derivation.derived.map((entry) => [entry.connection_type, entry]))
  const choice = (type: string): RelationshipTypeChoice => {
    const entry = derived.get(type)
    return { type, derived: entry !== undefined, follows: followsOf(entry?.routes ?? []) }
  }
  return {
    offered: pair.connection_types.filter(admits).map(choice),
    refused: pair.derivation.derived
      .filter((entry) => !entry.storable && admits(entry.connection_type))
      .map((entry) => choice(entry.connection_type)),
  }
}

/** Why a derived type is not offered, as an editor says it. */
export const refusalReason = (choice: RelationshipTypeChoice): string =>
  choice.follows
    ? `Derived, and not stored in the model: it follows from ${choice.follows}. `
      + 'Model those; a diagram may draw this one.'
    : 'Derived, and not stored in the model. A diagram may draw it.'
