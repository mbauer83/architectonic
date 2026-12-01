import { apiUrl } from '../../adapters/http/apiAddress'
import { fetchAnalysisGraph } from '../lib/analysisGraph'
import { fetchAnalysisCompleteness } from '../lib/analysisCompleteness'
import { fetchNodeRecords } from '../lib/nodeRecords'
import { computed, reactive, ref, watch, type InjectionKey, type Ref } from 'vue'
import {
  GRC_STEPS, ACCOUNTABLE_REF_TYPE,
  parseAttributes, summariseGrcComplete, grcStepBadges, gapNodeIds, unlinkedSources, linkedSourceIds,
  type AssuranceNode, type AssuranceEdge, type GrcStep, type GrcCompleteResponse,
} from '../views/AssuranceGrcWizard.helpers'

/**
 * Owns the GRC wizard's REST data layer: nodes/edges/guidance/completeness, every
 * create/patch/link mutation, and the derived per-step views (risks/controls/obligations,
 * gap sets, treated-by/complies-with lookups). Returned as one `reactive()` bundle,
 * provided/injected rather than passed as a prop, since every step component both reads and
 * triggers mutations on this one shared state (a prop can't legitimately be mutated,
 * `vue/no-mutating-props`).
 */
/** The node types whose attributes this wizard reads: a risk's treatment and score, an obligation's citation. */
const ATTRIBUTE_READERS: ReadonlySet<string> = new Set(['risk', 'obligation'])

export function useGrcWizardData(analysisId: Ref<string | null>, stepKey: Ref<string>) {
  const currentStep = computed<GrcStep>(() => GRC_STEPS.find((s) => s.key === stepKey.value) ?? GRC_STEPS[0])

  const nodes = ref<AssuranceNode[]>([])
  const edges = ref<AssuranceEdge[]>([])
  const guidance = ref<{ what?: string; why?: string; how?: string }>({})
  const completeness = ref<GrcCompleteResponse | null>(null)
  const error = ref<string | null>(null)
  const busy = ref(false)

  const risks = computed(() => nodes.value.filter((n) => n.node_type === 'risk'))
  const controls = computed(() => nodes.value.filter((n) => n.node_type === 'assurance-constraint'))
  const obligations = computed(() => nodes.value.filter((n) => n.node_type === 'obligation'))
  const contentSteps = computed(() => grcStepBadges(nodes.value))

  const treatmentGapIds = computed(() => gapNodeIds(completeness.value, 'risk_has_treatment'))
  const ownerGapIds = computed(() => gapNodeIds(completeness.value, 'risk_has_owner'))
  const completenessSummary = computed(() => completeness.value ? summariseGrcComplete(completeness.value) : null)

  const hasOwner = (risk: AssuranceNode): boolean => !ownerGapIds.value.has(risk.node_id)

  const loadNodes = async (): Promise<void> => {
    if (!analysisId.value) { nodes.value = []; edges.value = []; return }
    const graph = await fetchAnalysisGraph<AssuranceNode, AssuranceEdge>(analysisId.value)
    if (graph.state === 'locked') { error.value = 'The assurance store is locked.'; return }
    if (graph.state === 'failed') { error.value = `Failed to load the analysis (HTTP ${graph.status})`; return }
    // A list row names a node; the risks' treatments and the obligations' citations are attributes,
    // which only the record carries — read for those nodes in batches, not one request per node.
    const described = graph.nodes.filter((n) => ATTRIBUTE_READERS.has(n.node_type)).map((n) => n.node_id)
    const read = await fetchNodeRecords(described)
    if (read.state === 'locked') { error.value = 'The assurance store is locked.'; return }
    if (read.state === 'failed') { error.value = `Failed to load the analysis (HTTP ${read.status})`; return }
    nodes.value = graph.nodes.map((n) => {
      const record = read.records.get(n.node_id)
      return record ? { ...n, attributes_json: record.attributes_json } : n
    })
    edges.value = graph.edges
  }

  const loadGuidance = async (): Promise<void> => {
    guidance.value = {}
    if (!currentStep.value.guidanceTopic) return
    const resp = await fetch(apiUrl(`/api/assurance/guidance/${encodeURIComponent(currentStep.value.guidanceTopic)}`))
    if (resp.ok) guidance.value = await resp.json() as { what?: string; why?: string; how?: string }
  }

  const loadCompleteness = async (): Promise<void> => {
    if (!analysisId.value) return
    const read = await fetchAnalysisCompleteness(analysisId.value)
    if (read) completeness.value = read
  }

  const createNode = async (
    nodeType: string,
    name: string,
    attributes: Record<string, string> = {},
  ): Promise<string | null> => {
    if (!name.trim() || !analysisId.value) return null
    busy.value = true
    error.value = null
    try {
      // The analysis is the address; the body no longer repeats it.
      const resp = await fetch(
        apiUrl(`/api/assurance/analyses/${encodeURIComponent(analysisId.value)}/nodes`), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ node_type: nodeType, name: name.trim(), attributes }),
        })
      const body = await resp.json().catch(() => ({})) as Record<string, unknown>
      if (!resp.ok || typeof body['node_id'] !== 'string') {
        error.value = typeof body['error'] === 'string' ? body['error'] : `HTTP ${resp.status}`
        return null
      }
      return body['node_id']
    } catch (e) {
      error.value = String(e)
      return null
    } finally {
      busy.value = false
    }
  }

  const createEdge = async (source: string, target: string, connType: string): Promise<void> => {
    await fetch(apiUrl('/api/assurance/edges'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_id: source, target_id: target, conn_type: connType }),
    })
  }

  // Assurance edits replace attributes wholesale, so merge before PATCH.
  const patchAttributes = async (risk: AssuranceNode, changes: Record<string, string>): Promise<void> => {
    busy.value = true
    try {
      await fetch(apiUrl(`/api/assurance/nodes/${encodeURIComponent(risk.node_id)}`), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ attributes: { ...parseAttributes(risk), ...changes } }),
      })
      await loadNodes()
      await loadCompleteness()
    } finally {
      busy.value = false
    }
  }

  const setTreatment = (risk: AssuranceNode, treatment: string): void => {
    if (treatment) void patchAttributes(risk, { treatment })
  }

  const ownerInput = ref<Record<string, string>>({})

  const assignOwner = async (risk: AssuranceNode): Promise<void> => {
    const archId = (ownerInput.value[risk.node_id] ?? '').trim()
    if (!archId) return
    busy.value = true
    error.value = null
    try {
      const resp = await fetch(apiUrl('/api/assurance/arch-refs'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          assurance_node_id: risk.node_id, arch_artifact_id: archId, ref_type: ACCOUNTABLE_REF_TYPE,
        }),
      })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({})) as Record<string, unknown>
        error.value = typeof body['error'] === 'string' ? body['error'] : `HTTP ${resp.status}`
        return
      }
      ownerInput.value[risk.node_id] = ''
      await loadCompleteness()
    } finally {
      busy.value = false
    }
  }

  const linkSource = async (sourceId: string, targetId: string, connType: string): Promise<void> => {
    busy.value = true
    try {
      await createEdge(sourceId, targetId, connType)
      await loadNodes()
    } finally {
      busy.value = false
    }
  }

  const treatedByRisks = (control: AssuranceNode): AssuranceNode[] => {
    const linked = linkedSourceIds(edges.value, control.node_id, 'treated-by')
    return risks.value.filter((r) => linked.has(r.node_id))
  }

  const compliantControls = (obligation: AssuranceNode): AssuranceNode[] => {
    const linked = linkedSourceIds(edges.value, obligation.node_id, 'complies-with')
    return controls.value.filter((c) => linked.has(c.node_id))
  }

  const unlinkedRisksFor = (control: AssuranceNode) =>
    unlinkedSources(risks.value, edges.value, control.node_id, 'treated-by')
  const unlinkedControlsFor = (obligation: AssuranceNode) =>
    unlinkedSources(controls.value, edges.value, obligation.node_id, 'complies-with')

  const sealBaseline = async (): Promise<void> => {
    busy.value = true
    try {
      await fetch(apiUrl('/api/assurance/baselines'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notes: `GRC analysis ${analysisId.value}`, analysis_id: analysisId.value }),
      })
      await loadCompleteness()
    } finally {
      busy.value = false
    }
  }

  watch(analysisId, () => {
    void loadNodes()
    void loadCompleteness()
  })
  watch(stepKey, () => {
    void loadGuidance()
    if (stepKey.value === 'treatment' || stepKey.value === 'coverage') void loadCompleteness()
  })

  return reactive({
    currentStep, nodes, edges, guidance, completeness, error, busy,
    risks, controls, obligations, contentSteps, treatmentGapIds, ownerGapIds, completenessSummary,
    ownerInput,
    hasOwner, loadNodes, loadGuidance, loadCompleteness, createNode, patchAttributes, setTreatment,
    assignOwner, linkSource, treatedByRisks, compliantControls, unlinkedRisksFor, unlinkedControlsFor,
    sealBaseline,
  })
}

export type GrcWizardDataApi = ReturnType<typeof useGrcWizardData>

export const grcWizardDataKey: InjectionKey<GrcWizardDataApi> = Symbol('grcWizardData')
