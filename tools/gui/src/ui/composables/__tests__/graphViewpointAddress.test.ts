import { Effect } from 'effect'
import { createApp, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { expect, it } from 'vitest'
import type { ViewpointSummary } from '../../../domain'
import { useGraphViewpointExploration } from '../useGraphViewpointExploration'

const viewpoint: ViewpointSummary = {
  slug: 'new', name: 'New', version: 1, description: '', purpose: [], content: [], scope: {}, intended_for: [],
}

it('keeps graph controls and other query values when switching and clearing a viewpoint', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/explore', component: { render: () => null } }],
  })
  const graphQuery = { neighbours: '1', hide: ['domain:business', 'domain:strategy'], shared: null }
  await router.push({
    path: '/explore',
    query: { ...graphQuery, viewpoint: 'old', 'param.old': 'value', vpv: '1', vpd: 'old', gen: '2' },
  })
  const app = createApp({ render: () => null }).use(router)
  // The address test only exercises the execution calls, whose results are immaterial here.
  const svc = {
    listViewpointDefinitions: () => Effect.succeed([]),
    executeViewpoint: () => Effect.die('no fixture result'),
    executeViewpointProjection: () => Effect.die('no fixture projection'),
  }
  const exploration = app.runWithContext(() => useGraphViewpointExploration(svc, ref(undefined),
    { clearGraph: () => {}, populate: () => {}, loadRoot: () => {} },
  ))

  const select = (choice: ViewpointSummary | null) => new Promise<void>((resolve) => {
    const stop = router.afterEach(() => {
      stop()
      resolve()
    })
    exploration.onSelectViewpoint(choice)
  })

  await select(viewpoint)
  expect(router.currentRoute.value.query).toEqual({ ...graphQuery, viewpoint: 'new' })

  await select(null)
  expect(router.currentRoute.value.query).toEqual(graphQuery)
})
