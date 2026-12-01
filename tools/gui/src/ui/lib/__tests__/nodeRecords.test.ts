import { describe, expect, it } from 'vitest'

import { RECORDS_PER_READ, fetchNodeRecords } from '../nodeRecords'

function answering(status: number) {
  const asked: string[] = []
  const fetchBatch = (input: string): Promise<Response> => {
    asked.push(input)
    const ids = new URL(input, 'http://x').searchParams.getAll('node_id')
    const records = ids.map((node_id) => ({ node_id, attributes_json: `{"id":"${node_id}"}`, content_text: '' }))
    return Promise.resolve(new Response(JSON.stringify(status === 200 ? { records, not_found: [] } : {}), { status }))
  }
  return { asked, fetchBatch }
}

describe('fetchNodeRecords', () => {
  it('reads every id in batches of what one read takes, each id once', async () => {
    const ids = Array.from({ length: RECORDS_PER_READ + 3 }, (_, index) => `RSK@${index}`)
    const { asked, fetchBatch } = answering(200)

    const read = await fetchNodeRecords([...ids, ids[0]], fetchBatch)

    expect(asked).toHaveLength(2)
    expect(read.state === 'read' && read.records.size).toBe(ids.length)
    expect(read.state === 'read' && read.records.get('RSK@2')?.attributes_json).toBe('{"id":"RSK@2"}')
  })

  it('asks nothing for no ids', async () => {
    const { asked, fetchBatch } = answering(200)

    expect(await fetchNodeRecords([], fetchBatch)).toEqual({ state: 'read', records: new Map() })
    expect(asked).toEqual([])
  })

  it('reads a locked store as locked, and any other refusal as failed', async () => {
    expect(await fetchNodeRecords(['RSK@1'], answering(423).fetchBatch)).toEqual({ state: 'locked' })
    expect(await fetchNodeRecords(['RSK@1'], answering(500).fetchBatch)).toEqual({ state: 'failed', status: 500 })
  })
})
