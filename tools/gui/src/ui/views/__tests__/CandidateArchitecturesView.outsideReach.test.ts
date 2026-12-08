// @vitest-environment jsdom
/**
 * A candidate naming what its reader may not see is listed with how many items are outside their reach,
 * never with their names (B199): the server leaves them out of the row and counts them.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, defineComponent, h, type App } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import type { CandidateSummary } from '../../../domain/schemas/candidates'
import { modelServiceKey } from '../../keys'
import CandidateArchitecturesView from '../CandidateArchitecturesView.vue'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.replaceChildren() })

const row = (id: string, outside: number): CandidateSummary => ({
  id, name: `${id} name`, description: '', state: 'draft', parent: null, scope: [], diagram: null, operations: 1,
  outside_reach: outside,
})

const listed = async (rows: CandidateSummary[]) => {
  const svc = {
    listCandidates: () => Effect.succeed(rows),
    listDiagrams: () => Effect.succeed({ items: [] }),
    listDiagramTypes: () => Effect.succeed([]),
  } as unknown as ModelService
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/candidates', component: CandidateArchitecturesView },
      { path: '/:rest(.*)*', component: defineComponent({ render: () => null }) },
    ],
  })
  await router.push('/candidates')
  const host = document.createElement('div')
  document.body.append(host)
  app = createApp({ render: () => h(RouterView) })
  app.provide(modelServiceKey, svc)
  app.use(router)
  app.mount(host)
  for (let turn = 0; turn < 5; turn++) await new Promise((resolve) => setTimeout(resolve, 0))
  return [...host.querySelectorAll('[data-testid="outside-reach"]')].map((one) => one.textContent?.trim())
}

describe('the candidate list', () => {
  it('counts what a reader may not see of a candidate, and says nothing where they see it all', async () => {
    expect(await listed([row('CAND@1.a', 3), row('CAND@2.b', 0)])).toEqual(['· 3 items outside your reach'])
  })
})
