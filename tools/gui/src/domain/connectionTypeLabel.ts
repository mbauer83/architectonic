import { CONNECTION_TYPE_WORDS } from './types.generated'

/**
 * How a relationship type is named to a reader: the words the ontology declares for it
 * (`ConnectionTypeInfo.words`, generated into `CONNECTION_TYPE_WORDS`) — `archimate-serving` → `serving`,
 * `dt-association` → `association`. Every surface that names a type in words uses this, and the backend's
 * advice reads the same table, so a list, a menu, an announcement and a verifier's sentence never call one
 * relation two things. A type the ontology does not declare reads as its id.
 */
export function connectionTypeLabel(connectionType: string): string {
  return CONNECTION_TYPE_WORDS[connectionType] ?? connectionType
}
