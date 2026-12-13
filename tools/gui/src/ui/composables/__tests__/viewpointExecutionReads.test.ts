import { describe, expect, it, vi } from 'vitest'
import { Effect } from 'effect'
import { useViewpointExecution, type ViewpointExecutionReads } from '../useViewpointExecution'
import type { ViewpointExecutionRequest, ViewpointExecutionResult, ViewpointProjection } from '../../../domain'

/**
 * What an execution waits for.
 *
 * The layered view, which reads no styled projection, waited for one anyway — a second execution of the same query,
 * several seconds over the whole repository, between a click and its result.
 */

const answer = (summary: string) => ({ query_summary: summary }) as unknown as ViewpointExecutionResult
const styledAnswer = (summary: string) => ({ target: summary }) as unknown as ViewpointProjection

interface Held<T> { readonly promise: Promise<T>; resolve: (value: T) => void; reject: (reason: unknown) => void }
const held = <T>(): Held<T> => {
  let resolve: (value: T) => void = () => {}
  let reject: (reason: unknown) => void = () => {}
  const promise = new Promise<T>((ok, fail) => { resolve = ok; reject = fail })
  return { promise, resolve, reject }
}

/** Each execution's content and projection, answered when the test says so. */
const heldReads = () => {
  const contents: Held<ViewpointExecutionResult>[] = []
  const projections: Held<ViewpointProjection>[] = []
  const reads = {
    executeViewpoint: vi.fn(() => {
      const next = held<ViewpointExecutionResult>()
      contents.push(next)
      return Effect.promise(() => next.promise)
    }),
    executeViewpointProjection: vi.fn(() => {
      const next = held<ViewpointProjection>()
      projections.push(next)
      return Effect.promise(() => next.promise)
    }),
  } as unknown as ViewpointExecutionReads
  return { reads, contents, projections }
}

const request = (slug: string) => ({ slug }) as unknown as ViewpointExecutionRequest

describe('an execution read without styling', () => {
  it('asks for no projection, and answers as soon as the content has', async () => {
    const { reads, contents, projections } = heldReads()
    const execution = useViewpointExecution(reads, { styled: false })

    const pending = execution.execute(request('plain'))
    expect(projections).toHaveLength(0)
    contents[0].resolve(answer('plain'))

    await pending
    expect(reads.executeViewpointProjection).not.toHaveBeenCalled()
    expect(execution.result.value?.query_summary).toBe('plain')
    expect(execution.projection.value).toBeNull()
  })

  it('still asks for both by default', async () => {
    const { reads, contents, projections } = heldReads()
    const execution = useViewpointExecution(reads)

    const pending = execution.execute(request('styled'))
    contents[0].resolve(answer('styled'))
    projections[0].resolve(styledAnswer('styled'))
    await pending

    expect(reads.executeViewpointProjection).toHaveBeenCalledTimes(1)
    expect(execution.projection.value?.target).toBe('styled')
  })
})
