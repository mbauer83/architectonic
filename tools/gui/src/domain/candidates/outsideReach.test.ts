import { describe, expect, it } from 'vitest'
import { outsideReachNote } from './outsideReach'

describe('outsideReachNote', () => {
  it('says nothing where the reader sees all of a candidate', () => {
    expect(outsideReachNote(0)).toBe('')
  })

  it('counts what is outside the reader\'s reach, one or more', () => {
    expect(outsideReachNote(1)).toBe('1 item outside your reach')
    expect(outsideReachNote(6)).toBe('6 items outside your reach')
  })
})
