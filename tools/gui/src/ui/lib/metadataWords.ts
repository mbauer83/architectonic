/**
 * How a diagram's own item's declared metadata reads (`EditableMetadataField`): each field by its name in words,
 * each value as its control says — tags as a list, a flag as yes or nothing, anything else as text. One place, for
 * the diagram page's sidebar and a portable file's reader alike.
 */

/** A field's name as a label: `internal_consistency_criteria` reads "Internal consistency criteria". */
export const metadataLabel = (field: string): string =>
  field.charAt(0).toUpperCase() + field.slice(1).replace(/_/g, ' ')

const asText = (value: unknown): string => {
  if (typeof value === 'string') return value
  return typeof value === 'number' || typeof value === 'boolean' ? String(value) : ''
}

/** The tags a value holds: its strings, where it is a list. */
const metadataTags = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []

/** *value* as a field of *control* shows it; empty where it shows nothing. */
export const metadataValue = (control: string, value: unknown): string => {
  if (control === 'tags') return metadataTags(value).join(', ')
  if (control === 'boolean') return value === true ? 'yes' : ''
  return asText(value)
}
