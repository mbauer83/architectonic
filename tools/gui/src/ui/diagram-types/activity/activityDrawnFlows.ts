/**
 * The flows an activity's picture draws, as against the ones it states: what a reach walks and what the
 * picture's lines are matched to, on the diagram page and in a portable file alike.
 *
 * They differ in one place. A decision's, switch's or fork's own `step-flow` is its *merge edge*
 * (`_step_graph.py`, `successors_of`): its arms fall through to it, so PlantUML draws no line from the
 * branching step to the step after the merge. It draws one from the end of each arm, into a merge, and on to
 * that step. Walked as stated, a reach from the step after the merge arrived at the branching step, far
 * above, while the lines into it — drawn at full strength — came from arm ends it left dimmed. Here the
 * merge edge is drawn as it is drawn: one flow from each arm's end, each with an id of its own, so a reach
 * that crosses one of them lights its line and both of its ends.
 *
 * An arm's end is the last step of its chain: where nothing flows on, or a branching step that has no merge
 * edge of its own, whose arm ends fall through in its place. A chain that stops at an end, goes back to a
 * step it has passed, or flows on into the merged-to step by a flow of its own draws nothing into the merge.
 * A decision without an *else* arm falls through itself.
 */
import { type ReadPicture, registerPictureReading, statedRelations } from '../../lib/pictureReadings'
import { ARMS } from './activityContent'

/** A flow as the picture's readers hold it: its id, its kind and its ends. */
export interface ActivityFlow {
  readonly artifact_id: string
  readonly conn_type: string
  readonly source: string
  readonly target: string
}

const ONWARD = new Set(['step-flow', 'object-flow'])
const MERGE = 'step-flow'
const ELSE = 'step-else'

/** The id of the drawn flow from *armEnd* that stands for the merge edge *merge*. */
export const mergedFlowId = (merge: string, armEnd: string): string => `${merge}→${armEnd}`

/**
 * The flows the picture draws, from the ones the diagram states: every flow as stated, but a branching
 * step's merge edge, which is drawn from each of its arms' ends instead. *kindOf* names what each end is.
 */
export const drawnActivityFlows = <F extends ActivityFlow>(
  flows: readonly F[], kindOf: (id: string) => string | undefined,
): F[] => {
  const onward = new Map<string, string>()
  const arms = new Map<string, string[]>()
  const hasElse = new Set<string>()
  for (const flow of flows) {
    if (ARMS.includes(flow.conn_type)) arms.set(flow.source, [...arms.get(flow.source) ?? [], flow.target])
    if (flow.conn_type === ELSE) hasElse.add(flow.source)
    if (ONWARD.has(flow.conn_type) && !onward.has(flow.source)) onward.set(flow.source, flow.target)
  }
  // A step that opens arms is a branching one, whatever it is drawn as: a fork used as a join opens none.
  const branching = (id: string): boolean => arms.has(id)
  const isMerge = (flow: F): boolean => flow.conn_type === MERGE && branching(flow.source)

  /** The steps whose lines run into the merge after *step*, whose merge leads to *into*. */
  const armEnds = (step: string, into: string, passed: ReadonlySet<string>): string[] => {
    const ends = (arms.get(step) ?? []).flatMap((arm) => chainEnds(arm, into, new Set([...passed, step])))
    return kindOf(step) === 'decision' && !hasElse.has(step) ? [step, ...ends] : ends
  }
  /** Where the chain from *first* runs into the merge to *into*, if it does. */
  const chainEnds = (first: string, into: string, passed: Set<string>): string[] => {
    for (let step = first; ;) {
      if (step === into || passed.has(step) || kindOf(step) === 'end') return []
      passed.add(step)
      const next = onward.get(step)
      if (branching(step)) {
        if (next === undefined) return armEnds(step, into, passed)
        if (next === into) return []
      } else if (next === undefined) return [step]
      step = next
    }
  }

  return flows.flatMap((flow) => (isMerge(flow)
    ? armEnds(flow.source, flow.target, new Set()).map((end) => ({
      ...flow, artifact_id: mergedFlowId(flow.artifact_id, end), source: end,
    }))
    : [flow]))
}

/** An activity's picture is read along the flows it draws, of the kinds its type's reading follows. */
export const activityReading: ReadPicture = (source, offer) => {
  const kinds = new Map(source.entities.map((entity) => [entity.artifact_id, entity.artifact_type]))
  return statedRelations({ ...source, connections: drawnActivityFlows(source.connections, (id) => kinds.get(id)) },
    offer?.follows ?? null)
}

/** Declare the activity reading: for the diagram page and for a portable file's reader alike. */
export const registerActivityReading = (): void => registerPictureReading('activity', activityReading)
