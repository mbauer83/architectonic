<script setup lang="ts">
/** The glyph of one kind of element, as the type that owns the kind draws it (`canvasGlyphs`). */
import { computed } from 'vue'
import { glyphMarkupFor } from '../lib/canvasGlyphs'

const props = withDefaults(defineProps<{
  type: string
  x?: number
  y?: number
  size?: number
}>(), {
  x: 0,
  y: 0,
  size: 16,
})

const markup = computed(() => glyphMarkupFor(props.type))
</script>

<template>
  <svg
    xmlns="http://www.w3.org/2000/svg"
    :x="props.x"
    :y="props.y"
    :width="props.size"
    :height="props.size"
    viewBox="0 0 16 16"
    fill="none"
    stroke="currentColor"
    stroke-width="1.3"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <g v-html="markup" />
  </svg>
</template>
