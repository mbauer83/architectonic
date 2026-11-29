<script setup lang="ts">
/**
 * What a change would do before it is made: the cells each person gains and loses, with the totals, or
 * one line saying that nothing changes for anyone.
 */
import { computed } from 'vue'
import type { IdentityChangePreview } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { maskChangeWords } from '../../../domain/maskChangeWords'

const props = defineProps<{ preview: IdentityChangePreview, nameOf: NameOf }>()

const gained = computed(() => maskChangeWords(props.preview.gained))
const lost = computed(() => maskChangeWords(props.preview.lost))
const nothing = computed(() => props.preview.gained_total === 0 && props.preview.lost_total === 0)
</script>

<template>
  <div
    class="preview"
    data-testid="change-preview"
  >
    <p
      v-if="nothing"
      class="preview__nothing"
    >
      Nothing changes in what anyone may do.
    </p>
    <template v-else>
      <p class="preview__totals">
        <span class="preview__gain">{{ preview.gained_total }} gained</span> ·
        <span class="preview__loss">{{ preview.lost_total }} lost</span>
      </p>
      <ul class="preview__list">
        <li
          v-for="entry in gained"
          :key="`+${entry.subject}`"
        >
          <strong>{{ nameOf(entry.subject) }}</strong> gains {{ entry.phrases.join('; ') }}
        </li>
        <li
          v-for="entry in lost"
          :key="`-${entry.subject}`"
        >
          <strong>{{ nameOf(entry.subject) }}</strong> loses {{ entry.phrases.join('; ') }}
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.preview { font-size: 13px; }
.preview p { margin: 0 0 6px; }
.preview__nothing { color: var(--text-2); }
.preview__gain { color: var(--ok-text); font-weight: 600; }
.preview__loss { color: var(--danger-strong); font-weight: 600; }
.preview__list { margin: 0; padding-left: 18px; max-height: 220px; overflow-y: auto; }
</style>
