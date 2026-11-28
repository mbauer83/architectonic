// @vitest-environment jsdom
/**
 * The structure canvas's edit bar shows the layout controls by arrangement (CC-L3): on a type laid out freely
 * (data-type) the state — *Automatic layout*, or *Arranged by hand · Return to automatic* — and *Check layout* with
 * its count; on a type whose order is its layout, nothing about layout at all.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { computed, createApp, h, nextTick, ref } from 'vue'
import { arrangementPolicy } from '../../../domain/arrangementPolicy'
import type { StructureEditing } from '../../composables/useStructureEditing'
import type { EditSessionExits } from '../../composables/useEditSessionExits'
import CanvasStructureBar from '../CanvasStructureBar.vue'

const host = document.createElement('div')
let unmount = () => {}
afterEach(() => unmount())

const mounted = (kind: 'free' | 'ordinal', byHand = false) => {
  const checking = ref(false)
  const automatic = vi.fn()
  const session = {
    policy: computed(() => arrangementPolicy(kind === 'free' ? { arrangement: 'free' }
      : { arrangement: 'ordinal', axes: { x: 'lifeline', y: 'message' } })),
    arrangedByHand: computed(() => byHand), automatic, checking,
    toggleCheck: () => { checking.value = !checking.value },
    breaches: computed(() => [{ defect: 'two shapes drawn over each other', nodes: ['a', 'b'] }]),
    changes: computed(() => []), canUndo: computed(() => false), canRedo: computed(() => false),
    undoStep: computed(() => null), redoStep: computed(() => null), saving: ref(false), drawing: ref(false),
    hold: computed(() => null), undo: () => {}, redo: () => {},
  } as unknown as StructureEditing
  const exits = { leaving: ref(false), discarding: ref(false) } as unknown as EditSessionExits
  const app = createApp({ render: () => h(CanvasStructureBar, { session, exits, opening: null, panelOpen: false }) })
  app.mount(host)
  unmount = () => app.unmount()
  return { automatic }
}

const shown = (testid: string) => host.querySelector(`[data-testid="${testid}"]`)

describe('the layout controls of a structure canvas', () => {
  it('show the state and Check layout where the arrangement is free', () => {
    mounted('free')
    expect(shown('layout-state')?.textContent?.trim()).toBe('Automatic layout')
    expect(shown('edit-check-layout')).not.toBeNull()
  })

  it('offer Return to automatic once arranged by hand', () => {
    const { automatic } = mounted('free', true)
    expect(shown('layout-state')?.textContent).toContain('Arranged by hand')

    ;(shown('return-to-automatic') as HTMLButtonElement).click()

    expect(automatic).toHaveBeenCalledOnce()
  })

  it('count the breaches once Check layout is on', async () => {
    mounted('free')
    ;(shown('edit-check-layout') as HTMLButtonElement).click()
    await nextTick()

    expect(shown('edit-check-count')?.textContent).toBe('1')
    expect(shown('edit-check-layout')?.getAttribute('title')).toBe('two shapes drawn over each other')
  })

  it('are absent where order is the layout', () => {
    mounted('ordinal')
    expect(shown('layout-state')).toBeNull()
    expect(shown('edit-check-layout')).toBeNull()
  })
})
