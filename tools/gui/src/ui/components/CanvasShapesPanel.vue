<script setup lang="ts">
/**
 * The optional Shapes panel (owner 2026-11-27): left of the canvas, hidden by default, it lists the *new* kinds a
 * diagram type may hold, in the type's groups (ArchiMate by layer), each with its type's glyph. Kinds only — no
 * entry is disabled and no reason is given: a drag answers where it is released, as the menu there would.
 */
import CanvasKindGlyph from './CanvasKindGlyph.vue'
import type { ShapeGroup } from './canvasShapes'

defineProps<{ groups: readonly ShapeGroup[] }>()
const emit = defineEmits<{ close: []; press: [event: PointerEvent, kind: string, label: string] }>()
</script>

<template>
  <aside
    class="shapes"
    aria-label="Shapes"
    data-testid="shapes-panel"
  >
    <header class="shapes__head">
      <h2>Shapes</h2>
      <button
        type="button"
        class="shapes__close"
        aria-label="Close the Shapes panel"
        @click="emit('close')"
      >
        ×
      </button>
    </header>
    <p class="shapes__hint">
      Drag onto the diagram. Right-click there offers the same, for that place.
    </p>
    <section
      v-for="group in groups"
      :key="group.key"
      class="shapes__group"
    >
      <h3 v-if="group.heading">
        {{ group.heading }}
      </h3>
      <ul>
        <li
          v-for="one in group.kinds"
          :key="one.kind"
        >
          <button
            type="button"
            class="shapes__kind"
            :data-kind="one.kind"
            @pointerdown="emit('press', $event, one.kind, one.label)"
          >
            <CanvasKindGlyph
              :type="one.kind"
              :size="16"
            />{{ one.label }}
          </button>
        </li>
      </ul>
    </section>
  </aside>
</template>

<style scoped>
.shapes { width: 196px; flex: none; overflow-y: auto; padding: 10px 12px; border: 1px solid var(--border);
  border-radius: 8px; background: var(--surface); font-size: 13px; }
.shapes__head { display: flex; align-items: center; justify-content: space-between; }
.shapes__head h2 { margin: 0; font-size: 11px; letter-spacing: .08em; text-transform: uppercase;
  color: var(--text-muted); }
.shapes__close { border: none; background: none; cursor: pointer; color: var(--text-muted); font-size: 16px; }
.shapes__hint { margin: 6px 0 10px; color: var(--text-muted); font-size: 12px; line-height: 1.4; }
.shapes__group { border-top: 1px solid var(--border); padding-top: 6px; margin-top: 6px; }
.shapes__group:first-of-type { border-top: none; }
.shapes__group h3 { margin: 4px 0; font-size: 10px; letter-spacing: .08em; text-transform: uppercase;
  color: var(--text-muted); }
.shapes ul { list-style: none; margin: 0; padding: 0; }
.shapes__kind { display: flex; align-items: center; gap: 8px; width: 100%; padding: 5px 4px; border: none;
  border-radius: 6px; background: none; color: inherit; font: inherit; text-align: left; cursor: grab;
  touch-action: none; }
.shapes__kind:hover, .shapes__kind:focus-visible { background: var(--surface-hover, rgba(37, 99, 235, .08)); }
</style>
