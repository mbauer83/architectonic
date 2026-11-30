<script setup lang="ts">
/**
 * How an app comes to be listed among connected apps, in three steps; shown above the list of one's own
 * apps and above the deployment's list alike.
 */
const STEPS = [
  'The app asks, naming itself.',
  'You allow it on the consent page.',
  'It is listed here until it is disconnected.',
] as const
</script>

<template>
  <ol class="grant-steps">
    <li
      v-for="step in STEPS"
      :key="step"
    >
      {{ step }}
    </li>
  </ol>
</template>

<style scoped>
.grant-steps {
  display: flex; gap: 8px; list-style: none; counter-reset: grant-step; margin: 0 0 16px; padding: 0;
  font-size: 13px; color: var(--text-2);
}
.grant-steps li {
  counter-increment: grant-step; flex: 1; padding: 8px 12px; border: 1px solid var(--border); border-radius: 6px;
  background: var(--surface);
}
.grant-steps li::before { content: counter(grant-step) '. '; font-weight: 700; color: var(--accent); }
</style>
