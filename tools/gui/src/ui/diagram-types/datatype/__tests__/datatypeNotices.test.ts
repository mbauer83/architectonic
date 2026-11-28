/**
 * DT-26: a field with no type is tagged amber beside its row until it is typed; a typed one is not.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import { datatypeNotices } from '../datatypeNotices'
import { CLASSIFIERS, diagram, session } from './datatypeSession'

const untyped = { ...CLASSIFIERS[0], attributes: [{ id: 'a1', name: 'artifact_id' },
  { id: 'a2', name: 'status', type: { kind: 'classifier', id: 'st' } }] }
const reading: PictureReading = {
  places: [{ node: 'art', kind: 'classifier', box: { x: 10, y: 20, width: 100, height: 60 } }],
  points: [0, 1, 2].map((index) => ({ id: `art:${index}`, x: 10, y: 40 + index * 15, container: 'art',
    at: { index }, heading: '' })),
}

describe('an untyped field (DT-26)', () => {
  it('is tagged amber beside its row, and a typed one is not', () => {
    const content = diagram({ classifier: [untyped, ...CLASSIFIERS.slice(1)] })

    expect(datatypeNotices(reading, session(content))).toEqual([
      { x: 114, y: 40, text: 'artifact_id untyped', tone: 'warn' },
    ])
  })

  it('is not said where every field is typed', () => {
    expect(datatypeNotices(reading, session(diagram()))).toEqual([])
  })
})
