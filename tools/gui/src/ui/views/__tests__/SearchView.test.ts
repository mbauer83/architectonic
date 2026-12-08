// @vitest-environment jsdom

import { Effect } from 'effect'
import { expect, it, vi } from 'vitest'
import { createApp } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { SearchResult } from '../../../domain'
import { modelServiceKey } from '../../keys'
import { ROUTE_TEMPLATES, candidateDetailRoute } from '../../router/artifactRoutes'
import SearchView from '../SearchView.vue'

it('renders a candidate architecture hit as a link to its page', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/search', component: SearchView }, {
      path: ROUTE_TEMPLATES.candidateDetail, component: { template: '<div />' },
    }],
  })
  await router.push('/search?q=queue')
  const id = 'CAND@1.ab.queue'
  const search = () => Effect.succeed<SearchResult>({
    query: 'queue', total: 1, next_cursor: null, items: [{
      record_type: 'candidate-architecture', artifact_id: id, name: 'Revise the queue',
      description: 'Queue the request.', artifact_type: '', status: 'draft', score: 1,
      last_updated: null, baseline_standing: { kind: 'enterprise-baseline' },
    }],
  })
  const view = document.createElement('div')
  const app = createApp(SearchView).use(router)
  app.provide<{ search: typeof search }>(modelServiceKey, { search })
  app.mount(view)

  try {
    await vi.waitFor(() => expect(view.querySelector('.result-name')?.textContent?.trim()).toBe('Revise the queue'))
    expect(view.querySelector('a.result-name')?.getAttribute('href')).toBe(candidateDetailRoute(id))
    expect(view.querySelector('.kind-chip')?.textContent).toBe('candidate architecture')
  } finally {
    app.unmount()
  }
})
