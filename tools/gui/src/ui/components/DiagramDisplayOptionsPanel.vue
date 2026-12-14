<script setup lang="ts">
/**
 * The display options for one diagram: colour the elements by an attribute, print values with them, and
 * draw a legend explaining the notation.
 *
 * Called what it is. It was headed "Reading" — the word this codebase uses internally for an ad-hoc,
 * unpersisted view of a diagram — which says nothing to somebody looking at a panel of checkboxes and
 * wondering what it adjusts.
 *
 * **Unobtrusive by construction.** It is folded away by default and, folded, still says what is
 * active — a reader who set a heat map, scrolled, and came back must not have to reopen the panel to
 * find out why the picture is orange. Inside, one row per entity type and specialization the diagram
 * actually draws, each folding to its attributes; nothing is offered that no drawn element could
 * answer for.
 *
 * **What reads across the diagram comes first.** Colouring is by attribute name and applies to every
 * drawn entity that has one, so an attribute several types declare identically is a global reading —
 * and burying it inside each type's fold would say the opposite. Those rows sit above the types,
 * unfolded, and their members still appear in their own type folds where the per-type presence count
 * lives. A name several types declare *differently* is called out instead of quietly left out: it can
 * still be coloured by, globally, and it would put two meanings on one scale.
 *
 * **The rows are the server's answer, in the server's order.** Which types occur, which attributes
 * they declare, which of those a colour can read and how many drawn elements carry a value are all
 * `/attribute-panel`'s answers. Re-sorting or re-deciding any of them here would be a second opinion
 * about the model, and the two would disagree on the first schema this component has not seen.
 *
 * **Every option is a checkbox.** Colour and print are independent yes/no choices per attribute,
 * and the legend is a third, for the diagram rather than an attribute. Colouring happens to admit
 * at most one yes — a fill can only be one colour — so checking a second attribute's colour
 * unchecks the first; that limit is a fact about a fill, not a rule about the control, which is why
 * it is not a radio group. A radio could not be unset by clicking the one already chosen either, so
 * turning a colouring off would have needed a Reset button somewhere else on the page. With
 * checkboxes there is nothing for one to do.
 *
 * **A colouring shows its key, and the key is editable.** Checking `colour` unfolds the mapping under
 * the row: a gradient's two ends, or one swatch per member of a value set. Each swatch is a colour
 * input, so a reader picks the colours they want for the attribute in front of them — no rule to
 * author, no declaration to add, and a picker rather than a hex field to type into. Where they have
 * changed nothing the swatches show the declared colours, which come from the same generated tables
 * the renderer resolves, so an untouched key and its picture cannot disagree.
 */
import { computed, ref } from 'vue'
import type { AttributeOffer, DiagramAttributePanel, TypeOffer } from '../../domain/schemas/diagrams'
import {
  isEmptyLens, withElementKindColouring, withLegend, withMemberColour, withRampEnd,
  type ElementKindColouring, type ReadingLens,
} from '../../domain/readingLens'
import { AD_HOC_RAMP_TOKENS } from '../../domain/types.generated'
import { tokenColor } from '../lib/viewpointStyleTokens'
import DiagramDisplayOptionsAttributeRow from './DiagramDisplayOptionsAttributeRow.vue'
import {
  colourKey, foldSummary, lensSummary, panelHint, typeOfferLabel, type ColourStep,
} from './DiagramDisplayOptionsPanel.helpers'

const props = defineProps<{ panel: DiagramAttributePanel | null; lens: ReadingLens; busy?: boolean }>()
/** What each treatment of the element-kind colouring is called, and what it does on hover.
 *
 * "Keep" and "Remove" rather than the wire's `keep`/`drop`: a reader is choosing what happens to the
 * colours in front of them, not naming a mode. The consequence — one fill channel carrying this
 * attribute, or two carrying it and the element kind — is the whole basis for choosing, so it is on
 * the control rather than in a paragraph above it. */
const KIND_COLOURING_CHOICES: readonly {
  value: ElementKindColouring; label: string; title: string
}[] = [
  {
    value: 'keep',
    label: 'Keep',
    title: 'Elements this attribute says nothing about keep the colour of their kind, so the diagram '
      + 'shows both colourings at once',
  },
  {
    value: 'drop',
    label: 'Remove',
    title: 'Elements this attribute says nothing about take the same colour as its unset value, so '
      + 'the fill shows this attribute and nothing else',
  },
]

const emit = defineEmits<{ 'update:lens': [ReadingLens] }>()

const open = ref(false)
const unfolded = ref(new Set<string>())

const rowKey = (offer: TypeOffer) => `${offer.entity_type}/${offer.specialization}`
const isUnfolded = (offer: TypeOffer) => unfolded.value.has(rowKey(offer))
const toggleFold = (offer: TypeOffer) => {
  const next = new Set(unfolded.value)
  if (!next.delete(rowKey(offer))) next.add(rowKey(offer))
  unfolded.value = next
}

const summary = computed(() => lensSummary(props.lens))
const hint = computed(() => panelHint(props.panel))
const active = computed(() => !isEmptyLens(props.lens))

// The two ends of an ad-hoc ramp, resolved through the same adapter every other surface resolves a
// style token through, from the endpoints the server declares. Nothing about the gradient is decided
// here — this is the key to the picture, not a second opinion about it.
const rampEnds: readonly [string, string] = [
  tokenColor(AD_HOC_RAMP_TOKENS[0]),
  tokenColor(AD_HOC_RAMP_TOKENS[1]),
]
const keyFor = (attribute: AttributeOffer) => colourKey(attribute, rampEnds, props.lens)


// A colour input always reports `#rrggbb`, which is what the wire and the renderer both want, so the
// value goes through untouched — the server validates it again regardless, because a query string is
// not a trusted source however this page behaves.
const pick = (step: ColourStep, colour: string) => emit(
  'update:lens',
  step.kind === 'member'
    ? withMemberColour(props.lens, step.member, colour)
    : withRampEnd(props.lens, step.end, colour, rampEnds),
)
</script>

<template>
  <section
    class="reading"
    :class="{ 'reading--active': active }"
  >
    <button
      class="reading__toggle"
      type="button"
      :aria-expanded="open"
      @click="open = !open"
    >
      <span
        class="chev"
        :class="{ 'chev--open': open }"
        aria-hidden="true"
      >›</span>
      <span class="reading__title">Display options</span>
      <span
        v-if="summary"
        class="reading__summary"
      >{{ summary }}</span>
      <span
        v-else-if="hint"
        class="reading__hint"
      >{{ hint }}</span>
      <span
        v-if="busy"
        class="reading__busy"
        role="status"
      >rendering…</span>
    </button>

    <div
      v-if="open"
      class="reading__body"
    >
      <p
        v-if="panel === null"
        class="reading__note"
      >
        Loading what this diagram can be read by…
      </p>
      <template v-else>
        <!-- One control, not one per mark. Which marks the legend can show is the diagram's
             answer; a reader wants the legend or does not. Offered only where the diagram has
             notation to explain, so the control is never one that produces nothing.

             Outside the "nothing to colour" branch below, because the two are independent: a
             diagram can carry every ArchiMate relationship and no attribute at all, and nesting
             this under the attribute check withheld the legend from exactly those diagrams. -->
        <label
          v-if="panel.can_explain_notation"
          class="marks attr__control"
        >
          <input
            type="checkbox"
            :checked="lens.legend"
            @change="emit('update:lens', withLegend(lens))"
          >
          Explain the notation, in the image
        </label>

        <!-- A diagram-level choice, like the legend, and for the same reason: there is one colouring
             at a time, so what happens to the element-kind colours is a fact about the picture rather
             than about an attribute. Offered only while an attribute colouring is on, because without
             one there is nothing to make room for and removing the kind colours would blank the
             diagram. -->
        <div
          v-if="lens.colourBy"
          class="kinds"
        >
          <span class="kinds__label">Element-kind colours</span>
          <button
            v-for="choice in KIND_COLOURING_CHOICES"
            :key="choice.value"
            class="kinds__choice"
            type="button"
            :class="{ 'kinds__choice--on': lens.elementKindColouring === choice.value }"
            :aria-pressed="lens.elementKindColouring === choice.value"
            :title="choice.title"
            @click="emit('update:lens', withElementKindColouring(lens, choice.value))"
          >
            {{ choice.label }}
          </button>
        </div>

        <!-- Two messages, because dropping the attribute-less rows made one sentence cover two
             different facts. "Draws no model entities" was said of a diagram placing thirteen of
             them, whose types simply declare nothing to colour by — which a reader can act on by
             declaring an attribute, and the wrong message told them not to bother. -->
        <p
          v-if="panel.types.length === 0"
          class="reading__note"
        >
          {{ !panel.restyles_by_attribute
            ? 'Colouring and printing by attribute are not offered here: this diagram type does not draw its '
              + 'elements in a form they can restyle.'
            : panel.drawn === 0
              ? 'This diagram draws no model entities, so there is nothing to colour or print.'
              : `The ${panel.drawn} ${panel.drawn === 1 ? 'entity' : 'entities'} this diagram draws `
                + 'declare no attributes, so there is nothing to colour or print.' }}
        </p>

        <!-- Either half is reason to show this. The disputed line used to sit inside the shared
             check, so a diagram whose only cross-type attributes *disagreed* showed nothing at all —
             which is precisely the silence naming them is meant to break. -->
        <div
          v-if="panel.shared.length || panel.disputed.length"
          class="across"
        >
          <p
            v-if="panel.shared.length"
            class="across__head"
          >
            Across every type that declares it
          </p>
          <ul
            v-if="panel.shared.length"
            class="attrs attrs--across"
          >
            <DiagramDisplayOptionsAttributeRow
              v-for="offer in panel.shared"
              :key="offer.attribute.name"
              :attribute="offer.attribute"
              :lens="lens"
              :on-rows="offer.on_rows"
              :colour-key="keyFor(offer.attribute)"
              :gradients="panel.gradients ?? []"
              @update:lens="emit('update:lens', $event)"
              @pick="pick"
            />
          </ul>
          <p
            v-if="panel.disputed.length"
            class="across__disputed"
          >
            Declared differently by different types, so one colouring would mix two meanings:
            {{ panel.disputed.join(', ') }}
          </p>
        </div>

        <div
          v-for="offer in panel.types"
          :key="rowKey(offer)"
          class="type"
        >
          <button
            class="type__head"
            type="button"
            :aria-expanded="isUnfolded(offer)"
            @click="toggleFold(offer)"
          >
            <span
              class="chev"
              :class="{ 'chev--open': isUnfolded(offer) }"
              aria-hidden="true"
            >›</span>
            <span class="type__name">{{ typeOfferLabel(offer) }}</span>
            <span class="type__drawn">{{ offer.drawn }} drawn</span>
            <span class="type__summary">{{ foldSummary(offer, lens) }}</span>
          </button>

          <ul
            v-if="isUnfolded(offer) && offer.attributes.length"
            class="attrs"
          >
            <DiagramDisplayOptionsAttributeRow
              v-for="attribute in offer.attributes"
              :key="attribute.name"
              :attribute="attribute"
              :lens="lens"
              :colour-key="keyFor(attribute)"
              :gradients="panel.gradients ?? []"
              @update:lens="emit('update:lens', $event)"
              @pick="pick"
            />
          </ul>
        </div>
      </template>
    </div>
  </section>
</template>

<style scoped>
.reading { border: 1px solid var(--border); border-radius: 6px; background: var(--surface); font-size: 0.85rem; }
.reading--active { border-color: var(--accent); }
.reading__toggle {
  display: flex; align-items: baseline; gap: 0.5rem; width: 100%; padding: 0.4rem 0.6rem;
  background: none; border: none; cursor: pointer; text-align: left; font: inherit;
}
.reading__title { font-weight: 600; }
.reading__summary { color: var(--accent); }
.reading__hint, .reading__busy, .type__drawn, .type__summary { color: var(--muted); font-size: 0.8rem; }
.reading__busy { margin-left: auto; }
.reading__body { padding: 0 0.6rem 0.6rem; }
.reading__note { color: var(--muted); margin: 0.2rem 0; }
.chev { display: inline-block; transition: transform 0.12s; }
.chev--open { transform: rotate(90deg); }
.marks {
  display: inline-flex; align-items: baseline; gap: 0.3rem; padding: 0.35rem 0 0.4rem;
  cursor: pointer; font-size: 0.8rem; color: var(--text-2);
}
/* A labelled pair rather than a checkbox: "keep" and "remove" are both positive descriptions of a
   picture, and a checkbox would have to name one of them as the absence of the other. */
.kinds { display: flex; align-items: center; gap: 0.35rem; padding: 0 0 0.45rem; flex-wrap: wrap; }
.kinds__label { color: var(--muted); font-size: 0.8rem; }
.kinds__choice {
  padding: 0.15rem 0.45rem; font: inherit; font-size: 0.78rem; color: var(--text-2); cursor: pointer;
  background: var(--surface); border: 1px solid var(--border); border-radius: 4px;
}
.kinds__choice--on { border-color: var(--accent); color: var(--accent-strong); background: var(--accent-soft); }
.across { border-top: 1px solid var(--hair); padding-bottom: 0.2rem; }
.across__head { margin: 0.35rem 0 0.1rem; font-size: 0.8rem; color: var(--muted); }
.across__disputed { margin: 0.2rem 0 0 1.2rem; font-size: 0.75rem; color: var(--warn); }
.attrs--across { margin-left: 1.2rem; }
.type { border-top: 1px solid var(--hair); }
.type__head {
  display: flex; align-items: baseline; gap: 0.5rem; width: 100%; padding: 0.35rem 0;
  background: none; border: none; cursor: pointer; text-align: left; font: inherit;
}
.type__name { font-family: ui-monospace, monospace; }
.type__summary { margin-left: auto; }
.attrs { list-style: none; margin: 0 0 0.3rem 1.2rem; padding: 0; }
</style>
