<script setup lang="ts">
import type { Deactivated } from '../../../domain/schemas/accessAdministration'
import { shownWhen } from '../../../domain/posixTime'

defineProps<{ deactivated: Deactivated }>()
</script>

<template>
  <span
    class="chip chip--quiet"
    :title="`Engagement ${deactivated.engagement} was detached on ${shownWhen(deactivated.since)} UTC.`"
  >Deactivated</span>
</template>

<style scoped src="../../styles/accessPages.css"></style>
