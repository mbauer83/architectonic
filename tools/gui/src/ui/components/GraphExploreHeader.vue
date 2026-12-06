<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { entityDetailRoute } from '../router/artifactRoutes'

defineProps<{ rootId: string; viewpointSlug: string | null }>()
</script>

<template>
  <div class="canvas-header">
    <RouterLink
      v-if="rootId"
      :to="entityDetailRoute(rootId)"
      class="back-link"
    >
      ← Back to entity
    </RouterLink>
    <span class="canvas-title">Graph Explorer</span>
    <RouterLink
      v-if="viewpointSlug"
      :to="{ path: '/viewpoints/query', query: { slug: viewpointSlug } }"
      class="view-as-link"
      title="Re-present this saved viewpoint with a different presentation, without changing it"
    >
      View as… (unsaved)
    </RouterLink>
    <slot />
  </div>
</template>

<style scoped>
.canvas-header {
  display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 12px 16px;
  border-bottom: 1px solid var(--border); background: var(--surface);
}
.back-link { font-size: 13px; color: var(--muted); }
.back-link:hover { color: var(--text-2); }
.canvas-title { font-size: 14px; font-weight: 600; color: var(--text-2); margin-right: auto; }
.view-as-link {
  font-size: 12px; color: var(--indigo-text); text-decoration: none; border: 1px solid var(--indigo-border);
  border-radius: 6px; padding: 3px 9px; margin-right: 10px;
}
.view-as-link:hover { background: var(--indigo-soft); }
</style>
