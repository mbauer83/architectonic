import { describe, expect, it } from 'vitest'
import { createHintText } from './canvasCreateHint'

describe('the create hint of a canvas', () => {
  it('names the right-click alone where a canvas answers nothing else', () => {
    expect(createHintText({})).toBe('To add: right-click')
  })

  it('names every opener a canvas answers, the right-click first', () => {
    expect(createHintText({ keys: ['N', 'Shift+F10'], plus: true, doubleClick: true, shapes: true }))
      .toBe('To add: right-click · double-click the paper · N or Shift+F10 at the selection · the + by the pointer'
        + ' · drag from Shapes')
  })
})
