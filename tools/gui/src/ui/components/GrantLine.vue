<script setup lang="ts">
/**
 * One role, held at one place, in words: *Writer* on the space *Storefront*, given directly or through a
 * group, with its end.
 */
import { computed } from 'vue'
import type { Grant } from '../../domain/schemas/access'
import { roleName } from '../../domain/accessRoles'
import { shownDay } from '../../domain/posixTime'

const props = defineProps<{ grant: Grant, throughGroup?: boolean }>()

const place = computed(() => {
  const { engagement, space } = props.grant
  if (engagement === null) return space === null ? 'the whole deployment' : `the space ${space}, all engagements`
  return space === null ? engagement : `the space ${space} in ${engagement}`
})
const how = computed(() => [
  props.throughGroup === true ? 'through a group' : 'directly',
  props.grant.expires_at === null ? 'no end' : `until ${shownDay(props.grant.expires_at)}`,
].join(' · '))
</script>

<template>
  <span class="grant-line">
    <span><strong>{{ roleName(grant.role) }}</strong> on <strong>{{ place }}</strong></span>
    <span class="grant-line__how">{{ how }}</span>
  </span>
</template>

<style scoped>
.grant-line { display: flex; justify-content: space-between; gap: 16px; }
.grant-line__how { color: var(--muted); white-space: nowrap; }
</style>
