import type { Decision } from './schemas/accessAdministration'
import { OPERATION_SUMMARIES } from './schemas/operationSummaries.generated'

/**
 * A decision of the log as a sentence: who was allowed or refused what, on which place, and — for an
 * activation of the policies — what it changed.
 *
 * An operation is named by its OpenAPI summary, generated with the contract types; one the REST surface
 * does not serve (an MCP tool's) by its id in words — `access_replace_policy_set` reads "replace policy set".
 */

const AREA_PREFIX = /^[a-z]+_/

/** An operation as a reader names it: its summary, or its id in words without the area it is filed under. */
export const operationWords = (operationId: string): string =>
  OPERATION_SUMMARIES[operationId] ?? operationId.replace(AREA_PREFIX, '').replaceAll('_', ' ')

/** A policy resource (`Repository::"ENG"`) as a place: its id, or the deployment. */
export const resourceWords = (resource: string): string => {
  const named = /^(?:[A-Za-z]+::)*([A-Za-z]+)::"([^"]*)"$/.exec(resource)
  if (named === null) return resource
  return named[1] === 'Deployment' ? 'the deployment' : named[2] ?? resource
}

/** What an activation recorded beside its decision: `gained:N` and `lost:N`. */
const activationCounts = (decision: Decision): string | null => {
  const count = (name: string): string | undefined =>
    decision.determining.find((fact) => fact.startsWith(`${name}:`))?.slice(name.length + 1)
  const gained = count('gained')
  const lost = count('lost')
  return gained === undefined || lost === undefined ? null : `${gained} gained, ${lost} lost`
}

export const decisionSentence = (decision: Decision): string => {
  const who = decision.principal_login ?? 'A removed account'
  const via = decision.token_name === null ? '' : ` with the token ${decision.token_name}`
  const verdict = decision.outcome === 'allow' ? 'was allowed' : 'was refused'
  const counts = activationCounts(decision)
  return `${who}${via} ${verdict}: ${operationWords(decision.operation_id)}, on ${resourceWords(decision.resource)}`
    + `${counts === null ? '' : ` (${counts})`}.`
}
