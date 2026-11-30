<script setup lang="ts">
/**
 * What an account may do here, as a grid of places by kinds of artifact. A cell of the engagement can be
 * opened to ask why; the enterprise baseline's cells answer for every engagement and are not opened here.
 */
import { computed } from 'vue'
import type { MaskCell } from '../../domain/schemas/access'
import {
  ENTERPRISE_REPOSITORY, accessGrid, cellWords, kindName, placeName, type GridPlace,
} from '../../domain/accessGrid'

const props = defineProps<{ cells: readonly MaskCell[], openKey?: string | null }>()
const emit = defineEmits<{ open: [place: GridPlace, kind: string] }>()

const grid = computed(() => accessGrid(props.cells))
const shade = (place: GridPlace, kind: string): string => {
  const cell = grid.value.at(place, kind)
  if (cell?.write === true) return 'grid__cell--write'
  return cell?.read === true ? 'grid__cell--read' : 'grid__cell--none'
}
</script>

<template>
  <div class="grid-wrap">
    <p class="grid__legend">
      <span class="grid__swatch grid__cell--write" /> read · write
      <span class="grid__swatch grid__cell--read" /> read
      <span>— nothing</span>
    </p>
    <table
      class="grid"
      data-testid="access-grid"
    >
      <thead>
        <tr>
          <th />
          <th
            v-for="kind in grid.kinds"
            :key="kind"
            scope="col"
          >
            {{ kindName(kind) }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="place in grid.places"
          :key="place.key"
        >
          <th scope="row">
            {{ placeName(place) }}
          </th>
          <td
            v-for="kind in grid.kinds"
            :key="kind"
            :class="shade(place, kind)"
          >
            <button
              v-if="place.repository !== ENTERPRISE_REPOSITORY"
              type="button"
              class="grid__open"
              :class="{ 'grid__open--current': openKey === `${place.key}|${kind}` }"
              :aria-label="`${placeName(place)}, ${kindName(kind)}: ${cellWords(grid.at(place, kind))}. Why?`"
              @click="emit('open', place, kind)"
            >
              {{ cellWords(grid.at(place, kind)) }}
            </button>
            <span v-else>{{ cellWords(grid.at(place, kind)) }}</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.grid-wrap { overflow-x: auto; }
.grid__legend { display: flex; gap: 6px; align-items: center; font-size: 12px; color: var(--muted); margin: 0 0 8px; }
.grid__swatch { display: inline-block; width: 12px; height: 12px; border: 1px solid var(--border); margin-left: 8px; }
.grid { border-collapse: collapse; background: var(--surface); border: 1px solid var(--border); font-size: 13px; }
.grid th, .grid td { border: 1px solid var(--hair); padding: 0; text-align: center; }
.grid thead th {
  padding: 8px 10px; font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .05em;
  color: var(--muted); background: var(--hover);
}
.grid tbody th { padding: 8px 10px; text-align: left; font-weight: 600; }
.grid__cell--write { background: var(--ok-soft); color: var(--ok-text); }
.grid__cell--read { background: var(--info-soft); color: var(--info-text); }
.grid__cell--none { color: var(--faint); }
.grid__open {
  width: 100%; padding: 8px 10px; border: 2px solid transparent; background: none; color: inherit; font: inherit;
  cursor: pointer;
}
.grid__open:hover { text-decoration: underline; }
.grid__open--current { border-color: var(--accent); }
</style>
