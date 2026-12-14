/**
 * How a canvas in edit mode says it creates: which of the openers it answers, in one line of words that every
 * canvas spells the same way. A canvas declares what it answers; the words are only here.
 */

/** What a canvas answers with its create menu, beyond the right-click every editing canvas answers. */
export interface CreateWays {
  /** The keys that open the menu at the selection, in the order they are named. */
  readonly keys?: readonly string[]
  /** A "+" shows where the pointer rests near a place a part may go. */
  readonly plus?: boolean
  /** A double-click on the paper adds a part there. */
  readonly doubleClick?: boolean
  /** Parts can be dragged in from the Shapes panel. */
  readonly shapes?: boolean
}

/** The hint's words: how to add on this canvas, the right-click first. */
export const createHintText = (ways: CreateWays): string => [
  'To add: right-click',
  ways.doubleClick ? 'double-click the paper' : null,
  ways.keys?.length ? `${ways.keys.join(' or ')} at the selection` : null,
  ways.plus ? 'the + by the pointer' : null,
  ways.shapes ? 'drag from Shapes' : null,
].filter((part): part is string => part !== null).join(' · ')
