<script setup lang="ts">
// What stands where a diagram's picture would be while there is none to show: it is being drawn, drawing
// it failed, or nothing was drawn.
defineProps<{ loading: boolean; error: string | null }>()
</script>

<template>
  <div
    class="no-img"
    :class="{ 'err-txt': !loading && error !== null }"
  >
    {{ loading ? 'Rendering SVG…' : error ?? 'No diagram rendered.' }}
  </div>
</template>

<style scoped>
.no-img { padding: 60px 40px; text-align: center; color: var(--on-paper); font-size: 13px; }
.err-txt { color: var(--danger); }
</style>
