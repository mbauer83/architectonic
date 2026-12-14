<script setup lang="ts">
import { RouterView, useRoute, useRouter } from 'vue-router'
import { computed, inject, provide, ref, watch } from 'vue'
import {
  adminModeKey, enterpriseWorkflowKey, gitCredentialPromptKey, modelServiceKey, permissionsKey,
  reviewCapabilityKey, toastKey,
} from './keys'
import type { ShowToast, ToastAction } from './keys'
import NavBar from './components/NavBar.vue'
import AccessBar from './components/AccessBar.vue'
import ToastStack from './components/ToastStack.vue'
import SaveChangesDialog from './components/SaveChangesDialog.vue'
import GitCredentialDialog from './components/GitCredentialDialog.vue'
import { useGitCredentialPrompt } from './composables/useGitCredentialPrompt'
import { useSyncCoordination } from './composables/useSyncCoordination'
import { useAccess } from './composables/useAccess'
import { ACCOUNT_ADDRESSES } from './router/accountAddresses'
import { reduceCluster, saveModeFor, type ClusterAction, type SaveMode } from './components/SyncStatusCluster.helpers'

const svc = inject(modelServiceKey)!
/** A page whose route declares it a work area — tables beside a canvas — takes the window's width, not the reading
 *  column's. */
const route = useRoute()
const saveDialogMode = ref<SaveMode | null>(null)

const toasts = ref<Array<{id: number; message: string; type: 'info'|'warn'|'error'; action?: ToastAction}>>([])
let toastCounter = 0

const closeToast = (id: number) => { toasts.value = toasts.value.filter(t => t.id !== id) }
const addToast: ShowToast = (message, type = 'info', durationMs = 4000, action) => {
  const id = ++toastCounter
  toasts.value.push({ id, message, type, action })
  setTimeout(() => closeToast(id), durationMs)
}

const {
  adminMode, reviewCapability, readOnly, authorityKnown, authority, can,
  syncStatus, engDirty, engUpstream, entStatus, loadSyncStatus,
} = useSyncCoordination(svc, addToast)

provide(permissionsKey, can)
provide(adminModeKey, adminMode)
provide(reviewCapabilityKey, reviewCapability)
provide(toastKey, addToast)

// The enterprise workflow, read once here and offered wherever its verbs are: the header's Changes menu and
// Proposed changes. Running a verb opens the one dialog below; `promote` is a destination, not a dialog.
const router = useRouter()
const workflowModel = computed(() => reduceCluster({
  authorityKnown: authorityKnown.value, authority: authority.value, enterprise: entStatus.value,
  engagementDirty: engDirty.value, engagementUpstream: engUpstream.value,
}))
const runWorkflowAction = (action: ClusterAction) => {
  const mode = saveModeFor(action)
  if (mode === null) void router.push('/promote')
  else saveDialogMode.value = mode
}
provide(enterpriseWorkflowKey, { model: workflowModel, enterprise: entStatus, run: runWorkflowAction })

// A refused action: the access state has been read again and the page redraws from it; the toast says
// so in one line and leads to the roles that explain it.
const { refusals } = useAccess()
watch(refusals, () => {
  addToast('Not allowed: your roles here have changed.', 'warn', 8000, {
    label: 'Your roles', run: () => { void router.push(ACCOUNT_ADDRESSES.can) },
  })
})

const credentialPrompt = useGitCredentialPrompt()
provide(gitCredentialPromptKey, credentialPrompt.ask)
</script>

<template>
  <NavBar />

  <AccessBar />

  <output
    v-if="adminMode"
    class="admin-banner"
  >
    <strong>Admin mode</strong> — writes to both repositories are permitted.
    Use the <strong>Changes</strong> menu in the header to save and submit enterprise changes.
  </output>

  <output
    v-if="readOnly"
    class="readonly-banner"
  >
    <strong>Read-only mode</strong> — write operations are disabled.
  </output>

  <main
    class="main"
    :class="{ 'main--work-area': route.meta.workArea === true }"
  >
    <RouterView />
  </main>

  <ToastStack
    :toasts="toasts"
    @close="closeToast"
  />

  <SaveChangesDialog
    v-if="saveDialogMode"
    :mode="saveDialogMode"
    :sync-status="syncStatus"
    @close="saveDialogMode = null"
    @done="(msg) => { addToast(msg); loadSyncStatus() }"
  />

  <GitCredentialDialog
    v-if="credentialPrompt.pending.value"
    :request="credentialPrompt.pending.value"
    @submit="credentialPrompt.submit"
    @cancel="credentialPrompt.cancel"
  />
</template>

<style scoped>
.admin-banner { background: #7c2d12; color: #fed7aa; padding: 7px 24px; font-size: 13px; line-height: 1.5; border-bottom: 2px solid #ea580c; }
.admin-banner strong { color: #fb923c; font-weight: 700; }
.readonly-banner { background: #1e3a5f; color: #bfdbfe; padding: 7px 24px; font-size: 13px; line-height: 1.5; border-bottom: 2px solid #3b82f6; }
.readonly-banner strong { color: #93c5fd; font-weight: 700; }
.main { max-width: 1200px; margin: 0 auto; padding: 24px; }
.main--work-area { max-width: none; }
</style>
