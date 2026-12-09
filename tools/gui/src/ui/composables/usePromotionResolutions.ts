// What the person promoting has decided about the questions a plan raises: which version wins a conflict,
// where a group lands, and what becomes of each relation that cannot go along. Kept across re-plans, so a
// decision made once is not asked again when the selection changes.
import { computed, ref, watch, type Ref } from 'vue'
import type { PromotionGroupMappingEntry, PromotionLeavingRelation, PromotionPlan, RelationChoice } from '../../domain'
import type { ConflictStrategy } from './promotionShared'

export const usePromotionResolutions = (plan: Ref<PromotionPlan | null | undefined>) => {
  const conflictStrategies = ref<Record<string, ConflictStrategy>>({})
  const groupMappingResolutions = ref<Record<string, string>>({})
  // By the id the plan lists the relation under. Nothing is chosen until the person chooses.
  const relationOutcomes = ref<Record<string, RelationChoice>>({})

  const conflictIds = (current: PromotionPlan): string[] => [
    ...current.conflicts.map((conflict) => conflict.engagement_id),
    ...current.doc_conflicts.map((conflict) => conflict.engagement_id),
    ...current.diagram_conflicts.map((conflict) => conflict.engagement_id),
  ]

  watch(plan, (newPlan) => {
    if (!newPlan) return
    conflictStrategies.value = Object.fromEntries(
      conflictIds(newPlan).map((id) => [id, conflictStrategies.value[id] ?? 'accept_enterprise']),
    )
    // matched_by_id and new: the plan's enterprise slug; conflict: any choice already made is kept.
    groupMappingResolutions.value = Object.fromEntries(
      newPlan.group_mapping.map((entry) => [
        entry.engagement_slug, groupMappingResolutions.value[entry.engagement_slug] ?? entry.enterprise_slug,
      ]),
    )
  })

  const unresolvedConflicts = computed(() =>
    plan.value ? conflictIds(plan.value).filter((artifactId) => !conflictStrategies.value[artifactId]) : [])
  const unresolvedGroupConflicts = computed<PromotionGroupMappingEntry[]>(() =>
    (plan.value?.group_mapping ?? []).filter(
      (entry) => entry.match_status === 'conflict' && !groupMappingResolutions.value[entry.engagement_slug],
    ))
  const undecidedRelations = computed<PromotionLeavingRelation[]>(() =>
    (plan.value?.leaving_relations ?? []).filter((relation) => relation.outcome === null))

  return {
    conflictStrategies,
    groupMappingResolutions,
    relationOutcomes,
    unresolvedConflicts,
    unresolvedGroupConflicts,
    undecidedRelations,
    setConflictStrategy: (artifactId: string, strategy: ConflictStrategy) => {
      conflictStrategies.value = { ...conflictStrategies.value, [artifactId]: strategy }
    },
    setGroupMapping: (engagementSlug: string, enterpriseSlug: string) => {
      groupMappingResolutions.value = { ...groupMappingResolutions.value, [engagementSlug]: enterpriseSlug }
    },
    setRelationOutcome: (connectionId: string, choice: RelationChoice) => {
      relationOutcomes.value = { ...relationOutcomes.value, [connectionId]: choice }
    },
    reset: () => {
      conflictStrategies.value = {}
      groupMappingResolutions.value = {}
      relationOutcomes.value = {}
    },
  }
}
