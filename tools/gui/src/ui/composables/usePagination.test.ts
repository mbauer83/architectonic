import { describe, expect, it } from 'vitest'
import { computed } from 'vue'

import { usePagination } from './usePagination'

describe('usePagination over a cursor', () => {
  it('goes forward by the cursor a page offers and back to the cursor it came from', () => {
    const paging = usePagination(computed(() => 120), 50)
    expect(paging.cursor.value).toBeUndefined()

    paging.arrived('after-50')
    expect(paging.hasNext.value).toBe(true)
    paging.goNext()
    expect(paging.cursor.value).toBe('after-50')
    expect(paging.currentPage.value).toBe(1)

    paging.arrived('after-100')
    paging.goNext()
    paging.arrived(undefined)
    expect(paging.hasNext.value).toBe(false)
    expect(paging.pageCount.value).toBe(3)

    paging.goPrev()
    expect(paging.cursor.value).toBe('after-50')
    paging.reset()
    expect([paging.cursor.value, paging.currentPage.value, paging.hasPrev.value]).toEqual([undefined, 0, false])
  })

  it('treats a null cursor, as a page that does not omit nulls answers it, as the last page', () => {
    const paging = usePagination(computed(() => 3), 50)
    paging.arrived(null)
    expect(paging.hasNext.value).toBe(false)
  })
})
