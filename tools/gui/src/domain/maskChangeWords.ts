import type { MaskChange } from './schemas/accessAdministration'
import { kindName } from './accessGrid'

/**
 * A preview's cells in a few phrases per person: the kinds of artifact they gain or lose, grouped by
 * place and by what they may do with them — "read and write Entities, Diagrams in ENG".
 */

export interface SubjectChange {
  readonly subject: string
  readonly phrases: readonly string[]
}

const verbs = (actions: ReadonlySet<string>): string =>
  actions.has('read') && actions.has('write') ? 'read and write' : [...actions].join(' and ')

export const maskChangeWords = (changes: readonly MaskChange[]): readonly SubjectChange[] => {
  const bySubject = new Map<string, Map<string, Map<string, Set<string>>>>()
  for (const change of changes) {
    const places = bySubject.get(change.subject) ?? new Map<string, Map<string, Set<string>>>()
    const place = change.space ?? change.repository
    const kinds = places.get(place) ?? new Map<string, Set<string>>()
    kinds.set(change.kind, (kinds.get(change.kind) ?? new Set<string>()).add(change.action))
    places.set(place, kinds)
    bySubject.set(change.subject, places)
  }
  return [...bySubject.entries()].map(([subject, places]) => ({
    subject,
    phrases: [...places.entries()].flatMap(([place, kinds]) => {
      const byVerb = new Map<string, string[]>()
      for (const [kind, actions] of kinds) {
        byVerb.set(verbs(actions), [...(byVerb.get(verbs(actions)) ?? []), kindName(kind)])
      }
      return [...byVerb.entries()].map(([verb, names]) => `${verb} ${names.join(', ')} in ${place}`)
    }),
  }))
}
