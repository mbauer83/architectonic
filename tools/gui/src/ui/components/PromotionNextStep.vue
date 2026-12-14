<script setup lang="ts">
/**
 * What follows a promotion: it is on the enterprise working branch, not yet saved, and is saved and submitted for
 * review from Proposed changes.
 */
</script>

<template>
  <p
    class="result-next"
    data-testid="promotion-next-step"
  >
    The promotion is on the enterprise working branch and is not saved yet. Save it and submit it for
    review from <RouterLink to="/changes">
      Proposed changes
    </RouterLink>.
  </p>
</template>

<style scoped>
.result-next { margin-top: 14px; font-size: 13px; }
</style>
