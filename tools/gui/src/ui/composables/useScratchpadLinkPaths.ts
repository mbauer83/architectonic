/**
 * The path each link of a scratchpad is drawn along: routed round the other notes once the pad is at
 * rest (`scratchpadLinkRouting`, `useRoutesAtRest`), its side-to-side curve while a note moves.
 */
import { computed, type Ref } from 'vue'
import type { Area, Link } from '../../domain/schemas/scratchpads'
import { linkMidpoint, linkPath, type NoteBox, type Point } from './scratchpadLinkGeometry'
import { routedLinkPaths } from './scratchpadLinkRouting'
import { useRoutesAtRest } from './useRoutesAtRest'

interface Sources {
  readonly links: Ref<readonly Link[]>
  readonly areas: Ref<readonly Area[]>
  readonly noteIds: Ref<readonly string[]>
  readonly positionOf: (id: string) => Point
  readonly rectOf: (id: string) => { x: number; y: number; w: number; h: number }
  readonly box: NoteBox
  /** Whether a link carries a decoration at its source and at its target. */
  readonly decoratedOf: (link: Link) => readonly [boolean, boolean]
}

export function useScratchpadLinkPaths({ links, areas, noteIds, positionOf, rectOf, box, decoratedOf }: Sources) {
  const placement = computed(() => [
    noteIds.value.map((id) => `${id}:${Math.round(positionOf(id).x)}:${Math.round(positionOf(id).y)}`).join('|'),
    areas.value
      .map((area) => `${area.id}:${Object.values(rectOf(area.id)).map(Math.round).join(',')}:${area.label}`)
      .join('|'),
    links.value.map((link) => `${link.id}:${link.source}>${link.target}:${decoratedOf(link).join(',')}`).join('|'),
  ].join('#'))
  const routed = useRoutesAtRest(placement, () => routedLinkPaths(
    new Map(noteIds.value.map((id) => [id, positionOf(id)])),
    links.value.map((link) => ({
      id: link.id, source: link.source, target: link.target, decorated: decoratedOf(link),
    })),
    areas.value.map((area) => ({ id: area.id, rect: rectOf(area.id), label: area.label })),
    box,
  ))
  return {
    pathOf: (link: Link): string =>
      routed()?.get(link.id)?.path ?? linkPath(positionOf(link.source), positionOf(link.target), box),
    midpointOf: (link: Link): Point =>
      routed()?.get(link.id)?.middle ?? linkMidpoint(positionOf(link.source), positionOf(link.target), box),
  }
}
