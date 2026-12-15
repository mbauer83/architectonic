/**
 * How an element type is named to a reader in running text: its type id in words,
 * `application-interface` → `application interface`. The id is what the ontology declares and what a
 * badge shows; a sentence reads the words. One statement, so a reading of a diagram and a reading of an
 * element's advice never call one type two things.
 */
export function entityTypeLabel(entityType: string): string {
  return entityType.replace(/-/g, ' ')
}
