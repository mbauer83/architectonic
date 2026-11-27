import { describe, expect, it } from 'vitest'

import { fetchEveryPage, LARGEST_PAGE } from './everyPage'

function pages(byCursor: Record<string, { items: number[], next_cursor: string | null }>) {
  const asked: string[] = []
  const fetchPage = async (input: string): Promise<Response> => {
    asked.push(input)
    const cursor = new URL(input, 'http://x').searchParams.get('cursor') ?? ''
    return new Response(JSON.stringify({ ...byCursor[cursor], total: 5, extra: 'kept' }), { status: 200 })
  }
  return { asked, fetchPage }
}

describe('fetchEveryPage', () => {
  it('follows the cursor to the last page and keeps the first envelope', async () => {
    const { asked, fetchPage } = pages({
      '': { items: [1, 2], next_cursor: 'a' },
      a: { items: [3, 4], next_cursor: 'b' },
      b: { items: [5], next_cursor: null },
    })

    const walked = await fetchEveryPage<number, { items: number[], next_cursor: string | null, total: number, extra: string }>(
      '/api/things?kind=x', fetchPage,
    )

    expect(walked.ok && walked.items).toEqual([1, 2, 3, 4, 5])
    expect(walked.ok && walked.envelope.extra).toBe('kept')
    expect(asked[0]).toBe(`/api/things?kind=x&limit=${LARGEST_PAGE}`)
    expect(asked).toHaveLength(3)
  })

  it('stops at a page that does not answer and reports its status', async () => {
    const walked = await fetchEveryPage('/api/things', async () => new Response('', { status: 423 }))

    expect(walked).toEqual({ ok: false, status: 423 })
  })
})
