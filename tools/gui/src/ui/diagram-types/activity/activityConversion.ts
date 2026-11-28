/**
 * Making a decision a switch (AC-12, sketch `03-04-branch`): the same question asked once, an arm per case. The switch
 * takes the decision's place — its lane, the flows into it, its note, its groupings — and each arm becomes a case
 * labelled with that arm's words; nothing is invented where an arm has none. One step: the flows into the decision
 * and its arms are let go first (a step has one way on), then the switch is made, its note moved over,
 * then the decision — by then out of the flow — is removed, so no join is made where it stood.
 */
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand, PartEnd } from '../../../ports/diagramWriteBodies'
import type { CanvasSession } from '../../lib/structureCanvases'
import { ARMS, FLOWS } from './activityContent'

const NOTE_OF = 'step-note-of'

/** An arm's words as a case label: its own label or condition (an else-if), else the decision's label for it. */
const caseLabel = (decision: StructureNode, arm: StructureLink): string => {
  const words = [arm.fields?.['label'], arm.fields?.['condition'],
    arm.connection === 'step-then' ? decision.fields['then_label'] : null,
    arm.connection === 'step-else' ? decision.fields['else_label'] : null]
  const said = words.find((one) => typeof one === 'string' && one.trim() !== '')
  return typeof said === 'string' ? said : ''
}

/** The arms in the order the switch lists its cases: then, each else-if, else. */
const ORDER: readonly string[] = ['step-then', 'step-elseif', 'step-else']

/** The decision's ends the switch takes over as they are: its lane, the groupings it is in, the flows into it. */
const takenOver = (decision: StructureNode, links: readonly StructureLink[], node: string): readonly PartEnd[] =>
  links.filter((link) => link.connection !== NOTE_OF && !ARMS.includes(link.connection))
    .map((link, index): PartEnd => link.source === decision.id
      ? { connection: link.connection, node: link.target, link: `${node}-out${index}` }
      : { connection: link.connection, node: link.source, link: `${node}-in${index}`, direction: 'in' })

export const switchFrom = (session: CanvasSession, decision: StructureNode): readonly PartCommand[] => {
  const node = session.mint('switch')
  const touching = session.content.links.filter((link) => link.source === decision.id || link.target === decision.id)
  const arms = [...touching.filter((link) => link.source === decision.id && ARMS.includes(link.connection))]
    .sort((one, two) => ORDER.indexOf(one.connection) - ORDER.indexOf(two.connection))
  const cases = arms.map((arm, index) => ({ arm, link: `${node}-case${index + 1}` }))
  // Only the flows are let go first: the lane, a grouping and a note must keep one step each, so those stay with the
  // decision until it is removed, the switch having been given its own.
  const flows = touching.filter((link) => FLOWS.includes(link.connection))
  const labelled = cases.flatMap(({ arm, link }): PartCommand[] => {
    const label = caseLabel(decision, arm)
    return label ? [{ op: 'diagram.part.edit', node: link, fields: { label } }] : []
  })
  const notes = touching.filter((link) => link.connection === NOTE_OF).map((link): PartCommand => ({
    op: 'diagram.part.move', node: link.source,
    ends: [{ connection: NOTE_OF, node, link: `${link.source}-of-${node}` }],
  }))
  return [
    ...flows.map((link): PartCommand => ({ op: 'diagram.part.disconnect', link: link.id })),
    { op: 'diagram.part.create', node, kind: 'switch',
      fields: { expression: typeof decision.fields['condition'] === 'string' ? decision.fields['condition'] : '' },
      ends: [...takenOver(decision, touching, node),
        ...cases.map(({ arm, link }): PartEnd => ({ connection: 'step-case', node: arm.target, link }))] },
    ...labelled,
    ...notes,
    { op: 'diagram.part.remove', node: decision.id },
  ]
}
