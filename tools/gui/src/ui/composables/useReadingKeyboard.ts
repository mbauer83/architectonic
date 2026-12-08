import { watch, type Ref } from 'vue'
import type { Extent } from '../../domain/layout/geometry'
import { readingKeydown, readingStops, type DescribeElement, type ReadingStop } from '../lib/readingKeyboard'

/**
 * Reading a diagram without a pointer (B97), on the diagram page: the keys of `readingKeyboard`, with the
 * stops rebuilt whenever the picture's elements are resolved again.
 */
export function useReadingKeyboard(options: {
  host: Ref<HTMLElement | null>
  nodeElements: Ref<ReadonlyMap<string, readonly Element[]>>
  describe: DescribeElement
  selectedIds: Ref<readonly string[]>
  select: (id: string, additive: boolean) => void
  clear: () => void
  frame: () => void
  reveal: (box: Extent) => void
  enabled: Ref<boolean>
}) {
  let stops: ReadingStop[] = []

  watch(options.nodeElements, (nodes) => { stops = readingStops(nodes, options.describe) }, { flush: 'post' })

  const onKeydown = readingKeydown({
    stops: () => stops,
    enabled: () => options.enabled.value,
    hasSelection: () => options.selectedIds.value.length > 0,
    select: options.select,
    clear: options.clear,
    frame: options.frame,
    reveal: options.reveal,
    leave: () => options.host.value?.focus({ preventScroll: true }),
  })

  return { onKeydown }
}
