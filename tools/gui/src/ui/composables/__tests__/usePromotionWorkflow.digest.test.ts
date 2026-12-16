// The promotion view carries out the plan it showed: the execution sends the digest of the plan read, and a
// refusal — a plan that changed since — leaves the view reading the plan again.

import { describe, expect, it } from 'vitest'
import { nextTick, ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import type { PromotionPlan } from '../../../domain'
import { usePromotionWorkflow } from '../usePromotionWorkflow'

const ENTITY = 'REQ@1.Abc123.sample'

const planDigested = (digest: string): PromotionPlan => ({
  entity_id: ENTITY, entities_to_add: [ENTITY], conflicts: [], connection_ids: [], already_in_enterprise: [],
  warnings: [], documents_to_add: [], diagrams_to_add: [], icons_to_add: [], icons_held_by_picture: {},
  doc_conflicts: [], diagram_conflicts: [], schema_errors: [], structural_closure: [], group_mapping: [],
  available_enterprise_groups: [], viewpoint_dependencies: [], missing_dependencies: [], leaving_relations: [],
  originals_to_replace: [], plan_digest: digest, advice: [], advice_kinds: [],
})

const settle = async (): Promise<void> => { for (let i = 0; i < 8; i += 1) await new Promise((r) => setTimeout(r, 0)); await nextTick() }

describe('executing a promotion', () => {
  it('sends the digest of the plan read, and reads the plan again when refused', async () => {
    const digests = ['read-digest', 'current-digest']
    const sent: Array<Record<string, unknown>> = []
    const svc = {
      getEntity: () => Effect.succeed({
        artifact_id: ENTITY, name: 'Sample', artifact_type: 'requirement', domain: 'motivation', subdomain: '',
        status: 'draft',
      }),
      discoverDiagramEntities: () => Effect.succeed({ candidate_connections: [] }),
      planPromotion: () => Effect.succeed(planDigested(digests.shift() ?? 'current-digest')),
      executePromotion: (body: Record<string, unknown>) => {
        sent.push(body)
        return Effect.fail({ _tag: 'HttpError', status: 409, message: 'The promotion plan changed since it was read' })
      },
    } as unknown as ModelService
    const workflow = usePromotionWorkflow(svc, ref({}))
    await workflow.addArtifact({ artifact_id: ENTITY, name: 'Sample', record_type: 'entity', status: '' })
    await settle()
    expect(workflow.planQuery.data.value?.plan_digest).toBe('read-digest')

    workflow.execute()
    await settle()

    expect(sent.map((body) => body.plan_digest)).toEqual(['read-digest'])
    expect(workflow.step.value).toBe('review')
    expect(workflow.planQuery.data.value?.plan_digest).toBe('current-digest')
  })
})
