// Traffic-Light Protocol (TLP) presentation — colour by value, never a single red.
// Shared by every assurance surface that shows a TLP tag (browse list, node detail,
// architecture lens) so the tag's colour always matches its classification.

/** The TLP 2.0 levels, least sensitive first: what a level is chosen from. */
export const TLP_LEVELS = ['TLP:CLEAR', 'TLP:GREEN', 'TLP:AMBER', 'TLP:AMBER+STRICT', 'TLP:RED'] as const

export type TlpLevel = (typeof TLP_LEVELS)[number] | 'TLP:WHITE'

/** A level by its TLP 2.0 name: TLP:WHITE, the 1.0 name still found in stored content, is TLP:CLEAR. */
export const canonicalTlp = (tlp: string): string => (tlp.trim().toUpperCase() === 'TLP:WHITE' ? 'TLP:CLEAR' : tlp)

/** `fields` with its level by its TLP 2.0 name, for a form that offers only those names. */
export const withCanonicalTlp = <T extends { tlp?: string }>(fields: T | undefined): T | undefined =>
  fields?.tlp ? { ...fields, tlp: canonicalTlp(fields.tlp) } : fields

/** Where a level stands in the order, least sensitive first; -1 for a name that is not a level. */
export const tlpRank = (tlp: string): number =>
  (TLP_LEVELS as readonly string[]).indexOf(canonicalTlp(tlp).trim().toUpperCase())

/** Whether content at `tlp` is unrestricted, so a tag for it says nothing worth showing. */
export const isUnrestricted = (tlp: string | null | undefined): boolean =>
  tlp == null || canonicalTlp(tlp) === 'TLP:CLEAR'

/** Text colour for a TLP tag, keyed on the classification value. */
export function tlpColor(tlp: string | null | undefined): string {
  switch ((tlp ?? '').toUpperCase()) {
    case 'TLP:RED':
      return '#dc2626' // red
    case 'TLP:AMBER':
    case 'TLP:AMBER+STRICT':
      return '#b45309' // amber
    case 'TLP:GREEN':
      return '#15803d' // green
    case 'TLP:WHITE':
    case 'TLP:CLEAR':
      return '#475569' // neutral grey (unrestricted)
    default:
      return '#475569'
  }
}
