<script setup lang="ts">
/**
 * Where the enterprise working branch stands, on the page an author opens to see what they have proposed.
 *
 * A promotion writes onto the enterprise working branch; it is not a recorded change, so the list below
 * this panel never holds it. Without the panel a completed promotion left Proposed changes reading
 * "Nothing changed yet" while the branch held files nobody had saved, and the verbs that move it on —
 * save, then submit for review — were only in the header's menu. The verbs here are the menu's own
 * (`enterpriseWorkflowKey`): the same reducer offers them and the same dialog runs them.
 */
import { computed, inject } from 'vue'
import { enterpriseWorkflowKey } from '../keys'
import { ACTION_LABELS, type ClusterAction } from './SyncStatusCluster.helpers'

const workflow = inject(enterpriseWorkflowKey)!

/** The branch is worth a panel while it holds anything: unsaved files, saved commits, or a submission. */
const shown = computed(() => {
  const enterprise = workflow.enterprise.value
  if (enterprise === null) return false
  return enterprise.status !== 'synced' || enterprise.has_uncommitted_changes
})

/** Promoting is the header's to offer; here only what moves the branch already holding work. */
const verbs = computed<ClusterAction[]>(() => workflow.model.value.actions.filter((action) => action !== 'promote'))
</script>

<template>
  <section
    v-if="shown"
    class="branch-panel"
    aria-labelledby="branch-panel-title"
    data-testid="enterprise-branch-panel"
  >
    <h2
      id="branch-panel-title"
      class="branch-panel__title"
    >
      Enterprise working branch
      <span
        class="branch-panel__state"
        data-testid="enterprise-branch-state"
      >{{ workflow.model.value.presentation }}</span>
    </h2>
    <p class="branch-panel__text">
      Promotions and submitted changes travel to the enterprise repository on this branch. Save what it
      holds, then submit it for review.
      <span
        v-if="workflow.model.value.detail"
        data-testid="enterprise-branch-detail"
      >{{ workflow.model.value.detail }}</span>
    </p>
    <div
      v-if="verbs.length > 0"
      class="branch-panel__actions"
    >
      <button
        v-for="action in verbs"
        :key="action"
        type="button"
        class="branch-panel__action"
        :class="{ 'branch-panel__action--quiet': action.startsWith('enterprise_discard') }"
        @click="workflow.run(action)"
      >
        {{ ACTION_LABELS[action] }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.branch-panel {
  margin: 0 0 18px; padding: 12px 14px; border: 1px solid var(--border); border-radius: 8px;
  background: var(--surface);
}
.branch-panel__title {
  margin: 0 0 6px; font-size: 14px; font-weight: 600; display: flex; gap: 10px; align-items: baseline;
}
.branch-panel__state { font-size: 12px; font-weight: 600; color: var(--muted); }
.branch-panel__text { margin: 0 0 10px; font-size: 13px; color: var(--text-2); }
.branch-panel__actions { display: flex; gap: 8px; flex-wrap: wrap; }
.branch-panel__action {
  background: var(--accent); color: var(--on-accent); border: none; border-radius: 5px; font-size: 13px;
  font-weight: 600; padding: 6px 12px; cursor: pointer;
}
.branch-panel__action:hover { background: var(--accent-strong); }
.branch-panel__action--quiet { background: var(--soft); color: var(--text); }
.branch-panel__action--quiet:hover { background: var(--border); }
</style>
