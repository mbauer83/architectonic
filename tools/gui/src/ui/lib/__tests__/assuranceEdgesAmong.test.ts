// The edges among a set of assurance nodes, read as one question and walked page by page, and folded
// into a graph without naming a node the graph no longer draws.

import { describe, expect, it, vi } from 'vitest'
import { addEdgesAmong, fetchAssuranceEdgesAmong } from '../assuranceEdgesAmong'

const edge = (edge_id: string, source_id: string, target_id: string) => ({
  edge_id, source_id, target_id, conn_type: 'leads-to', attributes_json: '{}', created_at: '2026-01-01',
  engagement: null, source_name: source_id, source_type: 'hazard', target_name: target_id, target_type: 'loss',
})
const page = (items: unknown[], next_cursor: string | null = null) =>
  ({ ok: true, json: () => Promise.resolve({ items, next_cursor, total: items.length, visibility_limited: false }) })

const serving = (...answers: unknown[]) => {
  const request = vi.fn<(address: string, init?: RequestInit) => Promise<unknown>>(
    () => Promise.resolve(answers.shift()),
  )
  const asked = () => request.mock.calls.map(([, init]) => {
    if (typeof init?.body !== 'string') throw new TypeError('Expected a JSON request body')
    return JSON.parse(init.body) as { node_ids: string[]; cursor?: string }
  })
  return { request: request as unknown as typeof fetch, asked, calls: request }
}

describe('the assurance edges among a set of nodes', () => {
  it('asks the edge listing for the set as one question', async () => {
    const { request, asked, calls } = serving(page([edge('E1', 'A', 'B')]))
    const found = await fetchAssuranceEdgesAmong(['A', 'B', 'C'], request)
    expect(found.map((one) => one.edge_id)).toEqual(['E1'])
    expect(calls).toHaveBeenCalledWith('/api/assurance/edges/among', expect.objectContaining({
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    }))
    expect(asked()).toEqual([expect.objectContaining({ node_ids: ['A', 'B', 'C'] })])
  })

  it('walks every page', async () => {
    const { request, asked } = serving(page([edge('E1', 'A', 'B')], 'after-1'), page([edge('E2', 'B', 'C')]))
    const found = await fetchAssuranceEdgesAmong(['A', 'B', 'C'], request)
    expect(found.map((one) => one.edge_id)).toEqual(['E1', 'E2'])
    expect(asked().map((body) => body.cursor)).toEqual([undefined, 'after-1'])
  })

  it('asks nothing of fewer than two nodes, which have no edge among them to find', async () => {
    const { request, calls } = serving()
    expect(await fetchAssuranceEdgesAmong(['A'], request)).toEqual([])
    expect(calls).not.toHaveBeenCalled()
  })

  it('keeps what it has when the store refuses or the answer cannot be read', async () => {
    const refused = serving({ ok: false, json: () => Promise.resolve({}) })
    expect(await fetchAssuranceEdgesAmong(['A', 'B'], refused.request)).toEqual([])

    const broken = serving(page([edge('E1', 'A', 'B')], 'after-1'), page([{ edge_id: 'E2' }]))
    expect((await fetchAssuranceEdgesAmong(['A', 'B'], broken.request)).map((one) => one.edge_id)).toEqual(['E1'])

    const offline = vi.fn(() => Promise.reject(new Error('offline'))) as unknown as typeof fetch
    expect(await fetchAssuranceEdgesAmong(['A', 'B'], offline)).toEqual([])
  })

  it('adds the edges to the graph, and none to a node collapsed while the answer was on its way', async () => {
    const { request } = serving(page([edge('E1', 'A', 'B'), edge('E2', 'B', 'C')]))
    const drawn = [['A', 'B', 'C'], ['A', 'B']]
    const added: unknown[] = []
    await addEdgesAmong(() => drawn.shift() ?? [], (one) => { added.push(one) }, request)
    expect(added).toEqual([{ source: 'A', target: 'B', connType: 'leads-to' }])
  })
})
