import { computed, onUnmounted, ref, type Ref } from 'vue'
import { DEFAULT_REACH, reachOf, type Reach, type ReadingRelation } from '../../domain/diagramReading'
import { onReducedMotionChange, readerPrefersReducedMotion } from '../lib/motionPreference'
import { rememberFlag, rememberedFlag } from '../lib/rememberedFlag'
import { STORAGE_KEYS } from '../lib/applicationStorage'

/** The flow toggle is remembered per browser: a reader who wants it on wants it on everywhere. */
const FLOW_KEY = STORAGE_KEYS.readingFlow

/**
 * A reading of a picture of relations: what a focus reaches along them, and whether that is shown as flow.
 *
 * The part of the diagram reader (B97) that no surface owns. A surface says what is in focus and which
 * relations its picture draws; this walks them as far as the reach says (`reachOf`), holds the reach
 * and the latching flow toggle, and follows the reader's motion preference. How the picture is marked
 * is the surface's: a rendered diagram is painted (`useDiagramReader`), a graph canvas draws a flow
 * path per relation (`useGraphFlow`).
 */
export function useReading(options: {
  /** What is being read: the selected elements, empty when nothing is. */
  focus: Readonly<Ref<readonly string[]>>
  /** The relations the picture draws. */
  relations: Readonly<Ref<readonly ReadingRelation[]>>
  /** Elements a walk arrives at and does not go on from; none where every element is a way through. */
  ends?: Readonly<Ref<ReadonlySet<string>>>
  /** Whether the picture can show a flow at all; where it cannot, none is shown whatever the toggle remembers. */
  flowOffered?: Readonly<Ref<boolean>>
}) {
  const { focus, relations } = options
  const flowOffered = computed(() => options.flowOffered?.value ?? true)
  const reach = ref<Reach>(DEFAULT_REACH)
  const flowOn = ref(rememberedFlag(FLOW_KEY) ?? false)
  const reducedMotion = ref(readerPrefersReducedMotion())
  onUnmounted(onReducedMotionChange((reduced) => { reducedMotion.value = reduced }))

  const reading = computed(() => focus.value.length > 0)
  const reached = computed(() => reachOf(focus.value, relations.value, reach.value, options.ends?.value))

  /** The relations whose flow is shown, by id; null while the toggle is off or nothing is read. */
  const flowShown = computed(() => flowOn.value && flowOffered.value)
  const flow = computed((): ReadonlyMap<string, ReadingRelation> | null => (flowShown.value && reading.value
    ? new Map(relations.value.flatMap((relation): [string, ReadingRelation][] =>
      (reached.value.relations.has(relation.id) ? [[relation.id, relation]] : [])))
    : null))

  return {
    reach, reading, reached, flow,
    flowOn: flowShown,
    reducedMotion: computed(() => reducedMotion.value),
    /** Latch the flow on or off. Unavailable under reduced motion, where the arrowheads carry direction. */
    toggleFlow: () => {
      if (reducedMotion.value) return
      flowOn.value = !flowOn.value
      rememberFlag(FLOW_KEY, flowOn.value)
    },
  }
}
