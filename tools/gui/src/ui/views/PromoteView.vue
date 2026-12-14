<script setup lang="ts">
import { computed, inject, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { modelServiceKey } from '../keys'
import EntitySelectionList from '../components/EntitySelectionList.vue'
import PromotionArtifactGroup from '../components/PromotionArtifactGroup.vue'
import PromotionLeavingRelations from '../components/PromotionLeavingRelations.vue'
import PromotionPlanSummary from '../components/PromotionPlanSummary.vue'
import PromotionNextStep from '../components/PromotionNextStep.vue'
import ActionButton from '../components/ActionButton.vue'
import { usePromotionWorkflow } from '../composables/usePromotionWorkflow'
import { artifactKindLabel } from '../composables/promotionShared'

const svc = inject(modelServiceKey)!
const route = useRoute()

const workflow = usePromotionWorkflow(svc, computed(() => route.query as Record<string, unknown>))

onMounted(() => {
  void workflow.initializeFromRoute()
})
onUnmounted(() => {
  workflow.cleanup()
})
</script>

<template>
  <div class="promote-view">
    <div class="page-header">
      <h1 class="page-title">
        Promote to Enterprise Repository
      </h1>
      <p class="page-sub">
        Build an explicit promotion set of entities, documents, and diagrams, review conflicts, then execute.
      </p>
    </div>

    <div class="steps">
      <div
        class="step"
        :class="{ active: workflow.step.value === 'pick', done: workflow.step.value !== 'pick' }"
      >
        1. Select root
      </div>
      <div class="step-arrow">
        ›
      </div>
      <div
        class="step"
        :class="{ active: workflow.step.value === 'review', done: workflow.step.value === 'execute' || workflow.step.value === 'done' }"
      >
        2. Curate set
      </div>
      <div class="step-arrow">
        ›
      </div>
      <div
        class="step"
        :class="{ active: workflow.step.value === 'execute' || workflow.step.value === 'done' }"
      >
        3. Execute
      </div>
    </div>

    <div
      v-if="workflow.step.value === 'pick'"
      class="card"
    >
      <h2 class="card-title">
        Select the first artifact to promote
      </h2>
      <p class="card-hint">
        Start with an entity, document, or diagram, then add anything else that belongs in the same promotion.
      </p>
      <div class="search-wrap">
        <input
          v-model="workflow.rootQuery.value"
          class="inp"
          placeholder="Search entities, documents, or diagrams…"
          @input="workflow.scheduleRootSearch"
          @blur="workflow.closeRootDropdown"
          @focus="() => { if (workflow.rootResults.value.length) workflow.showRootDropdown.value = true }"
        >
        <div
          v-if="workflow.showRootDropdown.value"
          class="dropdown"
        >
          <button
            v-for="artifact in workflow.rootResults.value"
            :key="artifact.artifact_id"
            class="dd-item"
            @mousedown.prevent="workflow.selectRoot(artifact)"
          >
            <span class="dd-name">{{ artifact.name }}</span>
            <span class="dd-type">{{ artifactKindLabel(artifact.record_type) }}</span>
            <span class="dd-id mono">{{ artifact.artifact_id }}</span>
          </button>
        </div>
      </div>
      <div
        v-if="workflow.selectedRoot.value"
        class="selected-artifact"
      >
        <span class="sel-label">Selected:</span>
        <span class="sel-name">{{ workflow.selectedRoot.value.name }}</span>
        <span class="artifact-kind-badge">{{ artifactKindLabel(workflow.selectedRoot.value.record_type) }}</span>
        <span class="sel-id mono">{{ workflow.selectedRoot.value.artifact_id }}</span>
      </div>
      <div class="step-actions">
        <button
          class="btn btn--primary"
          :disabled="!workflow.selectedRoot.value"
          @click="workflow.startPromotion"
        >
          Build promotion set →
        </button>
      </div>
      <p
        v-if="workflow.planQuery.errorMessage.value"
        class="error-msg"
      >
        {{ workflow.planQuery.errorMessage.value }}
      </p>
    </div>

    <!-- The set stays on screen while it is promoted, its button saying that it is working. -->
    <template v-if="workflow.step.value === 'review' || workflow.step.value === 'execute'">
      <div class="review-grid">
        <div class="card">
          <div class="plan-header">
            <div>
              <h2 class="card-title">
                Promotion set for <span class="mono">{{ workflow.selectedRoot.value?.name }}</span>
              </h2>
              <p class="card-hint card-hint--compact">
                Root {{ workflow.selectedRoot.value?.record_type }} · {{ workflow.totalSelectedArtifacts.value }} selected artifact{{ workflow.totalSelectedArtifacts.value === 1 ? '' : 's' }}
              </p>
            </div>
            <button
              class="btn btn--ghost"
              @click="workflow.restart"
            >
              ← Start over
            </button>
          </div>

          <div class="form-row">
            <label class="section-title">Add Artifacts</label>
            <div class="search-wrap">
              <input
                v-model="workflow.addQuery.value"
                class="inp"
                placeholder="Search entities, documents, or diagrams…"
                @input="workflow.scheduleAddSearch"
                @blur="workflow.closeAddDropdown"
                @focus="() => { if (workflow.addResults.value.length) workflow.showAddDropdown.value = true }"
              >
              <div
                v-if="workflow.showAddDropdown.value"
                class="dropdown"
              >
                <button
                  v-for="artifact in workflow.addResults.value"
                  :key="artifact.artifact_id"
                  class="dd-item"
                  @mousedown.prevent="workflow.addArtifact(artifact)"
                >
                  <span class="dd-name">{{ artifact.name }}</span>
                  <span class="dd-type">{{ artifactKindLabel(artifact.record_type) }}</span>
                  <span class="dd-id mono">{{ artifact.artifact_id }}</span>
                </button>
              </div>
            </div>
          </div>

          <div
            v-if="workflow.includedEntities.value.length"
            class="form-row"
          >
            <label class="section-title">Included Entities ({{ workflow.includedEntities.value.length }})</label>
            <EntitySelectionList
              :rows="workflow.selectionRows.value"
              :candidate-connections="[]"
              :included-entity-ids="[...workflow.includedEntityIds.value]"
              :included-connection-ids="[]"
              :related-entities-by-id="workflow.relatedEntitiesById.value"
              :expanded-connection-entity-ids="[]"
              :expanded-related-entity-ids="[...workflow.expandedRelatedEntityIds.value]"
              connections-follow
              @toggle-related="workflow.toggleRelated"
              @add-related-entity="workflow.addArtifact({ artifact_id: $event.artifact_id, name: $event.name, record_type: 'entity', status: $event.status })"
              @entity-action="workflow.removeEntity"
            />
          </div>

          <PromotionArtifactGroup
            v-if="workflow.includedDocuments.value.length"
            title="Included Documents"
            :artifacts="workflow.includedDocuments.value"
            @remove="workflow.removeArtifact('document', $event)"
          />
          <PromotionArtifactGroup
            v-if="workflow.includedDiagrams.value.length"
            title="Included Diagrams"
            :artifacts="workflow.includedDiagrams.value"
            @remove="workflow.removeArtifact('diagram', $event)"
          />

          <div
            v-if="workflow.executeError.value"
            class="error-msg"
          >
            {{ workflow.executeError.value }}
          </div>
          <div class="step-actions">
            <ActionButton
              variant="primary"
              :busy="workflow.executeMutation.running.value"
              busy-label="Promoting…"
              :disabled="!workflow.canExecute.value || workflow.planQuery.loading.value"
              @click="workflow.execute"
            >
              {{ `Promote ${workflow.promotionTargetCount.value} ${workflow.promotionTargetCount.value === 1 ? 'artifact' : 'artifacts'} →` }}
            </ActionButton>
          </div>
        </div>

        <div>
          <PromotionLeavingRelations
            :relations="workflow.planQuery.data.value?.leaving_relations ?? []"
            :loading="workflow.planQuery.loading.value"
            @choose="workflow.setRelationOutcome"
            @include="workflow.includeRelationTarget"
          />
          <PromotionPlanSummary
            :loading="workflow.planQuery.loading.value"
            :error-message="workflow.planQuery.errorMessage.value ?? ''"
            :plan="workflow.planQuery.data.value ?? null"
            :strategies="workflow.conflictStrategies.value"
            :unresolved-count="workflow.unresolvedConflicts.value.length"
            :group-mapping-resolutions="workflow.groupMappingResolutions.value"
            :unresolved-group-conflict-count="workflow.unresolvedGroupConflicts.value.length"
            @set-strategy="workflow.setConflictStrategy"
            @set-group-mapping="workflow.setGroupMapping"
            @include-closure="workflow.includeClosureEntities"
          />
        </div>
      </div>
    </template>

    <div
      v-if="workflow.step.value === 'done' && workflow.executeMutation.result.value?.executed"
      class="card step-card--success"
    >
      <h2 class="card-title card-title--success">
        Promotion complete
      </h2>
      <div
        v-for="entry in [
          { title: 'Files added to the enterprise repo', items: workflow.executeMutation.result.value.copied_files },
          { title: 'Files updated', items: workflow.executeMutation.result.value.updated_files },
          {
            title: 'Still held as an original in this engagement — promote the same selection again to complete',
            items: workflow.executeMutation.result.value.replacements
              .filter((one) => one.outcome === 'still_original')
              .map((one) => `${one.artifact_id}: ${one.reason ?? ''}`),
          },
          { title: 'Warnings', items: workflow.executeMutation.result.value.warnings },
        ]"
        v-show="entry.items.length"
        :key="entry.title"
        class="result-section"
      >
        <h3 class="section-title">
          {{ entry.title }}
        </h3>
        <ul class="id-list">
          <li
            v-for="file in entry.items"
            :key="file"
            class="mono"
          >
            {{ file }}
          </li>
        </ul>
      </div>
      <PromotionNextStep />
      <div class="step-actions">
        <RouterLink
          class="btn btn--primary"
          to="/changes"
        >
          Save and submit for review
        </RouterLink>
        <button
          class="btn"
          @click="workflow.restart"
        >
          Promote another artifact
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped src="./PromoteView.css"></style>
