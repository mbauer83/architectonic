/**
 * Every surface of the editor reads a refusal over a hand-drawn picture in the editor's words (B200 5.7):
 * worded from the code and what the hand drew, never the server's sentence, which names a request field.
 */
import { describe, expect, it } from 'vitest'
import { drawnByHandSentence } from '../../domain/handDrawnRefusal'
import { formatRefusedChange, readErrorMessage } from './errors'

const details = {
  field: 'manual_layout',
  manual_layout: false,
  hand_drawn: { boxes: ['Card domain'], elements: [], relations: [], directions: [] },
}

const SERVER_TEXT = "Diagram 'ARC@1.a.view' has a picture drawn by hand: it draws what a generated picture would "
  + 'not: boxes "Card domain". Saving this replacement would replace that picture with a generated one. Edit the '
  + 'PlantUML body instead, or state manual_layout: false to give the hand-drawn picture up.'

const failed = new Error(JSON.stringify({
  detail: { code: 'drawn_by_hand', message: SERVER_TEXT, details, request_id: 'r' },
}))

describe('a drawn_by_hand refusal read from the error envelope', () => {
  it('is the editor\'s sentence for a save, naming no field and no syntax', () => {
    const shown = readErrorMessage(failed)
    expect(shown).toBe(drawnByHandSentence(details))
    expect(shown).not.toContain('manual_layout')
    expect(shown).not.toContain('PlantUML')
  })

  it('says of a change that was only tried that it was not made', () => {
    expect(formatRefusedChange(failed)).toBe(drawnByHandSentence(details, 'change'))
  })

  it('leaves any other failure as the server says it', () => {
    const other = new Error(JSON.stringify({ detail: { code: 'conflict', message: 'Changed since.', request_id: 'r' } }))
    expect(formatRefusedChange(other)).toBe('Changed since.')
  })
})
