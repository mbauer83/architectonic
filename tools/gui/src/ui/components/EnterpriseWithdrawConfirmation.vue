<script setup lang="ts">
// What discarding the enterprise working branch will do, read before the author confirms it: the branch, and
// the promotions among its changes, which the same act takes back into the engagement.
import { computed, inject, onMounted } from 'vue'
import { modelServiceKey } from '../keys'
import type { EnterpriseWithdrawal } from '../../domain'
import type { RepoError } from '../../ports/ModelRepository'
import { useQuery } from '../composables/useQuery'

defineProps<{ branchName: string | null }>()

const svc = inject(modelServiceKey)!
const preview = useQuery<EnterpriseWithdrawal, RepoError>()
const promotionsToTakeBack = computed(() => preview.data.value?.promotions_to_take_back ?? [])

onMounted(() => { preview.run(svc.previewEnterpriseWithdrawal()) })
</script>

<template>
  <p class="dialog__hint dialog__hint--warn">
    This will discard the submission branch
    <code v-if="branchName">{{ branchName }}</code>
    and all unpromoted enterprise changes will be lost.
  </p>
  <div
    v-if="promotionsToTakeBack.length > 0"
    class="dialog__hint"
    data-testid="withdraw-takes-back"
  >
    These promotions will be taken back into the engagement — each original restored, its reference removed:
    <ul>
      <li
        v-for="one in promotionsToTakeBack"
        :key="one.artifact_id"
      >
        {{ one.name }} <code>{{ one.artifact_id }}</code>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.dialog__hint { font-size: 13px; color: var(--text-2); line-height: 1.5; }
.dialog__hint code {
  background: var(--soft); border-radius: 3px; padding: 1px 5px; font-family: monospace; font-size: 12px;
}
.dialog__hint--warn { color: var(--warn-text); }
.dialog__hint ul { margin: 4px 0 0; padding-left: 18px; }
</style>
