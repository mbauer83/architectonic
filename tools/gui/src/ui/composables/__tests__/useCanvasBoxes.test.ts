// A box the diagram states by an id is deleted as an intent the server compiles after the session's moves into
// and out of boxes: deleted by rewriting the groupings instead, a move the session kept would be replayed against
// a box that is no longer stated, and the picture refused. A box with no id yet is taken out of the groupings.

import { describe, expect, it } from 'vitest'
import { ref } from 'vue'
import { useCanvasBoxes } from '../useCanvasBoxes'
import type { DiagramEditing } from '../useDiagramEditing'
import type { AuthoredGrouping } from '../../../domain/authoredGrouping'

const DESK: AuthoredGrouping = { id: 'g-Desk01', label: 'Desk', 'entity-ids': [] }
const NEW: AuthoredGrouping = { label: 'Review', 'entity-ids': ['APP@1.a'] }
const box = (alias: string, label: string, key?: string) => ({
  alias, label, kind: 'authored-grouping', section: 'boxes', ...(key ? { key } : {}),
})

const editingOver = (groupings: readonly AuthoredGrouping[], regroupings: readonly unknown[] = []) => {
  const state = ref<Record<string, unknown>>({ groupings, regroupings })
  const editing = {
    session: {
      state,
      geometry: ref({ elements: [], boxes: [box('GRPE_g_Desk01', 'Desk', 'g-Desk01'), box('GRPA_1', 'Review')] }),
    },
    statedGroupings: () => groupings,
    switches: ref([]),
    restate: (change: (now: Record<string, unknown>) => Record<string, unknown> | null) => {
      const next = change(state.value)
      if (next) state.value = next
      return Promise.resolve(next !== null)
    },
  }
  return { state, boxes: useCanvasBoxes(editing as unknown as DiagramEditing) }
}

describe('deleting a box on the canvas', () => {
  it('is an intent after the moves the session kept, for a box stated by id', async () => {
    const out = { intent: 'unnest', keys: ['APP@2.b'] }
    const { state, boxes } = editingOver([DESK, NEW], [out])
    expect(await boxes.remove('GRPE_g_Desk01')).toBe(true)
    expect(state.value.regroupings).toEqual([out, { intent: 'delete_grouping', grouping: 'g-Desk01' }])
    expect(state.value.groupings).toEqual([DESK, NEW])
  })

  it('takes a box with no id yet out of the groupings', async () => {
    const { state, boxes } = editingOver([DESK, NEW])
    expect(await boxes.remove('GRPA_1')).toBe(true)
    expect(state.value.groupings).toEqual([DESK])
    expect(state.value.regroupings).toEqual([])
  })
})
