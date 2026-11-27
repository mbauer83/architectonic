<script setup lang="ts">
/**
 * On a diagram whose type is edited on its canvas but whose body was written by hand (CC-L4): the canvas would
 * replace the body, so it is not offered, and *Edit* is not shown; *Lay out automatically…* in the header gives the
 * body up for a generated one, which the canvas then edits. Separate from `DiagramHandDrawnNotice`, which is shown
 * while editing an arranged diagram whose picture is kept by hand.
 */
</script>

<template>
  <p
    class="canvas-withheld"
    role="note"
    data-testid="canvas-withheld"
  >
    This diagram's body was written by hand. The canvas would replace it, so it is not offered here.
    <em>Lay out automatically…</em> gives it up for a generated body, edited on the canvas.
  </p>
</template>

<style scoped>
.canvas-withheld { margin: 0 0 8px; padding: 6px 10px; border-left: 3px solid var(--accent); color: var(--muted); }
</style>
