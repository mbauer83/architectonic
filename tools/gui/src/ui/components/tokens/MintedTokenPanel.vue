<script setup lang="ts">
/**
 * A new token, shown once. *Copy* has the focus; the client configuration beside it reads the token
 * from an environment variable or a file, so no snippet ever contains it.
 */
import { nextTick, onMounted, ref } from 'vue'
import type { ClientSnippet, MintedToken } from '../../../domain/schemas/access'
import { copyText } from '../../lib/clipboard'

defineProps<{ minted: MintedToken, snippets: readonly ClientSnippet[] }>()
const emit = defineEmits<{ stored: [] }>()

const copyButton = ref<HTMLButtonElement | null>(null)
const copied = ref(false)
onMounted(async () => {
  await nextTick()
  copyButton.value?.focus()
})
const copy = async (text: string): Promise<void> => {
  await copyText(text)
  copied.value = true
}
</script>

<template>
  <section
    class="card minted"
    data-testid="new-token"
  >
    <h2 class="section-title minted__title">
      Your new token: {{ minted.record.name }}
    </h2>
    <p class="page-lead">
      Copy it now; it is not shown again. Keep it in a file only you can read or in an environment variable,
      never in a project file.
    </p>
    <div class="actions minted__secret">
      <code data-testid="token-text">{{ minted.token }}</code>
      <button
        ref="copyButton"
        type="button"
        class="btn btn--primary"
        @click="copy(minted.token)"
      >
        {{ copied ? 'Copied' : 'Copy' }}
      </button>
    </div>
    <div
      v-for="snippet in snippets"
      :key="snippet.id"
      class="minted__snippet"
    >
      <h3>{{ snippet.title }}</h3>
      <pre :data-snippet="snippet.id">{{ snippet.text }}</pre>
      <button
        type="button"
        class="btn btn--small"
        @click="copyText(snippet.text)"
      >
        Copy
      </button>
    </div>
    <div class="actions">
      <button
        type="button"
        class="btn"
        @click="emit('stored')"
      >
        I have stored it
      </button>
    </div>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.minted { border-color: var(--accent); display: flex; flex-direction: column; gap: 8px; margin-bottom: 20px; }
.minted__title { margin-top: 0; }
.minted__secret code {
  word-break: break-all; background: var(--code-bg); color: var(--code-text); padding: 6px 8px; border-radius: 4px;
}
.minted__snippet h3 { font-size: 13px; font-weight: 600; margin: 8px 0 4px; }
.minted__snippet pre {
  background: var(--code-bg); color: var(--code-text); border-radius: 6px; padding: 10px; margin: 0 0 4px;
  overflow-x: auto; white-space: pre-wrap; word-break: break-all; font-size: 12px;
}
</style>
