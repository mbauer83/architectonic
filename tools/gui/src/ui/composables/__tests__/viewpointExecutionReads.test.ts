import { describe, expect, it, vi } from 'vitest'
import { Effect } from 'effect'
import { useViewpointExecution, type ViewpointExecutionReads } from '../useViewpointExecution'
import type { ViewpointExecutionRequest, ViewpointExecutionResult, ViewpointProjection } from '../../../domain'

/**
 * Which execution a page shows, when executions overlap, and what it waits for.
 *
 * A re-run started while an earlier execution is still in flight used to be overwritten by the earlier one's answer
 * when that arrived last: the page then showed a result for the request before the one the user made. And the
 * layered view, which reads no styled projection, waited for one anyway — a second execution of the same query,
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

describe('overlapping executions', () => {
  it('shows the execution asked for last when an earlier one answers after it', async () => {
    const { reads, contents, projections } = heldReads()
    const execution = useViewpointExecution(reads)

    const first = execution.execute(request('first'))
    const second = execution.execute(request('second'))
    contents[1].resolve(answer('second'))
    projections[1].resolve(styledAnswer('second'))
    const secondApplied = await second
    contents[0].resolve(answer('first'))
    projections[0].resolve(styledAnswer('first'))
    const firstApplied = await first

    expect(execution.result.value?.query_summary).toBe('second')
    expect(execution.projection.value?.target).toBe('second')
    expect(execution.loading.value).toBe(false)
    expect([firstApplied, secondApplied]).toEqual([false, true])
  })

  it('does not show a superseded execution\'s failure over the later result', async () => {
    const { reads, contents, projections } = heldReads()
    const execution = useViewpointExecution(reads)

    const first = execution.execute(request('first'))
    const second = execution.execute(request('second'))
    contents[1].resolve(answer('second'))
    projections[1].resolve(styledAnswer('second'))
    await second
    contents[0].reject(new Error('the first failed'))
    const firstApplied = await first

    expect(execution.errorMessage.value).toBeNull()
    expect(execution.result.value?.query_summary).toBe('second')
    expect(firstApplied).toBe(false)
  })

  it('stays loading while the later execution is in flight, though the earlier one has finished', async () => {
    const { reads, contents, projections } = heldReads()
    const execution = useViewpointExecution(reads)

    const first = execution.execute(request('first'))
    void execution.execute(request('second'))
    contents[0].resolve(answer('first'))
    projections[0].resolve(styledAnswer('first'))
    await first

    expect(execution.loading.value).toBe(true)
    expect(execution.result.value).toBeNull()
  })

  it('does not bring back what was cleared when an execution in flight answers afterwards', async () => {
    const { reads, contents, projections } = heldReads()
    const execution = useViewpointExecution(reads)

    const pending = execution.execute(request('first'))
    execution.clear()
    contents[0].resolve(answer('first'))
    projections[0].resolve(styledAnswer('first'))
    const applied = await pending

    expect(execution.result.value).toBeNull()
    expect(execution.loading.value).toBe(false)
    expect(applied).toBe(false)
  })
})

describe('an execution read without styling', () => {
  it('asks for no projection, and answers as soon as the content has', async () => {
    const { reads, contents, projections } = heldReads()
    const execution = useViewpointExecution(reads, { styled: false })

    const pending = execution.execute(request('plain'))
    expect(projections).toHaveLength(0)
    contents[0].resolve(answer('plain'))

    expect(await pending).toBe(true)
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
