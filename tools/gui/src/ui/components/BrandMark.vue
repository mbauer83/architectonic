<script setup lang="ts">
/**
 * The product's mark: a round arch of two piers and three stones a side, its keystone in the accent colour.
 *
 * The stones take the surrounding text colour, so the mark follows whatever bar it sits on; the keystone keeps
 * the accent that reads on the dark navigation bar. It is decoration beside the product's name, never its only
 * label, so it is hidden from assistive technology. The same drawing is the favicon (`public/favicon.svg`) and the
 * README's figure (`docs/media/logo-mark.svg`).
 */
defineProps<{ size?: number }>()
</script>

<template>
  <svg
    class="brand-mark"
    :width="size ?? 22"
    :height="size ?? 22"
    viewBox="8 9 48 49"
    aria-hidden="true"
    focusable="false"
  >
    <path d="M10.0 34.0 A22 22 0 0 1 13.74 21.72 L23.47 28.79 A10 10 0 0 0 22.0 34.0 Z" />
    <path d="M14.68 20.43 A22 22 0 0 1 24.45 13.34 L28.16 24.77 A10 10 0 0 0 24.41 27.49 Z" />
    <path d="M54.0 34.0 A22 22 0 0 0 50.26 21.72 L40.53 28.79 A10 10 0 0 1 42.0 34.0 Z" />
    <path d="M49.32 20.43 A22 22 0 0 0 39.55 13.34 L35.84 24.77 A10 10 0 0 1 39.59 27.49 Z" />
    <rect
      x="10"
      y="36"
      width="12"
      height="20"
    />
    <rect
      x="42"
      y="36"
      width="12"
      height="20"
    />
    <path
      class="brand-mark__key"
      d="M25.35 10.94 L38.65 10.94 L34.32 24.27 A10 10 0 0 0 29.68 24.27 Z"
    />
  </svg>
</template>

<style scoped>
.brand-mark { fill: currentColor; flex-shrink: 0; }
.brand-mark__key { fill: #60a5fa; }
</style>
