import { Effect, Exit } from 'effect'
import { ref } from 'vue'
import type { ModelService } from '../../application/ModelService'

/**
 * Whether a relationship type has a direction, as the modelling languages declare it.
 *
 * A symmetric type (an association) leads both ways: a reading follows it from either end and its flow
 * is a pulse rather than dots travelling. Read once per surface from the authoring catalogue, which
 * states it for every type of every language; until it arrives every type reads as directed, which is
 * what all but a few are.
 */
export const useRelationDirections = (svc: Pick<ModelService, 'getWriteHelp'>) => {
  const undirected = ref<ReadonlySet<string>>(new Set())
  void Effect.runPromiseExit(svc.getWriteHelp()).then((exit) => {
    if (Exit.isFailure(exit)) return
    undirected.value = new Set(Object.entries(exit.value.connection_type_catalog)
      .flatMap(([type, entry]) => (entry.symmetric ? [type] : [])))
  })
  return (edge: { readonly connType: string }): boolean => !undirected.value.has(edge.connType)
}
