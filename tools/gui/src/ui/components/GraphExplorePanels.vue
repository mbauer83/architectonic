<script setup lang="ts">
import type { AggregationSummary, ViewpointDefinitionEnvelope } from '../../domain'
import type { useViewpointExecution } from '../composables/useViewpointExecution'
import type { useViewpointParameterPrompt } from '../composables/useViewpointParameterPrompt'
import type { ExecutionDiagnostics, LegendEntry, ScaleGradientLegend } from './ViewpointExecutionDiagnostics.helpers'
import AggregationBanner from './AggregationBanner.vue'
import DomainColorLegend from './DomainColorLegend.vue'
import EdgeProvenanceLegend from './EdgeProvenanceLegend.vue'
import ExecutionReferenceBar from './ExecutionReferenceBar.vue'
import HopDistanceLegend from './HopDistanceLegend.vue'
import ViewpointExecutionDiagnostics from './ViewpointExecutionDiagnostics.vue'
import ViewpointExecutionError from './ViewpointExecutionError.vue'
import ViewpointParameterPrompt from './ViewpointParameterPrompt.vue'

defineProps<{
  viewpointActive: boolean
  execution: Pick<ReturnType<typeof useViewpointExecution>, 'errorMessage' | 'result' | 'typedError'>
  envelope: ViewpointDefinitionEnvelope | null
  prompt: Pick<ReturnType<typeof useViewpointParameterPrompt>, 'visible' | 'parameters' | 'submit' | 'cancel'>
  diagnostics: ExecutionDiagnostics
  legend: readonly LegendEntry[]
  scaleGradients: readonly ScaleGradientLegend[]
  aggregation: { current: AggregationSummary | null; hint: string | null; missingMemberCount: number }
  depths: readonly number[] | null
  hasUnranked: boolean
  domains: readonly (string | undefined)[]
}>()

defineEmits<{ rerun: [] }>()
</script>

<template>
  <ViewpointExecutionDiagnostics
    v-if="viewpointActive && !prompt.visible.value && !execution.errorMessage.value"
    :diagnostics="diagnostics"
    :legend="legend"
    :scale-gradients="scaleGradients"
    :query-summary="execution.result.value?.query_summary ?? ''"
    @rerun="$emit('rerun')"
  />
  <AggregationBanner
    v-if="aggregation.current"
    :aggregation="aggregation.current"
    :hint="aggregation.hint"
    :total-entity-count="execution.result.value?.total_entity_count ?? 0"
    :missing-member-count="aggregation.missingMemberCount"
  />
  <ExecutionReferenceBar
    v-if="viewpointActive"
    :envelope="envelope"
    :result="execution.result.value"
  />
  <HopDistanceLegend
    v-if="depths !== null"
    :depths="depths"
    :has-unranked="hasUnranked"
  />
  <EdgeProvenanceLegend :connections="execution.result.value?.connections ?? []" />
  <DomainColorLegend :domains="domains" />
  <ViewpointParameterPrompt
    v-if="prompt.visible.value"
    :parameters="prompt.parameters.value"
    @submit="prompt.submit"
    @cancel="prompt.cancel"
  />
  <ViewpointExecutionError
    v-if="viewpointActive && execution.errorMessage.value"
    :typed-error="execution.typedError.value"
    :fallback-message="execution.errorMessage.value"
    @retry="$emit('rerun')"
  />
</template>
