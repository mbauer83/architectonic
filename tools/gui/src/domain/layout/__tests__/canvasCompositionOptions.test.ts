// B200: a box switch the canvas session turns is staged as the session's rendering option and sent with the
// preview and the save, which apply it on the server; a session that turns none sends none, keeping the stored.
import { describe, expect, it } from 'vitest'
import type { DrawnMembership } from '../diagramMembership'
import { composeCanvas } from '../canvasComposition'

const drawn: DrawnMembership = {
  name: 'View', diagram_type: 'archimate-layered', entity_ids: ['APP@1700000000.AAAAAA.a'], connection_ids: [],
}

describe('the rendering options a canvas session states', () => {
  it('go with the preview and the save', () => {
    const { preview, write } = composeCanvas(drawn, { options: { layer_boxes: 'own' } }, new Set())
    expect(write.rendering_options).toEqual({ layer_boxes: 'own' })
    expect(preview.rendering_options).toEqual({ layer_boxes: 'own' })
  })

  it('are not sent where the session turned none', () => {
    expect('rendering_options' in composeCanvas(drawn, {}, new Set()).write).toBe(false)
  })
})
