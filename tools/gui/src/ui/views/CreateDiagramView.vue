<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import DiagramCreateForm from '../components/DiagramCreateForm.vue'
import { diagramDetailRoute } from '../router/artifactRoutes'

const route = useRoute()
const router = useRouter()
</script>

<template>
  <div class="layout">
    <div class="page-header">
      <button
        class="back-link"
        @click="router.back()"
      >
        ← Back
      </button>
      <h1 class="page-title">
        Create Diagram
      </h1>
    </div>
    <DiagramCreateForm
      :initial-type="(route.query.type as string | undefined)"
      @created="router.push(diagramDetailRoute($event))"
    />
  </div>
</template>

<style scoped>
.layout { max-width: 1200px; margin: 0 auto; }
.page-header { display: flex; align-items: center; gap: 16px; margin-bottom: 24px; }
.back-link { font-size: 13px; color: var(--muted); background: none; border: none; cursor: pointer; padding: 0; }
.back-link:hover { color: var(--text-2); }
.page-title { font-size: 20px; font-weight: 600; margin: 0; }
</style>
