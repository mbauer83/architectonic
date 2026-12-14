<script setup lang="ts">
/**
 * The layout rule breaches the canvas marks while its layout is checked (`canvasDrawing.breachMarksOf`):
 * a thin dashed band along the stretch that breaks a rule, or a thin dashed outline round each end, never smaller
 * on screen than a pointer's target (`outlineOf`), and
 * what is broken and what to do said on hover over the mark, its outline included. Quiet by design (owner): no
 * tints, and no words on the picture until a reader asks — a shape outlined, once selected or reached by the
 * keyboard, has its findings beside it (*findings*), at one size on screen whatever the zoom; a banded line, once the
 * pointer rests on it or it is selected, has its own below its band, by the same note.
 */
import { heightOf, widthOf } from '../../../domain/layout/geometry'
import type { Extent } from '../../../domain/layout/geometry'
import { breachFinding } from '../../../domain/layout/canvasBreaches'
import { LINE_BAND } from '../../../domain/layout/canvasRouteEdits'
import { TAG_BAND, TAG_FONT, TAG_GAP } from './arrangingWarnings'
import type { LayoutGeometry } from '../../../domain/schemas/diagramLayoutGeometry'
import type { BreachMark } from './canvasDrawing'
import type { FindingsNote } from './useBreachFindings'
import { outlineOf, outlineOfShortBand, pointsAttribute } from './canvasDrawing'

const props = defineProps<{
  marks: readonly BreachMark[]; geometry: LayoutGeometry | null
  /** The outlined shapes selected or under the keyboard, each with what it breaks; *pixel*: one screen pixel. */
  findings?: readonly FindingsNote[]
  pixel?: number
}>()

/** The findings as lines of words of at most this many characters, broken between words. */
const WIDE = 60
const linesOf = (findings: readonly string[]): string[] => findings.flatMap((finding) =>
  finding.split(' ').reduce<string[]>((lines, word) => {
    const last = lines.at(-1)
    if (last !== undefined && `${last} ${word}`.length <= WIDE) lines[lines.length - 1] = `${last} ${word}`
    else lines.push(word)
    return lines
  }, []))
const unit = (): number => props.pixel ?? 1
/** A mark's outlines as drawn: round each end or area, and round a band too short on screen to find. */
const outlinesOf = (mark: BreachMark): Extent[] => {
  const short = outlineOfShortBand(mark.breach.at, unit())
  return [...mark.frames.map((extent) => outlineOf(extent, unit())), ...(short ? [short] : [])]
}
/** Where a shape's findings are said: below it, or below the warning tag set under it (*below*), at the
 * warnings' size on screen. */
const noteOf = (shape: { readonly extent: Extent; readonly findings: readonly string[]; readonly below?: number }) => {
  const lines = linesOf(shape.findings)
  const y = shape.below === undefined ? shape.extent.bottom + TAG_GAP * unit()
    : shape.below + (2 * TAG_GAP + TAG_BAND + TAG_GAP) * unit()
  return {
    lines, x: shape.extent.left, y,
    width: Math.max(...lines.map((one) => one.length)) * TAG_FONT * 0.56 * unit() + 12 * unit(),
    height: lines.length * TAG_BAND * unit() + 4 * unit(), font: TAG_FONT * unit(), rx: 3 * unit(),
  }
}
</script>

<template>
  <g
    class="lab-breaches"
    data-testid="layout-breaches"
  >
    <g
      v-for="mark in marks"
      :key="mark.key"
      :class="`lab-breach-mark lab-breach--${mark.breach.tier}`"
      :data-rule="mark.breach.rule"
    >
      <title>{{ breachFinding(mark.breach, geometry) }}</title>
      <polyline
        v-if="mark.breach.at.length >= 2"
        :points="pointsAttribute(mark.breach.at)"
        class="lab-breach-band"
      />
      <template
        v-for="(outline, end) in outlinesOf(mark)"
        :key="end"
      >
        <rect
          :x="outline.left"
          :y="outline.top"
          :width="widthOf(outline)"
          :height="heightOf(outline)"
          class="lab-breach-frame"
        />
        <!-- What a pointer finds the outline by: a band as wide as a line's, over the dashes. -->
        <rect
          :x="outline.left"
          :y="outline.top"
          :width="widthOf(outline)"
          :height="heightOf(outline)"
          class="lab-breach-hit"
          :stroke-width="`${LINE_BAND}px`"
          data-testid="layout-breach-outline"
        />
      </template>
    </g>
    <g
      v-for="shape in findings ?? []"
      :key="`findings:${shape.key}`"
      class="lab-breach-findings"
      role="note"
      :aria-label="shape.findings.join(' ')"
      :data-alias="shape.alias"
      :data-line="shape.line"
      data-testid="layout-findings"
    >
      <rect
        class="lab-breach-note"
        :x="noteOf(shape).x"
        :y="noteOf(shape).y"
        :width="noteOf(shape).width"
        :height="noteOf(shape).height"
        :rx="noteOf(shape).rx"
      />
      <text
        v-for="(words, line) in noteOf(shape).lines"
        :key="line"
        class="lab-breach-words"
        :x="noteOf(shape).x + 6 * unit()"
        :y="noteOf(shape).y + (line + 1) * TAG_BAND * unit() - 3 * unit()"
        :font-size="noteOf(shape).font"
      >
        {{ words }}
      </text>
    </g>
  </g>
</template>

<style scoped>
/* An annotation, never line styling: a band wider than the line, thin and dashed, and an outline round
   an end. Neither fills anything. */
.lab-breach-mark { --breach: var(--paper-error); }
.lab-breach-mark.lab-breach--soft { --breach: var(--paper-warn); }
.lab-breach-band {
  fill: none; stroke: var(--breach); stroke-width: 6px; stroke-dasharray: 2 3; stroke-linecap: butt;
  opacity: 0.45;
}
.lab-breach-frame { fill: none; stroke: var(--breach); stroke-width: 1px; stroke-dasharray: 4 3; opacity: 0.8; }
/* A band lets the pointer through to its line, which is hovered and pressed by its own wider band: the line then
   says what the band marks (`useBreachFindings`). An outline is found by its own band (`lab-breach-hit`). */
.lab-breach-band { vector-effect: non-scaling-stroke; pointer-events: none; }
.lab-breach-frame { vector-effect: non-scaling-stroke; pointer-events: stroke; }
.lab-breach-hit {
  fill: none; stroke: transparent; vector-effect: non-scaling-stroke; pointer-events: stroke;
}
.lab-breach-note {
  fill: var(--paper-error-soft); stroke: var(--paper-error); stroke-width: 1px; vector-effect: non-scaling-stroke;
}
.lab-breach-findings { pointer-events: none; }
.lab-breach-words { fill: var(--paper-error-text, var(--paper-error)); font-family: system-ui, sans-serif; }
</style>
