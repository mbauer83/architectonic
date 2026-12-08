import { Effect } from 'effect'
import type { CandidatePictureRepository } from '../../ports/CandidatePictureRepository'
import { DiagramLayoutGeometrySchema, ShapeDrawingsSchema } from '../../domain/schemas/diagramLayoutGeometry'
import { PictureContextSchema } from '../../domain/schemas/diagrams'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { buildUrl, fetchJson, postJson } from './httpTransport'

const pictureUrl = (id: string, part = '', on?: string): string =>
  buildUrl(`/candidates/${encodeIdentitySegment(id)}/picture${part}`, { diagram: on || undefined })

/** The candidate picture's half of the HTTP adapter. */
export const candidatePictureMethods = (): CandidatePictureRepository => ({
  readCandidatePictureContext: (id, on) => fetchJson(pictureUrl(id, '/context', on), PictureContextSchema),
  readCandidatePicture: (id, on) => fetchJson(pictureUrl(id, '', on), DiagramLayoutGeometrySchema),
  previewCandidatePicture: (id, composition, on) =>
    postJson(pictureUrl(id, '/preview', on), composition, DiagramLayoutGeometrySchema),
  drawCandidatePictureShapes: (id, shapes) =>
    postJson(pictureUrl(id, '/shapes/preview'), { shapes }, ShapeDrawingsSchema)
      .pipe(Effect.map((answer) => answer.drawings)),
})
