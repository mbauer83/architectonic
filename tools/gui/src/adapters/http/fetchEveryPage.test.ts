// @vitest-environment jsdom
import { Effect, Schema } from 'effect'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { NetworkError } from '../../domain/errors'
import { pageFields } from '../../domain/schemas/page'
import { fetchEveryPage } from './httpTransport'
import { LARGEST_PAGE } from './pageWalk'

const NumbersPage = Schema.Struct({ ...pageFields(Schema.Number) })

/**
 * A port method that wants the whole collection runs the one page walk (`pageWalk`) and decodes what
 * it gathered: the cursor is followed at the largest page, and a page that does not answer fails the
 * read with its status rather than reading as a short collection.
 */
describe('fetchEveryPage', () => {
  afterEach(() => { vi.unstubAllGlobals() })

  it('follows the cursor to the last page and answers every item under the first envelope', async () => {
    const pages: Record<string, unknown> = {
      '': { items: [1, 2], next_cursor: 'a', total: 3 },
      a: { items: [3], next_cursor: null, total: 3 },
    }
    const asked: string[] = []
    vi.stubGlobal('fetch', (input: string) => {
      asked.push(input)
      const cursor = new URL(input, 'http://x').searchParams.get('cursor') ?? ''
      return Promise.resolve(new Response(JSON.stringify(pages[cursor]), { status: 200 }))
    })

    const all = await Effect.runPromise(fetchEveryPage('/things', { kind: 'x' }, NumbersPage))

    expect(all).toEqual({ items: [1, 2, 3], next_cursor: null, total: 3 })
    expect(asked).toHaveLength(2)
    expect(new URL(asked[0], 'http://x').searchParams.get('limit')).toBe(String(LARGEST_PAGE))
  })

  it('keeps a null-omitting route\'s last page without a cursor, as its schema reads it', async () => {
    const NullsOmittedPage = Schema.Struct({
      items: Schema.Array(Schema.Number), total: Schema.Number, next_cursor: Schema.optional(Schema.String),
    })
    const pages: Record<string, unknown> = {
      '': { items: [1], next_cursor: 'a', total: 2 },
      a: { items: [2], total: 2 },
    }
    vi.stubGlobal('fetch', (input: string) => {
      const cursor = new URL(input, 'http://x').searchParams.get('cursor') ?? ''
      return Promise.resolve(new Response(JSON.stringify(pages[cursor]), { status: 200 }))
    })

    const all = await Effect.runPromise(fetchEveryPage('/things', {}, NullsOmittedPage))

    expect(all).toEqual({ items: [1, 2], total: 2 })
  })

  it('fails with the status of a page that does not answer', async () => {
    vi.stubGlobal('fetch', () => Promise.resolve(new Response('', { status: 423 })))

    const failure = await Effect.runPromise(Effect.flip(fetchEveryPage('/things', {}, NumbersPage)))

    expect(failure).toBeInstanceOf(NetworkError)
    expect(failure).toMatchObject({ status: 423 })
  })
})
