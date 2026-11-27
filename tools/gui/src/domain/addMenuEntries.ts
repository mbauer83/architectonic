/**
 * The add menu at a place, from the served declaration (owner 2026-11-27): only what is valid there, each entry
 * one undoable step; where a prerequisite is missing, the entry creates it together with the thing asked for.
 * Nothing refused is listed, and no entry is disabled.
 */
import type { DiagramStructure } from './schemas/diagramStructure'
import type { StructureContent } from './structureOffers'
import { missingPrerequisite, placedIn, placementOffers, startingCount } from './structureOffers'
import { type AddEntry, type MintId, createIn, creationEntry, kindWords } from './partCommands'

const capitalised = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1)

const countOf = (content: StructureContent, kind: string): number =>
  content.nodes.filter((node) => node.kind === kind).length

/** What may be created at `container` (null: the paper), in the declaration's order of kinds. */
export const addEntries = (
  content: StructureContent, structure: DiagramStructure, container: string | null, mint: MintId,
): readonly AddEntry[] => {
  const holder = container === null ? null : content.nodes.find((node) => node.id === container) ?? null
  const offered = placementOffers(content, structure, container)
  const belowMinimum = (kind: string) => startingCount(structure, kind) > countOf(content, kind) + 1
  const direct = offered.map((kind): AddEntry => holder === null && belowMinimum(kind)
    ? creationEntry(structure, kind, countOf(content, kind), mint)
    : { kind, label: `${capitalised(kindWords(kind))} here`, commands: [createIn(structure, kind, holder, mint)] })
  if (holder !== null) return direct
  const withPrerequisite = [...structure.kinds].sort().flatMap((kind): AddEntry[] => {
    const need = offered.includes(kind) ? null : missingPrerequisite(content, structure, kind)
    return need !== null && offered.includes(need.kind) && placedIn(structure, need.kind).includes(kind)
      ? [creationEntry(structure, need.kind, countOf(content, need.kind), mint, kind)] : []
  })
  return [...direct, ...withPrerequisite]
}
