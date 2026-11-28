/**
 * Whether a connection may be drawn between two nodes, answered from the facets a connect can break (plan §3.3):
 * the pairs it is permitted between, the kinds its ends must be compatible in, that it closes no cycle, and that its
 * target has no other. The chooser lists the permitted connections first and the refused ones, with these reasons,
 * collapsed at the bottom (OD-chooser). The server applies the same facets (`_checks_ends.py`) to the step and
 * refuses what breaks one, so a reason missed here is still refused there; module rules are never mirrored.
 *
 * Names no diagram type: kinds, fields and connections arrive in the served declaration.
 */
import type { DiagramStructure, StructureFacet } from './schemas/diagramStructure'
import { multiplicityProblem, parseMultiplicity } from './multiplicity'
import type { StructureContent, StructureNode } from './structureOffers'

type Facet<Name extends StructureFacet['facet']> = Extract<StructureFacet, { readonly facet: Name }>

const facetsOf = <Name extends StructureFacet['facet']>(structure: DiagramStructure, name: Name, connection: string) =>
  structure.facets.filter((facet): facet is Facet<Name> => facet.facet === name && 'connection' in facet
    && facet.connection === connection)

/** Whether `target` reaches `source` along `connection` already: drawing source → target would close the cycle. */
const reaches = (content: StructureContent, connection: string, from: string, to: string): boolean => {
  const seen = new Set<string>()
  const walk = (at: string): boolean => {
    if (at === to) return true
    if (seen.has(at)) return false
    seen.add(at)
    return content.links.some((link) => link.connection === connection && link.source === at && walk(link.target))
  }
  return walk(from)
}

/** Why a `connection` from `source` to `target` is not possible; null where it is. `named` names a node. */
export const connectRefusal = (
  content: StructureContent, structure: DiagramStructure, connection: string, source: StructureNode,
  target: StructureNode, named: (node: StructureNode) => string,
): string | null => {
  const permitted = facetsOf(structure, 'permitted-end', connection)
  if (permitted.length && !permitted.some((facet) => facet.pairs.some(([from, to]) =>
    from === source.kind && to === target.kind))) return 'not drawn between these two'
  for (const facet of facetsOf(structure, 'kind-compatibility', connection)) {
    const [from, to] = [source, target].map((node) => {
      const value = node.fields[facet.field]
      return typeof value === 'string' ? value.toLowerCase() : ''
    })
    // As the server: a pair is judged only where both ends state the field.
    if (from && to && !facet.permits.some(([one, other]) => one === from && other === to)) {
      return `not from a ${from} to a ${to}`
    }
  }
  if (facetsOf(structure, 'acyclic', connection).length
    && (source.id === target.id || reaches(content, connection, target.id, source.id))) {
    return source.id === target.id ? 'not from a node to itself' : 'it would close a cycle'
  }
  const other = facetsOf(structure, 'exclusive-target', connection).length
    ? content.links.find((link) => link.connection === connection && link.target === target.id) : undefined
  const holder = other ? content.nodes.find((node) => node.id === other.source) : undefined
  return holder ? `${named(target)} already belongs to ${named(holder)}` : null
}

/**
 * Why a connection's end may not state `text` as its multiplicity `field`; null where it may (an empty text clears
 * it). The grammar first (`n`, `n..m`, `n..*`, `*`), then the declared bound on that end (`end-multiplicity`: a
 * composition's whole is at most one) — refused while typing, as the server refuses it on the step.
 */
export const endMultiplicityRefusal = (
  structure: DiagramStructure, connection: string, field: string, text: string,
): string | null => {
  if (!text.trim()) return null
  const problem = multiplicityProblem(text)
  if (problem) return `‘${text.trim()}’ is not a multiplicity. ${problem}.`
  const bounds = parseMultiplicity(text)
  const bound = facetsOf(structure, 'end-multiplicity', connection).find((facet) => facet.field === field)
  return bound && bounds && (bounds.upper === null || bounds.upper > bound.upper_at_most)
    ? `‘${text.trim()}’ is more than this end may be: at most ${bound.upper_at_most}.` : null
}
