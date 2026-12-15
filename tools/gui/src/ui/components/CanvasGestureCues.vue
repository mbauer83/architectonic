<script setup lang="ts">
/**
 * What a press or a drop on the canvas is about to do, shown where it will happen and at screen size
 * whatever the zoom: the side of an element's edge band under the pointer, lit blue because a drag from
 * it draws a relation (01·10, 03·8); the box or element an element being moved would land in, lit
 * with words — "Into Business", "Nest in …" (03·9), a shape that would refuse it not lit; and while a relation
 * is drawn, a line from where it was pressed to the pointer, the element under the pointer outlined with words
 * saying whether it may be joined — "Connect to …", or that no relationship runs from the one to the other.
 */
import { computed } from 'vue'
import { sideOf } from '../../domain/layout/edgeBand'
import type { Connecting, HoveredSide } from '../composables/useContentGestures'
import type { LitTarget } from '../composables/useDropFeedback'
import type { ConnectVerdict } from '../composables/useCanvasRelation'

const props = defineProps<{
  side: HoveredSide | null; lit: LitTarget | null
  connecting?: (Connecting & { readonly verdict: ConnectVerdict | null; readonly words: string | null }) | null
}>()

/** The lit side as a bar on screen. */
const bar = computed(() => {
  const hovered = props.side
  if (!hovered) return null
  const [from, to] = sideOf(hovered.at, hovered.side)
  const across = from.x === to.x
  return {
    left: `${from.x - (across ? 2 : 0)}px`, top: `${from.y - (across ? 0 : 2)}px`,
    width: across ? '4px' : `${to.x - from.x}px`, height: across ? `${to.y - from.y}px` : '4px',
  }
})
</script>

<template>
  <template v-if="connecting">
    <svg
      class="cue-connecting"
      data-testid="connect-cue"
      aria-hidden="true"
    >
      <line
        class="cue-band"
        data-testid="connect-band"
        :x1="connecting.from.x"
        :y1="connecting.from.y"
        :x2="connecting.to.x"
        :y2="connecting.to.y"
      />
      <circle
        class="cue-anchor"
        :cx="connecting.from.x"
        :cy="connecting.from.y"
        r="3"
      />
    </svg>
    <template v-if="connecting.target">
      <div
        class="cue-drop"
        :class="`cue-${connecting.verdict}`"
        data-testid="connect-target"
        :data-verdict="connecting.verdict"
        :style="{
          left: `${connecting.target.at.left - 3}px`, top: `${connecting.target.at.top - 3}px`,
          width: `${connecting.target.at.right - connecting.target.at.left + 6}px`,
          height: `${connecting.target.at.bottom - connecting.target.at.top + 6}px`,
        }"
      />
      <span
        class="cue-words"
        :class="`cue-${connecting.verdict}`"
        data-testid="connect-target-words"
        :style="{ left: `${connecting.to.x + 12}px`, top: `${connecting.to.y + 12}px` }"
      >{{ connecting.words }}</span>
    </template>
  </template>
  <div
    v-if="bar"
    class="cue-side"
    data-testid="edge-side"
    :data-side="side?.side"
    :style="bar"
  />
  <template v-if="lit">
    <div
      class="cue-drop"
      data-testid="drop-target"
      :style="{
        left: `${lit.at.left - 3}px`, top: `${lit.at.top - 3}px`,
        width: `${lit.at.right - lit.at.left + 6}px`, height: `${lit.at.bottom - lit.at.top + 6}px`,
      }"
    />
    <span
      class="cue-words"
      data-testid="drop-target-words"
      :style="{ left: `${lit.at.left + 4}px`, top: `${lit.at.top + 4}px` }"
    >{{ lit.words }}</span>
  </template>
</template>

<style scoped>
/* Drawn on the paper's colours, fixed like the paper, and never in the way of a press. */
.cue-side, .cue-drop, .cue-words, .cue-connecting { position: fixed; pointer-events: none; z-index: 5; }
.cue-connecting { inset: 0; width: 100vw; height: 100vh; overflow: visible; }
.cue-band { stroke: var(--paper-accent); stroke-width: 1.5px; stroke-dasharray: 5 3; }
.cue-anchor { fill: var(--paper-accent); }
.cue-side { background: var(--paper-accent); border-radius: 2px; }
.cue-drop {
  border: 2px dashed var(--paper-accent); border-radius: 4px; background: var(--paper-accent-soft);
}
.cue-words {
  padding: 1px 6px; border: 1px solid var(--paper-accent); border-radius: 3px; background: var(--paper);
  color: var(--paper-accent); font: 600 11px system-ui, sans-serif; white-space: nowrap;
}
/* A shape that refuses the relation is outlined and tinted, never filled: what it holds stays in sight and may be
   the end the reader means. */
.cue-drop.cue-refuses { border-color: var(--paper-error); background: var(--paper-error-tint); }
.cue-words.cue-refuses { border-color: var(--paper-error); color: var(--paper-error-text); }
</style>
