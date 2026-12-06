// @vitest-environment jsdom
import { Effect } from 'effect'
import { afterEach, expect, it, vi } from 'vitest'
import { makeHttpModelRepository } from './HttpModelRepository'
import { LARGEST_PAGE } from './pageWalk'

afterEach(() => { vi.unstubAllGlobals() })

it('posts the entity ids and carries the next cursor in the body of the next page', async () => {
  const ids = ['REQ@1.a.root', 'REQ@2.b.other']
  const connection = {
    artifact_id: 'edge', source: ids[0], target: ids[1], conn_type: 'archimate-association',
    version: '1', status: 'active', content_text: '', associated_entities: [], specializations: [], metadata: {},
    source_name: 'Root', target_name: 'Other',
  }
  const asked: { method: string | undefined; query: string; body: unknown }[] = []
  vi.stubGlobal('fetch', (input: string, init?: RequestInit) => {
    const body: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    asked.push({ method: init?.method, query: new URL(input).search, body })
    const response = asked.length === 1
      ? { items: [connection], total: 2, next_cursor: 'page+two' }
      : { items: [{ ...connection, artifact_id: 'other-edge' }], total: 2, next_cursor: null }
    return Promise.resolve(Response.json(response))
  })

  const items = await Effect.runPromise(makeHttpModelRepository().getConnectionsAmong(ids))

  expect(asked).toEqual([
    { method: 'POST', query: '', body: { entity_ids: ids, limit: LARGEST_PAGE } },
    { method: 'POST', query: '', body: { entity_ids: ids, limit: LARGEST_PAGE, cursor: 'page+two' } },
  ])
  expect(items.map((item) => item.artifact_id)).toEqual(['edge', 'other-edge'])
})
