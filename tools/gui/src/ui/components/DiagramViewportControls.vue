<script setup lang="ts">
/**
 * The chrome that sits over a pan/zoom diagram viewport: the corner controls and the gesture hint.
 *
 * One copy, because the diagram detail view, the viewpoint view and the assurance panel had carried
 * the same markup and the same CSS three times over — which is how the fullscreen control would
 * have been added three times too.
 *
 * Purely presentational: it reports what was pressed and knows nothing about panning, fitting or
 * what is being viewed.
 *
 * **Glyph only, so the name has to be given rather than read.** With the words gone the accessible
 * name can no longer come from the text, and `title` alone does not reliably supply one — hence the
 * explicit `aria-label` on each. The tooltip still carries the words for a sighted reader.
 *
 * **The two glyphs differ in shape, not in direction.** Framing and fullscreen are both "make this
 * fill the space" ideas and both ⛶ and ⤢ are read as fullscreen in the wild, so a framing control
 * drawn with either would be the fullscreen control twice. ⊙ recentres — a target, not an arrow —
 * against ⤢/⤡ for entering and leaving. The pair that *does* differ only in direction is entering
 * versus leaving fullscreen, which is safe: they are states of one control and only ever one shows.
 */
import { computed, ref } from 'vue'
import { useCanvasHostKeys } from '../composables/useCanvasHostKeys'
import { useElementSize } from '../composables/useElementSize'
import { useEditingPreferences } from '../composables/useEditingPreferences'
import { zoomInKeyName } from '../lib/keyboardScheme'
import { BUTTON_STEP } from '../lib/pictureWindow'
import { ZOOM_WORDS } from '../lib/readingWords'
import type { ViewportZoom } from './viewportZoom'
import type { CreateWays } from '../lib/canvasCreateHint'
import CanvasCreateHint from './CanvasCreateHint.vue'

const props = defineProps<{
  /** The window's zoom, for the cluster at the bottom left (− 100 % + ⊙, sketch 01·1); none, no cluster. */
  zoom?: ViewportZoom
  /** Enter edit mode, which `E` asks for on the window; absent where it cannot be asked. */
  edit?: (() => void) | null
  /** Whether the view has been moved off its fitted framing, so a reset would do something. */
  isTransformed: boolean
  isFullscreen: boolean
  /** False where the document's permissions policy forbids fullscreen; the control is then absent
   *  rather than dead. */
  canFullscreen: boolean
  /** The gesture hint along the window's foot; none where the window says it elsewhere (the edit canvas's line). */
  hint?: string
  /** How the canvas in the window creates, said in its top-left corner; none where the window does not edit. */
  creates?: CreateWays | null
}>()

defineEmits<{ reset: []; 'toggle-fullscreen': [] }>()

const prefs = useEditingPreferences()
// The cluster's keys belong to the window it sits in: they are answered wherever its focus is inside it.
const controls = ref<HTMLElement | null>(null)
const host = computed(() => controls.value?.parentElement ?? null)
useCanvasHostKeys(host, () => props.zoom, () => props.edit ?? null)
const hintText = computed(() => (props.isFullscreen ? `${props.hint ?? ''} · Esc to exit` : props.hint ?? ''))
// The hint wraps rather than cut a word, so it can take more than one line; what sits above it in the bottom
// corners (the zoom cluster here, the overview beside) rises with it, through the window's own property.
const hintEl = ref<HTMLElement | null>(null)
useElementSize(() => hintEl.value, () => {
  host.value?.style.setProperty('--viewport-hint-height', `${hintEl.value?.offsetHeight ?? 0}px`)
})
const percent = computed(() => (props.zoom ? `${Math.round(props.zoom.scale.value * 100)}%` : ''))
</script>

<template>
  <div
    ref="controls"
    class="viewport-controls"
  >
    <button
      v-if="isTransformed"
      class="viewport-btn"
      title="Reset view"
      aria-label="Reset view"
      @click.stop="$emit('reset')"
    >
      ⊙
    </button>
    <!-- Last, so it keeps its place when Reset appears and disappears beside it. -->
    <button
      v-if="canFullscreen"
      class="viewport-btn"
      :title="isFullscreen ? 'Exit fullscreen (Esc)' : 'View fullscreen'"
      :aria-label="isFullscreen ? 'Exit fullscreen' : 'View fullscreen'"
      @click.stop="$emit('toggle-fullscreen')"
    >
      {{ isFullscreen ? '⤡' : '⤢' }}
    </button>
  </div>
  <div
    v-if="zoom"
    class="zoom-cluster"
    role="group"
    :aria-label="ZOOM_WORDS.group"
    data-testid="zoom-cluster"
  >
    <button
      type="button"
      :title="ZOOM_WORDS.out.title"
      :aria-label="ZOOM_WORDS.out.label"
      data-testid="zoom-out"
      @click.stop="zoom.zoomBy(1 / BUTTON_STEP)"
    >
      {{ ZOOM_WORDS.out.glyph }}
    </button>
    <output
      class="zoom-cluster__percent"
      data-testid="zoom-percent"
    >{{ percent }}</output>
    <button
      type="button"
      :title="ZOOM_WORDS.in.title(zoomInKeyName(prefs.scheme.value))"
      :aria-label="ZOOM_WORDS.in.label"
      data-testid="zoom-in"
      @click.stop="zoom.zoomBy(BUTTON_STEP)"
    >
      {{ ZOOM_WORDS.in.glyph }}
    </button>
    <button
      type="button"
      :title="ZOOM_WORDS.fit.title"
      :aria-label="ZOOM_WORDS.fit.label"
      data-testid="zoom-fit"
      @click.stop="zoom.fitWhole()"
    >
      {{ ZOOM_WORDS.fit.glyph }}
    </button>
  </div>
  <CanvasCreateHint
    v-if="creates"
    :ways="creates"
  />
  <!-- Wraps where the window is narrower than the hint: every word of it stays in view. -->
  <div
    v-if="hint"
    ref="hintEl"
    class="zoom-hint"
    data-testid="viewport-hint"
  >
    {{ hintText }}
  </div>
</template>

<style scoped src="./ViewportControls.css"></style>
