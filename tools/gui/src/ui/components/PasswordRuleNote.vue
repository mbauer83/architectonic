<script setup lang="ts">
/**
 * The rule a new password is held to, as the server states it, shown under the field before anything is
 * typed: its length, then each further condition in the server's own words.
 */
import type { PasswordRule } from '../../domain/schemas/access'

defineProps<{ rule: PasswordRule }>()
</script>

<template>
  <span
    class="password-rule-note"
    data-testid="password-rule"
  >Between {{ rule.minimum_length }} and {{ rule.maximum_length }} characters.</span>
  <span
    v-for="condition in rule.conditions"
    :key="condition"
    class="password-rule-note"
    data-testid="password-condition"
  >{{ condition }}</span>
</template>

<style scoped>
.password-rule-note { font-size: 12px; color: var(--muted); }
</style>
