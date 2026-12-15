import { watch, type Ref } from 'vue'
import type { Extent } from '../../domain/layout/geometry'
import type { Lines } from '../lib/connectionLines'
import {
  readingKeydown, readingStops, relationStops, type AnnouncedRelation, type DescribeElement, type ReachedLine,
  type ReadingStop,
} from '../lib/readingKeyboard'

/**
 * Reading a diagram without a pointer (B97), on the diagram page: the keys of `readingKeyboard`, with the
 * stops rebuilt whenever the picture's elements and lines are resolved again — the elements, then the lines a
 * press selects a relation by (`relationStops`), as a portable file's reader reaches them.
 */
export function useReadingKeyboard<C extends AnnouncedRelation>(options: {
  host: Ref<HTMLElement | null>
  nodeElements: Ref<ReadonlyMap<string, readonly Element[]>>
  /** The lines a press selects a relation by, each with its relation. */
  relationLines: Ref<Lines<C>>
  describe: DescribeElement
  /** Whether anything is selected: an element, a relation, or a part of an element. */
  hasSelection: Ref<boolean>
  select: (id: string, additive: boolean) => void
  /** Select the relation reached at a line, as a press on that line does. */
  selectLine: (reached: ReachedLine<C>) => void
  clear: () => void
  frame: () => void
  reveal: (box: Extent) => void
  enabled: Ref<boolean>
}) {
  let stops: ReadingStop[] = []
  let lineOf: ReadonlyMap<string, ReachedLine<C>> = new Map()

  watch([options.nodeElements, options.relationLines], ([nodes, lines]) => {
    const reached = relationStops(lines, nodes)
    stops = [...readingStops(nodes, options.describe), ...reached.stops]
    lineOf = reached.lineOf
  }, { flush: 'post' })

  const onKeydown = readingKeydown({
    stops: () => stops,
    enabled: () => options.enabled.value,
    hasSelection: () => options.hasSelection.value,
    select: (id, additive) => {
      const reached = lineOf.get(id)
      if (reached) options.selectLine(reached)
      else options.select(id, additive)
    },
    clear: options.clear,
    frame: options.frame,
    reveal: options.reveal,
    leave: () => options.host.value?.focus({ preventScroll: true }),
  })

  return { onKeydown }
}
