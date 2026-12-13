import { ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../application/ModelService'
import type { ViewpointExecutionRequest, ViewpointExecutionResult, ViewpointProjection } from '../../domain'
import { readApiErrorBody, readErrorMessage } from '../lib/errors'
import type { ErrorBody } from '../../domain/schemas/errors'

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
 */
export function useViewpointExecution(svc: ViewpointExecutionReads, options: ViewpointExecutionOptions = {}) {
  const styled = options.styled ?? true
  const result = ref<ViewpointExecutionResult | null>(null)
  const projection = ref<ViewpointProjection | null>(null)
  const loading = ref(false)
  const errorMessage = ref<string | null>(null)
  const typedError = ref<ErrorBody | null>(null)
  let lastParams: ViewpointExecutionRequest | null = null

  const execute = async (params: ViewpointExecutionRequest): Promise<void> => {
    lastParams = params
    loading.value = true
    errorMessage.value = null
    typedError.value = null
    try {
      const [contentResult, projectionResult] = await Promise.all([
        Effect.runPromise(svc.executeViewpoint(params)),
        styled ? Effect.runPromise(svc.executeViewpointProjection(params)) : Promise.resolve(null),
      ])
      result.value = contentResult
      projection.value = projectionResult
    } catch (reason) {
      errorMessage.value = readErrorMessage(reason)
      typedError.value = readApiErrorBody(reason)
      result.value = null
      projection.value = null
    } finally {
      loading.value = false
    }
  }

  const rerun = (): Promise<void> => (lastParams ? execute(lastParams) : Promise.resolve())

  const clear = (): void => {
    result.value = null
    projection.value = null
    errorMessage.value = null
    typedError.value = null
    lastParams = null
  }

  return { result, projection, loading, errorMessage, typedError, execute, rerun, clear }
}
