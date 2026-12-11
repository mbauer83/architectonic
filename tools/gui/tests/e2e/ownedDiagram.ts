/**
 * A diagram a spec owns: made from a fixture the spec names before its tests run, and deleted after them.
 *
 * A spec that drove a diagram of the self-model as its fixture failed whenever the model was enriched — seven
 * sequence specs broke when the diagram they opened gained a lifeline (B179). A fixture here is frozen with the
 * spec: what the spec reads and clicks stays what it was written against, whatever the model goes on to say.
 */
import { expect, test } from '@playwright/test'

/** What a diagram is made from: the body `POST /api/diagrams` takes, less what the spec does not decide. */
export interface DiagramFixture {
  diagram_type: string
  name: string
  entity_ids?: string[]
  connection_ids?: string[]
  diagram_entities?: Record<string, unknown>
  layout?: Record<string, unknown>
  authored_groupings?: Record<string, unknown>[]
}

/** Registers the make and the delete in the calling spec; `id()` is the made diagram's id once its tests run. */
export const ownedDiagram = (fixture: DiagramFixture): { id: () => string } => {
  let made = ''
  test.beforeAll(async ({ request }) => {
    const answer = await request.post('/api/diagrams', {
      data: { entity_ids: [], connection_ids: [], ...fixture, dry_run: false },
    })
    const text = await answer.text()
    expect(answer.ok(), text).toBe(true)
    // A refused create still answers 200, saying so in `wrote` and its warnings.
    const written = JSON.parse(text) as { wrote: boolean; artifact_id: string }
    expect(written.wrote, text).toBe(true)
    made = written.artifact_id
  })
  test.afterAll(async ({ request }) => {
    if (made) await request.delete(`/api/diagrams/${encodeURIComponent(made)}?dry_run=false`)
  })
  return { id: () => made }
}
