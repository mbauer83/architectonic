/**
 * B29: the drawing controls are built from the rendering options the diagram's type declares, seeded from what the
 * diagram stores, and sent whole on a save.
 */
import { describe, expect, it } from 'vitest'
import { Effect } from 'effect'
import { nextTick, ref } from 'vue'
import type { ModelService } from '../../../application/ModelService'
import type { DiagramStructure } from '../../../domain/schemas/diagramStructure'
import { useDiagramRenderingOptions } from '../useDiagramRenderingOptions'

const direction = {
  name: 'direction', label: 'Direction', description: 'Which way it reads.', default: 'top_to_bottom',
  values: [{ value: 'top_to_bottom', label: 'Top to bottom' }, { value: 'left_to_right', label: 'Left to right' }],
  switch: null,
}
const markers = {
  name: 'type_markers', label: 'Type markers', description: 'Glyphs or not.', default: 'icons',
  values: [{ value: 'icons', label: 'Glyphs' }, { value: 'labels', label: 'Names only' }],
  switch: null,
}
const structures: Record<string, readonly (typeof direction)[]> = {
  'archimate-application': [direction, markers],
  activity: [],
}
const service = {
  getDiagramTypeStructure: (type: string) =>
    Effect.succeed({ rendering_options: structures[type] ?? [] } as unknown as DiagramStructure),
} as unknown as Pick<ModelService, 'getDiagramTypeStructure'>

const opened = async (type: string) => {
  const diagramType = ref<string | undefined>(type)
  const drawing = useDiagramRenderingOptions(service, diagramType)
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
  return { drawing, diagramType }
}

describe('drawing controls built from the type’s declaration (B29)', () => {
  it('offers what the type declares, each at its default until the diagram states otherwise', async () => {
    const { drawing } = await opened('archimate-application')

    expect(drawing.offered.value.map((o) => o.name)).toEqual(['direction', 'type_markers'])
    expect(drawing.forWrite()).toEqual({ direction: 'top_to_bottom', type_markers: 'icons' })
  })

  it('seeds from the stored values and sends a choice back with the rest', async () => {
    const { drawing } = await opened('archimate-application')
    drawing.seed({ type_markers: 'labels' })

    drawing.choose('direction', 'left_to_right')

    expect(drawing.forWrite()).toEqual({ direction: 'left_to_right', type_markers: 'labels' })
  })

  it('shows a stored value the type does not declare at the default rather than sending it', async () => {
    const { drawing } = await opened('archimate-application')
    drawing.seed({ direction: 'diagonal' })

    expect(drawing.valueOf(direction)).toBe('top_to_bottom')
  })

  it('offers nothing and sends nothing for a type that declares no option', async () => {
    const { drawing } = await opened('activity')

    expect(drawing.offered.value).toEqual([])
    expect(drawing.forWrite()).toEqual({})
  })
})
