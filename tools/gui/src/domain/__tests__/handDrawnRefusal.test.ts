/**
 * The editor words a refusal over a hand-drawn picture from its code and constructs (B200 5.7): never from
 * the server's sentence, which names a request field.
 */
import { describe, expect, it } from 'vitest'
import { drawnByHandSentence } from '../handDrawnRefusal'

const details = {
  field: 'manual_layout',
  manual_layout: false,
  hand_drawn: {
    boxes: ['Card domain'], elements: ['Pending PCI review'],
    relations: [{ source: 'Clerk', target: 'Order API', type: 'serving' }], directions: ['left to right'],
  },
}

describe('a refusal over a picture drawn by hand', () => {
  it('names what a save would lose, and the two ways on', () => {
    expect(drawnByHandSentence(details)).toBe(
      'Not saved. This picture was drawn by hand, and saving would redraw it and lose the box “Card domain”, '
      + 'the element “Pending PCI review”, the serving relation Clerk → Order API and its left to right direction. '
      + 'Undo the change to keep the picture, or let the editor draw it with Draw automatically…',
    )
  })

  it('says a change that was only tried was not made', () => {
    const one = { ...details, hand_drawn: { ...details.hand_drawn, elements: [], relations: [], directions: [] } }
    expect(drawnByHandSentence(one, 'change')).toBe(
      'Not changed. This picture was drawn by hand, and the change would redraw it and lose the box “Card domain”. '
      + 'Keep the picture as it is, or let the editor draw it with Draw automatically…',
    )
  })

  it('says a marked diagram is marked, and lists nothing', () => {
    const marked = { ...details, manual_layout: true, hand_drawn: { boxes: [], elements: [], relations: [], directions: [] } }
    expect(drawnByHandSentence(marked)).toBe(
      'Not saved. This diagram is marked as drawn by hand, and saving would redraw it. '
      + 'Undo the change to keep the picture, or let the editor draw it with Draw automatically…',
    )
  })
})
