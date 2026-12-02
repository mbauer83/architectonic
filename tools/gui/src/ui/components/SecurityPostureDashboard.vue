<script setup lang="ts">
import { apiUrl } from '../../adapters/http/apiAddress'
/**
 * Security posture for one architecture anchor: the metric grid
 * from the ACTIVE signal snapshot (unit-explicit, exposure-filtered) plus the
 * audited VEX assessment form. Numbers come from the same use case the MCP
 * metrics tool serializes; recording a VEX assessment re-fetches so the
 * analyst watches counts change.
 */
import { ref, watch } from 'vue'
import {
  VEX_STATUSES, stateMessage, showsMetrics, vexFormErrors,
  type SecurityMetricsPayload, type VexFormValues,
} from './SecurityPostureDashboard.helpers'
import { describeEnvelope } from '../lib/errors'

const props = defineProps<{ anchorEntityId: string }>()

const metrics = ref<SecurityMetricsPayload | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

const form = ref<VexFormValues>({
  canonical_component_id: '', canonical_vulnerability_id: '',
  vex_status: 'under_investigation', justification: '',
})
const formErrors = ref<string[]>([])
const formResult = ref<string | null>(null)
const submitting = ref(false)

async function loadMetrics() {
  if (!props.anchorEntityId) { metrics.value = null; return }
  loading.value = true
  error.value = null
  try {
    const resp = await fetch(
      apiUrl(`/api/assurance/arch-artifacts/${encodeURIComponent(props.anchorEntityId)}/security-metrics`))
    if (resp.status === 423) { error.value = 'Store is locked.'; return }
    if (!resp.ok) { error.value = `HTTP ${resp.status}`; return }
    metrics.value = await resp.json() as SecurityMetricsPayload
  } catch (e) {
    error.value = String(e)
  } finally {
    loading.value = false
  }
}

watch(() => props.anchorEntityId, loadMetrics, { immediate: true })

async function submitVex() {
  formErrors.value = vexFormErrors(form.value)
  formResult.value = null
  if (formErrors.value.length > 0) return
  submitting.value = true
  try {
    // The anchor is the address; the body carries only the assessment.
    const resp = await fetch(
      apiUrl(`/api/assurance/arch-artifacts/${encodeURIComponent(props.anchorEntityId)}/vex-assessments`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form.value),
      })
    const body = await resp.json().catch(() => ({})) as Record<string, unknown>
    if (!resp.ok) {
      formErrors.value = [describeEnvelope(body, resp.status)]
      return
    }
    formResult.value = `recorded revision ${String(body.revision)}`
    await loadMetrics()
  } catch (e) {
    formErrors.value = [String(e)]
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="posture">
    <p class="posture-hint">
      Security posture from the ACTIVE signal snapshot for this anchor — the same
      numbers the MCP metrics tool reports. Suppressing VEX statuses
      (not_affected / fixed) require a justification.
    </p>
    <div
      v-if="loading"
      class="posture-note"
    >
      Loading…
    </div>
    <div
      v-else-if="error"
      class="posture-error"
    >
      {{ error }}
    </div>
    <template v-else-if="metrics">
      <div
        v-if="stateMessage(metrics)"
        class="posture-note"
      >
        {{ stateMessage(metrics) }}
      </div>
      <template v-if="showsMetrics(metrics)">
        <div class="posture-header">
          <span
            v-if="metrics.computed_classification"
            class="classification-chip"
          >{{ metrics.computed_classification }}</span>
          <span class="basis">basis snapshot <code>{{ metrics.basis_snapshot_id }}</code>
            <template v-if="metrics.basis_engagement">of {{ metrics.basis_engagement }}</template>
            · activated {{ metrics.basis_activated_at }}</span>
        </div>
        <dl class="metric-grid">
          <div class="metric">
            <dt>distinct open vulnerabilities</dt>
            <dd>{{ metrics.distinct_open_vulnerabilities }}</dd>
          </div>
          <div class="metric">
            <dt>component findings</dt>
            <dd>{{ metrics.finding_total }}</dd>
          </div>
          <div class="metric">
            <dt>components</dt>
            <dd>{{ metrics.component_count }}</dd>
          </div>
          <div class="metric">
            <dt>max CVSS</dt>
            <dd>{{ metrics.max_cvss_score ?? '—' }} ({{ metrics.max_severity_band ?? 'n/a' }})</dd>
          </div>
          <div class="metric">
            <dt>open findings by directness</dt>
            <dd>
              <span
                v-for="(count, directness) in metrics.open_component_findings"
                :key="directness"
                class="pair"
              >{{ directness }}: {{ count }}</span>
              <span v-if="!Object.keys(metrics.open_component_findings ?? {}).length">none</span>
            </dd>
          </div>
          <div class="metric">
            <dt>findings by severity band</dt>
            <dd>
              <span
                v-for="(count, band) in metrics.severity_band_counts"
                :key="band"
                class="pair"
              >{{ band }}: {{ count }}</span>
              <span v-if="!Object.keys(metrics.severity_band_counts ?? {}).length">none</span>
            </dd>
          </div>
          <div class="metric">
            <dt>unknown severity / applicability</dt>
            <dd>{{ metrics.unknown_severity_finding_count }} / {{ metrics.applicability_unknown_count }}</dd>
          </div>
          <div class="metric">
            <dt>suppressed by VEX</dt>
            <dd>{{ metrics.suppressed_finding_count }}</dd>
          </div>
        </dl>

        <form
          class="vex-form"
          @submit.prevent="submitVex"
        >
          <div class="vex-title">
            Record VEX assessment
          </div>
          <input
            v-model="form.canonical_component_id"
            class="vex-input"
            placeholder="component (purl incl. version, e.g. pkg:pypi/requests@2.31.0)"
          >
          <input
            v-model="form.canonical_vulnerability_id"
            class="vex-input"
            placeholder="canonical vulnerability id (VID@…)"
          >
          <div class="vex-row">
            <select
              v-model="form.vex_status"
              class="vex-input"
            >
              <option
                v-for="status in VEX_STATUSES"
                :key="status"
                :value="status"
              >
                {{ status }}
              </option>
            </select>
          </div>
          <textarea
            v-model="form.justification"
            class="vex-input"
            rows="2"
            placeholder="justification (required for not_affected / fixed)"
          />
          <div
            v-for="formError in formErrors"
            :key="formError"
            class="posture-error"
          >
            {{ formError }}
          </div>
          <div
            v-if="formResult"
            class="vex-ok"
          >
            {{ formResult }}
          </div>
          <button
            type="submit"
            class="vex-submit"
            :disabled="submitting"
          >
            {{ submitting ? 'Recording…' : 'Record assessment' }}
          </button>
        </form>
      </template>
    </template>
  </div>
</template>

<style scoped>
.posture { display: flex; flex-direction: column; gap: 12px; }
.posture-hint { font-size: 12px; color: var(--muted); margin: 0; }
.posture-note {
  font-size: 12px; color: var(--warn-text); background: var(--warn-soft);
  border: 1px solid var(--warn); border-radius: 6px; padding: 6px 10px;
}
.posture-error { font-size: 12px; color: var(--danger-strong); }
.posture-header { display: flex; align-items: center; gap: 10px; font-size: 12px; color: var(--text-2); }
.classification-chip {
  background: #1e293b; color: #f8fafc; border-radius: 4px;
  padding: 1px 8px; font-size: 11px; font-weight: 600;
}
.basis code { font-size: 11px; }
.metric-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 8px; margin: 0;
}
.metric { background: var(--canvas); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; }
.metric dt { font-size: 11px; color: var(--muted); }
.metric dd { margin: 2px 0 0; font-size: 15px; font-weight: 600; color: var(--text); }
.pair { margin-right: 8px; font-size: 13px; }
.vex-form {
  display: flex; flex-direction: column; gap: 6px;
  border-top: 1px solid var(--border); padding-top: 10px;
}
.vex-title { font-size: 12px; font-weight: 600; color: var(--text-2); }
.vex-row { display: flex; gap: 6px; }
.vex-input {
  font-size: 12px; padding: 5px 8px; border: 1px solid var(--border-strong);
  border-radius: 5px; width: 100%; box-sizing: border-box;
}
.vex-ok { font-size: 12px; color: var(--ok-text); }
.vex-submit {
  align-self: flex-start; padding: 5px 14px; font-size: 12px;
  background: var(--accent); color: var(--on-accent); border: none; border-radius: 5px; cursor: pointer;
}
.vex-submit:disabled { opacity: 0.5; }
</style>
