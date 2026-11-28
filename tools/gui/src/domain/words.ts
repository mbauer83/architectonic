/**
 * The product's words for its own identifiers, where no label is served for them: one place, so a kind reads the
 * same in a menu, a panel and the change list.
 */

/** A kind in the product's words: `object_node` reads "object node". */
export const kindWords = (kind: string): string => kind.replace(/[_-]+/g, ' ')

/** The text with its first letter in capitals. */
export const capitalised = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1)
