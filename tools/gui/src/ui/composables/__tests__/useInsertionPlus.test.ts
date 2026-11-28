/**
 * The hover "+" (Q33-A, CC-B5): one at a time on hover, the nearest within reach; every one during a drag.
 */
import { describe, expect, it } from 'vitest'
import { ref } from 'vue'
import type { InsertionPoint } from '../../../domain/canvasPicture'
import { useInsertionPlus } from '../useInsertionPlus'

const point = (id: string, x: number, y: number): InsertionPoint =>
  ({ id, x, y, container: null, at: { index: 0 }, heading: id })
const POINTS = [point('a', 0, 0), point('b', 0, 40), point('c', 100, 0)]

describe('the hover "+"', () => {
  it('shows only the point nearest the pointer, and none out of reach', () => {
    const dragging = ref(false)
    const plus = useInsertionPlus(() => POINTS, () => (dragging.value ? () => true : null))

    plus.track(2, 30)
    expect(plus.shown.value.map((one) => one.id)).toEqual(['b'])
    plus.track(50, 80)
    expect(plus.shown.value).toEqual([])

    dragging.value = true
    expect(plus.shown.value.map((one) => one.id)).toEqual(['a', 'b', 'c'])
  })

  it('shows the point the keyboard focus reached beside the hovered one, and not during a drag (AC-10)', () => {
    const dragging = ref(false)
    const focus = ref<string | null>('c')
    const plus = useInsertionPlus(() => POINTS, () => (dragging.value ? (one) => one.id === 'a' : null),
      () => focus.value)

    plus.track(2, 30)
    expect(plus.shown.value.map((one) => one.id)).toEqual(['b', 'c'])
    expect(plus.reached.value?.id).toBe('c')
    focus.value = 'b'
    expect(plus.shown.value.map((one) => one.id)).toEqual(['b'])
    dragging.value = true
    expect(plus.shown.value.map((one) => one.id)).toEqual(['a'])
  })

  it('drops on the nearest point within the drop reach', () => {
    const plus = useInsertionPlus(() => POINTS, () => () => true)

    expect(plus.dropAt(90, 10)?.id).toBe('c')
    expect(plus.dropAt(300, 300)).toBeNull()
  })

  it('shows during a drag only the points that take the dragged kind, and drops only there', () => {
    const plus = useInsertionPlus(() => POINTS, () => (point) => point.id !== 'c')

    expect(plus.shown.value.map((one) => one.id)).toEqual(['a', 'b'])
    expect(plus.dropAt(90, 10)).toBeNull()
  })
})
