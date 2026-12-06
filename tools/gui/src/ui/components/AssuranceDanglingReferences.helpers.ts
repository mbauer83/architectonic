/**
 * Pure helpers for AssuranceDanglingReferences: the verification's dangling references, held by node, so
 * each node's are offered to the one reference list that removes and re-targets them.
 */
import type { AssuranceArchRefRecord } from '../../domain/schemas/assurance-arch-refs'

export interface DanglingHolder {
  readonly nodeId: string
  readonly refs: readonly AssuranceArchRefRecord[]
}

/** The references grouped by the node holding them, nodes in the order the report first names them. */
export function holdersOf(refs: readonly AssuranceArchRefRecord[]): DanglingHolder[] {
  const byNode = new Map<string, AssuranceArchRefRecord[]>()
  for (const ref of refs) byNode.set(ref.assurance_node_id, [...(byNode.get(ref.assurance_node_id) ?? []), ref])
  return [...byNode].map(([nodeId, held]) => ({ nodeId, refs: held }))
}

/** One sentence over the whole report: how many references dangle, on how many nodes. */
export function danglingSummary(holders: readonly DanglingHolder[]): string {
  const count = holders.reduce((total, holder) => total + holder.refs.length, 0)
  const references = `${count} reference${count === 1 ? '' : 's'}`
  const nodes = `${holders.length} node${holders.length === 1 ? '' : 's'}`
  return `${references} on ${nodes} name an architecture element that no longer exists.`
}
