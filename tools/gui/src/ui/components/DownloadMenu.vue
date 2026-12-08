<script setup lang="ts" generic="Format extends DownloadFormat">
/**
 * "Download this, as…" — the ↓ that unfolds into the formats on offer.
 *
 * Presentational, and it decides nothing about what downloading means: it reports the format that
 * was chosen. A persisted diagram answers by navigating to its download address; the graph explorer
 * answers by serialising what is on screen. Both are the same affordance to a reader, and it used
 * to take a `diagramId` and construct that address itself — which is why the graph explorer arrived
 * with two bare buttons of its own instead, and looked like a different feature.
 */
import { ref } from 'vue'
import { DOWNLOAD_FORMAT_LABELS, type DownloadFormat } from '../lib/downloadFormats'

/** The formats on offer, in the order shown. */
defineProps<{ formats: readonly Format[] }>()
const emit = defineEmits<{ select: [format: Format] }>()
const open = ref(false)

const choose = (format: Format) => {
  open.value = false
  emit('select', format)
}
</script>

<template>
  <div class="dl-wrap">
    <!-- Glyph only, so the name is given rather than read: a `title` is not reliably an
         accessible name once the button has text content of its own, and "↓" is what that text
         is. The same reason the viewport controls carry one. -->
    <button
      class="dl-btn"
      title="Download"
      aria-label="Download"
      :aria-expanded="open"
      @click.stop.prevent="open = !open"
    >
      ↓
    </button>
    <div
      v-if="open"
      class="dl-overlay"
      @click.stop="open = false"
    />
    <div
      v-if="open"
      class="dl-dropdown"
    >
      <button
        v-for="format in formats"
        :key="format"
        class="dl-opt"
        @click.stop="choose(format)"
      >
        {{ DOWNLOAD_FORMAT_LABELS[format] }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.dl-wrap { position: relative; display: inline-block; }
.dl-btn {
  padding: 3px 8px; border-radius: 4px; border: 1px solid var(--border-strong);
  background: var(--surface); font-size: 12px; cursor: pointer; color: var(--muted); line-height: 1.4;
}
.dl-btn:hover { background: var(--hover); color: var(--text-2); }
.dl-overlay { position: fixed; inset: 0; z-index: 10; }
.dl-dropdown {
  position: absolute; right: 0; top: calc(100% + 4px); z-index: 11;
  background: var(--surface); border: 1px solid var(--border); border-radius: 6px;
  box-shadow: 0 4px 12px rgba(0,0,0,.1); min-width: 90px; overflow: hidden; white-space: nowrap;
}
.dl-opt {
  display: block; width: 100%; text-align: left; padding: 7px 12px;
  background: none; border: none; font-size: 13px; cursor: pointer; color: var(--text-2);
}
.dl-opt:hover { background: var(--hover); }
</style>
