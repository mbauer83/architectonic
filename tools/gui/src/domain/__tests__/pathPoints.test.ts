/**
 * The points a PlantUML path passes through: each segment's end — never an arc's radii, rotation or flags, nor a
 * curve's control points, which put a package's rounded frame at the picture's origin when read as points.
 */
import { describe, expect, it } from 'vitest'
import { pathPoints } from '../canvasPicture'

describe('the points of a path', () => {
  it('reads a rounded frame by its corners, not by its arcs\' radii and flags', () => {
    expect(pathPoints('M190,6 L227.292,6 A3.75,3.75 0 0 1 229.792,8.5 L236.792,28.2969 Z')).toEqual([
      [190, 6], [227.292, 6], [229.792, 8.5], [236.792, 28.2969]])
  })

  it('reads a curve by where each segment ends, and a run of line points one by one', () => {
    expect(pathPoints('M347.5,187.23 C347.5,204.9 347.5,209.14 347.5,228.87 L1,2 3,4')).toEqual([
      [347.5, 187.23], [347.5, 228.87], [1, 2], [3, 4]])
  })
})
