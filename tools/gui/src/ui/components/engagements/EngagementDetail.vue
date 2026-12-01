<script setup lang="ts">
import type { Engagement } from '../../../domain/schemas/engagements'
import AwaitingMergeBanner from './AwaitingMergeBanner.vue'

defineProps<{ engagement: Engagement, administrators: string, busy: boolean }>()
const emit = defineEmits<{ close: [], check: [] }>()
</script>

<template>
  <aside
    id="engagement-detail"
    class="card engagement-detail"
    data-testid="engagement-detail"
  >
    <header>
      <h2>{{ engagement.name }}</h2>
      <button
        type="button"
        class="btn btn--small"
        aria-label="Close engagement detail"
        @click="emit('close')"
      >
        ×
      </button>
    </header>
    <AwaitingMergeBanner
      v-if="engagement.awaiting_merge"
      :awaiting="engagement.awaiting_merge"
      :busy="busy"
      @check="emit('check')"
    />
    <dl class="facts">
      <dt>Access</dt>
      <dd v-if="engagement.pending_upgrade">
        Waiting for its upgrade
      </dd>
      <dd v-else>
        <a :href="engagement.address">{{ engagement.address }}</a>
        <span v-if="engagement.read_only && !engagement.awaiting_merge"> · read only</span>
      </dd>
      <template v-if="engagement.source">
        <dt>Source</dt>
        <dd>{{ engagement.source }}</dd>
      </template>
      <dt>Format</dt>
      <dd>{{ engagement.format_contract ?? 'unrecorded' }}</dd>
      <dt>Spaces</dt>
      <dd>{{ engagement.spaces.join(', ') || 'none' }}</dd>
      <dt>Administrators</dt>
      <dd>{{ administrators }}</dd>
    </dl>
  </aside>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.engagement-detail { display: flex; flex-direction: column; gap: 10px; }
.engagement-detail header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.engagement-detail h2 { font-size: 16px; margin: 0; overflow-wrap: anywhere; }
.engagement-detail .facts { column-gap: 12px; overflow-wrap: anywhere; }
</style>
