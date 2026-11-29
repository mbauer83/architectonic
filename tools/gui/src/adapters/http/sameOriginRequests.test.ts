// @vitest-environment jsdom
import { describe, expect, it, vi } from 'vitest'
import { REQUEST_HEADER, withSameOriginRules } from './sameOriginRequests'

/**
 * The request header every state-changing request to this origin carries, and the 401 report.
 *
 * A backend that serves accounts refuses a session's POST, PUT, PATCH or DELETE without the header.
 * Views call `fetch` directly in some twenty places, so the rule is tested where it is applied: on
 * `fetch` itself.
 */

const answering = (status = 200) =>
  vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>(() => Promise.resolve(new Response(null, { status })))

const sentHeaders = (inner: ReturnType<typeof answering>): Headers =>
  new Headers(inner.mock.calls[0]?.[1]?.headers)

describe('a state-changing request to this origin', () => {
  it.each(['POST', 'PUT', 'PATCH', 'DELETE', 'post'])('carries the request header on %s', async (method) => {
    const inner = answering()

    await withSameOriginRules(inner, () => undefined)('/api/entities', { method })

    expect(sentHeaders(inner).get(REQUEST_HEADER)).toBe('1')
  })

  it('keeps the headers the caller set', async () => {
    const inner = answering()

    await withSameOriginRules(inner, () => undefined)('/api/entities', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
    })

    expect(sentHeaders(inner).get('Content-Type')).toBe('application/json')
    expect(sentHeaders(inner).get(REQUEST_HEADER)).toBe('1')
  })

  it('carries it when the caller passed a Request', async () => {
    const inner = answering()

    await withSameOriginRules(inner, () => undefined)(new Request(`${window.location.origin}/api/x`, { method: 'DELETE' }))

    expect(sentHeaders(inner).get(REQUEST_HEADER)).toBe('1')
  })
})

describe('a request that needs no header', () => {
  it('is passed on untouched when it only reads', async () => {
    const inner = answering()

    await withSameOriginRules(inner, () => undefined)('/api/entities')

    expect(inner.mock.calls[0]?.[1]).toBeUndefined()
  })

  it('never carries the header to another origin', async () => {
    const inner = answering()

    await withSameOriginRules(inner, () => undefined)('https://elsewhere.example/api/entities', { method: 'POST' })

    expect(sentHeaders(inner).has(REQUEST_HEADER)).toBe(false)
  })
})

describe('a 401 from the API', () => {
  it.each([
    ['/api/entities', 'GET'],
    ['/admin/api/access/accounts', 'GET'],
    ['/api/entities', 'POST'],
  ])('is reported once for %s %s', async (path, method) => {
    const reported: string[] = []

    await withSameOriginRules(answering(401), (at) => reported.push(at))(path, { method })

    expect(reported).toEqual([path])
  })

  it('is not reported for another origin, for a page of the application, or for any other status', async () => {
    const reported: string[] = []
    const rules = (status: number) => withSameOriginRules(answering(status), (at) => reported.push(at))

    await rules(401)('https://elsewhere.example/api/entities')
    await rules(401)('/assets/index.js')
    await rules(403)('/api/entities')
    await rules(200)('/api/entities')

    expect(reported).toEqual([])
  })
})

describe('a 403 on an action', () => {
  it('is reported for a state-changing request to the API', async () => {
    const refused: string[] = []

    await withSameOriginRules(answering(403), () => undefined, (at) => refused.push(at))('/api/entities', {
      method: 'PATCH',
    })

    expect(refused).toEqual(['/api/entities'])
  })

  it('is not reported for a read, nor for another status', async () => {
    const refused: string[] = []
    const rules = (status: number) => withSameOriginRules(answering(status), () => undefined, (at) => refused.push(at))

    await rules(403)('/api/entities')
    await rules(409)('/api/entities', { method: 'POST' })

    expect(refused).toEqual([])
  })
})
