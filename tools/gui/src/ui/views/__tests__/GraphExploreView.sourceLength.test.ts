import { expect, it } from 'vitest'
import source from '../GraphExploreView.vue?raw'

it('keeps the graph explorer view within 350 physical lines', () => {
  expect(source.trimEnd().split('\n').length).toBeLessThanOrEqual(350)
})
