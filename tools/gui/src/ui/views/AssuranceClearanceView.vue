<script setup lang="ts">
/**
 * Where a reader who is not cleared for the assurance store lands instead of an assurance page: the
 * status banner, which tells them to ask a system administrator for clearance.
 */
import AssuranceStoreStatus from '../components/AssuranceStoreStatus.vue'
</script>

<template>
  <div class="clearance-page">
    <h1 class="clearance-title">
      Assurance
    </h1>
    <AssuranceStoreStatus />
  </div>
</template>

<style scoped>
.clearance-page { max-width: 760px; margin: 24px auto; padding: 0 16px; }
.clearance-title { font-size: 20px; font-weight: 600; margin: 0 0 16px; }
</style>
