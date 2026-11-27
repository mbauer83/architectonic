<script setup lang="ts">
/**
 * The filing tree in the assurance nav: which group each analysis is in, and what each analysis
 * wrote.
 *
 * The analogue of the architecture side's group nav tree, and the reason the left nav is worth
 * having: without it the only route to an analysis is a picker above the node list, so "what
 * analyses exist and what is in them" is a question the surface could not answer at a glance.
 *
 * Three requests, not one per analysis: groups, analyses, and the whole visible node list, joined
 * here. A request per analysis would turn opening a nav into a dozen round trips against an
 * encrypted store.
 *
 * A locked store is not an error here. The nav sits beside content that says so already, and a
 * second red message in the sidebar adds nothing.
 */
import { fetchEveryPage } from '../lib/everyPage'
import { computed, onMounted, ref } from 'vue'
import NavTree from './NavTree.vue'
import { decodeAnalysisList, decodeGroupList } from '../../domain/schemas/assurance-analyses'
import {
  buildFilingTree,
  type AssuranceAnalysis,
  type AssuranceGroup,
  type AssuranceTreeNode,
} from './AssuranceFilingTree.helpers'

const props = defineProps<{
  /** Highlighted analysis, so the tree agrees with the list beside it. */
  selectedKey?: string | null
}>()

const groups = ref<AssuranceGroup[]>([])
const analyses = ref<AssuranceAnalysis[]>([])
const nodes = ref<AssuranceTreeNode[]>([])
const loading = ref(true)
const locked = ref(false)

const tree = computed(() => buildFilingTree(groups.value, analyses.value, nodes.value))

/** The body, or null when the store is locked or the read failed — both of which leave the tree empty
 *  rather than saying anything: the content beside it already reports a locked store. Typed `unknown`
 *  because null is one of its inhabitants, and this surface never receives a bare null body. */
async function readBody(url: string): Promise<unknown> {
  const response = await fetch(url)
  if (response.status === 423) {
    locked.value = true
    return null
  }
  return response.ok ? await response.json() : null
}

/** The nodes list has no decoder yet, so this one still asserts its shape. Named so, rather than
 *  looking like the decoded reads beside it. A page: every one is walked, so the tree files them all. */
async function readUncheckedPages<T>(url: string): Promise<T[]> {
  const read = await fetchEveryPage<T>(url)
  if (!read.ok && read.status === 423) locked.value = true
  return read.ok ? read.items : []
}

async function readDecoded<T>(url: string, decode: (body: unknown) => T[]): Promise<T[]> {
  const body = await readBody(url)
  return body === null ? [] : decode(body)
}

onMounted(async () => {
  try {
    const [loadedGroups, loadedAnalyses, loadedNodes] = await Promise.all([
      readDecoded<AssuranceGroup>('/api/assurance/groups', decodeGroupList),
      readDecoded<AssuranceAnalysis>('/api/assurance/analyses', decodeAnalysisList),
      readUncheckedPages<AssuranceTreeNode>('/api/assurance/nodes'),
    ])
    groups.value = loadedGroups
    analyses.value = loadedAnalyses
    nodes.value = loadedNodes
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="filing-tree">
    <p
      v-if="loading"
      class="filing-tree__state"
    >
      Loading…
    </p>
    <p
      v-else-if="locked"
      class="filing-tree__state"
    >
      Store locked.
    </p>
    <NavTree
      v-else
      :nodes="tree"
      :selected-key="props.selectedKey ?? null"
      empty-message="No analyses yet. Start one above."
    />
  </div>
</template>

<style scoped>
.filing-tree { padding: 2px 0; }
.filing-tree__state { font-size: 12px; color: var(--muted); padding: 4px 14px; margin: 0; }
</style>
