import { computed, onUnmounted, ref, type Ref } from 'vue'
import { DEFAULT_REACH, reachOf, type Reach, type ReadingRelation } from '../../domain/diagramReading'
import { onReducedMotionChange, readerPrefersReducedMotion } from '../lib/motionPreference'
import { rememberFlag, rememberedFlag } from '../lib/rememberedFlag'
import { STORAGE_KEYS } from '../lib/applicationStorage'

/** The flow toggles are remembered per browser: a reader who wants one on wants it on everywhere. */
const FLOW_KEY = STORAGE_KEYS.readingFlow
const WHOLE_KEY = STORAGE_KEYS.readingWholeFlow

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
  /** Whether the surface offers the flow on every relation while nothing is selected; a diagram page does. */
  wholeOffered?: Readonly<Ref<boolean>>
}) {
  const { focus, relations } = options
  const reach = ref<Reach>(DEFAULT_REACH)
  const flowOn = ref(rememberedFlag(FLOW_KEY) ?? false)
  // Off unless the reader turned it on: a picture that moves everywhere is not what a diagram opens as.
  const wholeOn = ref(rememberedFlag(WHOLE_KEY) ?? false)
  const reducedMotion = ref(readerPrefersReducedMotion())
  onUnmounted(onReducedMotionChange((reduced) => { reducedMotion.value = reduced }))
  // A reader who asked for less motion is offered no flow at all, and nothing is drawn in its place: the
  // arrowheads carry the direction (owner, 2026-12-12). What the toggles remember is kept for another browser.
  const flowOffered = computed(() => (options.flowOffered?.value ?? true) && !reducedMotion.value)
  const wholeFlowOffered = computed(() => flowOffered.value && (options.wholeOffered?.value ?? false))

  const reading = computed(() => focus.value.length > 0)
  const reached = computed(() => reachOf(focus.value, relations.value, reach.value, options.ends?.value))

  const flowShown = computed(() => flowOn.value && flowOffered.value)
  const wholeShown = computed(() => wholeOn.value && wholeFlowOffered.value)
  /** Whether the flow is shown on every relation the picture draws: switched on, and nothing selected. */
  const whole = computed(() => wholeShown.value && !reading.value)
  /**
   * The relations whose flow is shown, by id: what a selection reaches while the flow toggle is on, every
   * relation drawn while nothing is selected and the whole-diagram flow is on; null otherwise. Selecting
   * narrows the whole diagram's flow to the selection's reach, and clearing it returns to the whole.
   */
  const flow = computed((): ReadonlyMap<string, ReadingRelation> | null => {
    if (whole.value) {
      return new Map(relations.value.map((relation): [string, ReadingRelation] => [relation.id, relation]))
    }
    return (flowShown.value || wholeShown.value) && reading.value
      ? new Map(relations.value.flatMap((relation): [string, ReadingRelation][] =>
        (reached.value.relations.has(relation.id) ? [[relation.id, relation]] : [])))
      : null
  })

  return {
    reach, reading, reached, flow, whole,
    /** Whether a flow toggle is offered: the picture can show one, and the reader has not asked for less motion. */
    flowOffered,
    /** Whether the switch for the flow on every relation is offered: as `flowOffered`, where the surface has one. */
    wholeFlowOffered,
    flowOn: flowShown,
    wholeFlowOn: wholeShown,
    /** Switch the flow on every relation on or off. */
    toggleWholeFlow: () => {
      wholeOn.value = !wholeOn.value
      rememberFlag(WHOLE_KEY, wholeOn.value)
    },
    /** Latch the flow on or off. Unavailable where no flow is offered, as under reduced motion. */
    toggleFlow: () => {
      if (!flowOffered.value) return
      flowOn.value = !flowOn.value
      rememberFlag(FLOW_KEY, flowOn.value)
    },
  }
}
