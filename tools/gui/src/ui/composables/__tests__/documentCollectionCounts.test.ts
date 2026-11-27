// @vitest-environment jsdom
//
// A collection's count is what the list will show for it under the filters in force. It used to be the
// registry's whole-catalog member count: with the type filter on "stress analysis", "Platform Core"
// claimed 30 documents and the list then showed none.
import { beforeAll, describe, expect, it } from 'vitest'
import { createApp, defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { Effect } from 'effect'
import { useDocumentsListState } from '../useDocumentsListState'

class StubEventSource {
  addEventListener() {}
  close() {}
}

beforeAll(() => {
  ;(globalThis as unknown as { EventSource: unknown }).EventSource = StubEventSource
})

const doc = (id: string, group: string, docType: string) => ({
  artifact_id: id, title: id, doc_type: docType, group, status: 'draft', is_global: false,
})

const registry = {
  'document-collections': [
    { slug: 'platform-core', name: 'Platform Core', member_count: 3, type_filter: [] },
    { slug: 'assurance', name: 'Assurance', member_count: 1, type_filter: [] },
  ],
}

const mount = async (query: string, served: ReturnType<typeof doc>[]) => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div />' } }],
  })
  await router.push(`/${query}`)
  await router.isReady()
  const svc = {
    listDocumentTypes: () => Effect.succeed([]),
    listGroups: () => Effect.succeed(registry),
    listDocuments: (params?: { doc_type?: string }) => Effect.succeed({
      total: served.length,
      items: served.filter((item) => !params?.doc_type || item.doc_type === params.doc_type),
    }),
  } as never
  let state: ReturnType<typeof useDocumentsListState> | null = null
  const Host = defineComponent({ setup() { state = useDocumentsListState(svc); return () => h('div') } })
  const app = createApp({ render: () => h(Host) })
  app.use(router)
  app.mount(document.createElement('div'))
  await new Promise((resolve) => setTimeout(resolve, 30))
  await nextTick()
  return { state: state!, app }
}

const served = [doc('a', 'platform-core', 'adr'), doc('b', 'platform-core', 'adr'), doc('c', 'platform-core', 'arc42'),
  doc('d', 'assurance', 'stress-analysis')]

describe('document collection counts', () => {
  it('count what the list shows under a type filter', async () => {
    const { state, app } = await mount('?doc_type=stress-analysis', served)
    const counts = Object.fromEntries(state.groupOptions.value.map((g) => [g.slug, g.count]))
    expect(counts).toEqual({ 'platform-core': 0, assurance: 1 })
    app.unmount()
  })

  it('count every document when no filter narrows the list', async () => {
    const { state, app } = await mount('', served)
    const counts = Object.fromEntries(state.groupOptions.value.map((g) => [g.slug, g.count]))
    expect(counts).toEqual({ 'platform-core': 3, assurance: 1 })
    app.unmount()
  })
})

describe('the shared collection counting', () => {
  it('counts with the list predicate once loaded, and with the registry until then', async () => {
    const { countedCollections, collectionOf } = await import('../../lib/collectionCounts')
    const entries = registry['document-collections']
    const items = [{ group: 'platform-core', kind: 'adr' }, { group: 'assurance', kind: 'sequence' }]
    const onlySequences = (item: { group: string; kind: string }, c: { slug: string }) =>
      collectionOf(item) === c.slug && item.kind === 'sequence'
    expect(countedCollections(entries, null, onlySequences).map((c) => c.count)).toEqual([3, 1])
    expect(countedCollections(entries, items, onlySequences).map((c) => c.count)).toEqual([0, 1])
  })
})
