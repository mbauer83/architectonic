import { ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../application/ModelService'
import type { ViewpointExecutionRequest, ViewpointExecutionResult, ViewpointProjection } from '../../domain'
import { readApiErrorBody, readErrorMessage } from '../lib/errors'
import type { ErrorBody } from '../../domain/schemas/errors'
import { latestOnly } from '../lib/latestOnly'

export type ViewpointExecutionReads = Pick<ModelService, 'executeViewpoint' | 'executeViewpointProjection'>

export interface ViewpointExecutionOptions {
  /**
   * Whether the styled projection is fetched beside the content. A view that draws with its own styling reads no
   * projection, and fetching one anyway is a second execution of the same query that the result then waits for.
   */
  readonly styled?: boolean
}

/**
 * Fetches a viewpoint's fixed content and its styled repository projection together — the
 * one data source every execution representation (exploration, table, matrix, diagram)
 * builds on, so they can never disagree about what a viewpoint returned.
 *
 * The execution asked for last is the one shown. An earlier one still in flight when another starts is superseded:
 * its answer, or its failure, is discarded rather than replacing the newer one when it arrives late. `execute`
 * resolves to whether its own outcome was applied, so a caller that does more with the result can tell.
 */
export function useViewpointExecution(svc: ViewpointExecutionReads, options: ViewpointExecutionOptions = {}) {
  const styled = options.styled ?? true
  const result = ref<ViewpointExecutionResult | null>(null)
  const projection = ref<ViewpointProjection | null>(null)
  const loading = ref(false)
  const errorMessage = ref<string | null>(null)
  const typedError = ref<ErrorBody | null>(null)
  let lastParams: ViewpointExecutionRequest | null = null
  const executions = latestOnly()

  const execute = async (params: ViewpointExecutionRequest): Promise<boolean> => {
    const current = executions.begin()
    lastParams = params
    loading.value = true
    errorMessage.value = null
    typedError.value = null
    try {
      const [contentResult, projectionResult] = await Promise.all([
        Effect.runPromise(svc.executeViewpoint(params)),
        styled ? Effect.runPromise(svc.executeViewpointProjection(params)) : Promise.resolve(null),
      ])
      if (!current()) return false
      result.value = contentResult
      projection.value = projectionResult
      return true
    } catch (reason) {
      if (!current()) return false
      errorMessage.value = readErrorMessage(reason)
      typedError.value = readApiErrorBody(reason)
      result.value = null
      projection.value = null
      return true
    } finally {
      if (current()) loading.value = false
    }
  }

  const rerun = (): Promise<boolean> => (lastParams ? execute(lastParams) : Promise.resolve(false))

  /** Clears what is shown, and supersedes an execution still in flight so its answer does not reappear. */
  const clear = (): void => {
    executions.supersede()
    loading.value = false
    result.value = null
    projection.value = null
    errorMessage.value = null
    typedError.value = null
    lastParams = null
  }

  return { result, projection, loading, errorMessage, typedError, execute, rerun, clear }
}
