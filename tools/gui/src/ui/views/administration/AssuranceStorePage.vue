<script setup lang="ts">
/**
 * Deployment › Assurance store: the store's settings that hold in every engagement, for system
 * administrators. How far it is read over plain HTTP, and the items that record no engagement.
 */
import AssuranceTransportCard from '../../components/administration/AssuranceTransportCard.vue'
import UnassignedAssuranceCard from '../../components/administration/UnassignedAssuranceCard.vue'
</script>

<template>
  <div class="assurance-store">
    <h1 class="page-title">
      Assurance store
    </h1>
    <p class="page-lead">
      One assurance store serves every engagement on this server. What is set here holds for all of them.
    </p>
    <AssuranceTransportCard />
    <UnassignedAssuranceCard />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.assurance-store { display: flex; flex-direction: column; gap: 12px; max-width: 760px; }
</style>
