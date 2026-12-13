/**
 * Per-code actionable prose for a failed viewpoint execution — the PLAN's failure-mode contract
 * requires each of these to render as "a distinct, actionable error state", never a generic flat
 * message. Pure so it's testable without mounting Vue.
 *
 * Reads the **published error envelope** (`ErrorBody`), which is what the surface actually sends.
 * It used to read a parallel `{code, path, message}` body the viewpoint routes invented: the error
 * handler reduced that to a status-derived code and dropped the path, so the `path` check failed,
 * every execution failure arrived here as `null`, and the screen showed the raw JSON envelope under
 * a bare "Execution failed". Every branch below was unreachable in production while its unit tests
 * passed against hand-built literals.
 *
 * A rejected input is `validation_error` now, with the input named in `field_errors[].field` — the
 * same shape every other rejected field on this surface uses, including FastAPI's own 422.
 */

import type { ErrorBody } from '../../domain/schemas/errors'

/** The parameter name a `parameters.<name>` field path names, or `null` for anything else. */
export const parameterNameFromField = (field: string): string | null => {
  const match = /^parameters\.(.+)$/.exec(field)
  return match ? match[1] : null
}

export interface ExecutionErrorDisplay {
  readonly title: string
  readonly detail: string
}

/** The first rejected field's path, or `null` when the failure carried no field errors. */
const rejectedField = (error: ErrorBody): string | null => {
  const details = error.details
  if (details === undefined || details === null || !('field_errors' in details)) return null
  return details.field_errors[0]?.field ?? null
}

const inputRejection = (error: ErrorBody): ExecutionErrorDisplay => {
  const field = rejectedField(error)
  const parameter = field === null ? null : parameterNameFromField(field)
  if (parameter !== null) {
    return { title: 'A parameter was not accepted', detail: `${error.message} (parameter: ${parameter}).` }
  }
  if (field === 'presentation') {
    return { title: 'That presentation was not accepted', detail: error.message }
  }
  return { title: 'That query was not accepted', detail: error.message }
}

const renderLimit = (error: ErrorBody): ExecutionErrorDisplay => {
  const details = error.details
  const bounds =
    details !== undefined && details !== null && 'max_entities' in details
      ? ` It has ${details.entity_count} entities and the renderer takes ${details.max_entities}.`
      : ''
  return { title: 'Result too large for diagram rendering', detail: `${error.message}${bounds}` }
}

const cardinality = (error: ErrorBody): ExecutionErrorDisplay => {
  const details = error.details
  const which =
    details !== undefined && details !== null && 'binding' in details
      ? ` Binding “${details.binding}” declared ${details.expected} and resolved to ${details.found} — check its criteria.`
      : ' Check the binding’s criteria.'
  return { title: 'A binding matched the wrong number of items', detail: `${error.message}${which}` }
}

/**
 * How a page's own controls narrow an execution, said as the remedy for an answer too slow or too large. The default
 * names the query, which every execution has; a page that narrows by other controls names those. Never the API's
 * arguments (`limit`, `connection_limit`): no execution page offers them, so naming them leaves the reader nothing
 * to do.
 */
export const QUERY_NARROWING = 'Narrow the query — fewer criteria, a tighter concept scope or a lower hop bound'

const megabytes = (bytes: number): string => `${(bytes / 1_048_576).toFixed(1)} MB`

/**
 * `response_too_large`. The server's own message is written for an API caller — it names the arguments and settings
 * that bound the answer — so it is not shown: the sizes are, with the page's remedy.
 */
const responseTooLarge = (error: ErrorBody, narrowing: string): ExecutionErrorDisplay => {
  const details = error.details
  const sizes =
    details !== undefined && details !== null && 'budget_bytes' in details
      ? `The answer is ${megabytes(details.response_bytes)}, more than the ${megabytes(details.budget_bytes)} `
        + 'this page can receive.'
      : 'The answer is more than this page can receive.'
  return { title: 'The answer is too large to show', detail: `${sizes} ${narrowing}, then run it again.` }
}

export const executionErrorDisplay = (error: ErrorBody, narrowing: string = QUERY_NARROWING): ExecutionErrorDisplay => {
  if (error.code === 'validation_error') return inputRejection(error)
  if (error.code === 'traversal_time_budget_exceeded') {
    return { title: 'The traversal exceeded its budget', detail: `${error.message} ${narrowing}, then run it again.` }
  }
  if (error.code === 'response_too_large') return responseTooLarge(error, narrowing)
  if (error.code === 'diagram_render_limit') return renderLimit(error)
  if (error.code === 'binding_cardinality_violation') return cardinality(error)
  return { title: 'Execution failed', detail: error.message }
}
