/**
 * A write refused over a picture drawn by hand, in the editor's own words (B200 5.7).
 *
 * The server's sentence is written for a caller that states the request: it names a field and a syntax a
 * reader of the editor cannot act on. The editor words the refusal from its code and from what the hand
 * drew, and names the two ways on it offers: keep the picture, or let the editor draw it.
 */
import type { DrawnByHandDetails } from './schemas/errorDetails'

/** What was tried: a save of the session, or one change to it that the editor draws before it is saved. */
export type RefusedAttempt = 'save' | 'change'

const listed = (items: readonly string[]): string =>
  items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`

/** Each thing only the hand-drawn picture has, as a sentence names it. */
export const handDrawnPhrases = (drawn: DrawnByHandDetails['hand_drawn']): string[] => [
  ...drawn.boxes.map((box) => `the box “${box}”`),
  ...drawn.elements.map((element) => `the element “${element}”`),
  ...drawn.relations.map((relation) =>
    `the ${relation.type ? `${relation.type} ` : ''}relation ${relation.source} → ${relation.target}`),
  ...drawn.directions.map((direction) => `its ${direction} direction`),
]

const WORDS: Readonly<Record<RefusedAttempt, { not: string; doing: string; keep: string }>> = {
  save: { not: 'Not saved', doing: 'saving', keep: 'Undo the change to keep the picture' },
  change: { not: 'Not changed', doing: 'the change', keep: 'Keep the picture as it is' },
}

export const drawnByHandSentence = (details: DrawnByHandDetails, attempt: RefusedAttempt = 'save'): string => {
  const { not, doing, keep } = WORDS[attempt]
  const lost = handDrawnPhrases(details.hand_drawn)
  const why = details.manual_layout || lost.length === 0
    ? `This diagram is marked as drawn by hand, and ${doing} would redraw it`
    : `This picture was drawn by hand, and ${doing} would redraw it and lose ${listed(lost)}`
  return `${not}. ${why}. ${keep}, or let the editor draw it with Draw automatically…`
}
