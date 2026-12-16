import { ENTITY_TYPE_WORDS } from './types.generated'

/**
 * How an element type is named to a reader in running text: the words the ontology declares for it
 * (`EntityTypeInfo.words`, generated into `ENTITY_TYPE_WORDS`) — `application-interface` → `application
 * interface`, `value-stream` → its declared label. One statement, so a reading of a diagram and a reading
 * of an element's advice never call one type two things. A type only a diagram declares is not in the
 * table, and reads as its id in words, as the ontology's own fallback (`element_type_words`) does.
 */
export function entityTypeLabel(entityType: string): string {
  return ENTITY_TYPE_WORDS[entityType] ?? entityType.replace(/-/g, ' ')
}
