/**
 * "+ New sequence diagram '…', opened after Save" (SQ-26): Save creates the new diagrams the session's commands still
 * name, then writes the commands with their real ids; Save is refused as a whole (owner, 2026-11-27) — a create that
 * fails writes nothing, and a write refused after the creates takes the new diagrams back.
 */
import { describe, expect, it, vi } from 'vitest'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import type { WriteResult } from '../../../domain/schemas/write-results'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import { useDiagramCreations } from '../useDiagramCreations'

const result = (wrote: boolean, id: string, message = ''): WriteResult => ({
  wrote, path: '', artifact_id: id, content: null, warnings: [],
  verification: message ? { valid: false, issues: [{ severity: 'error', code: 'E1', message, location: null }] }
    : null,
})

const setup = (created: readonly WriteResult[]) => {
  let at = 0
  const createDiagram = vi.fn(() => Effect.succeed(created[at++] ?? result(true, `SEQ@${at}`)))
  const deleteDiagram = vi.fn(() => Effect.succeed(undefined))
  let minted = 0
  const creations = useDiagramCreations(
    { createDiagram, deleteDiagram } as unknown as Pick<ModelService, 'createDiagram' | 'deleteDiagram'>,
    (kind) => `${kind}-${++minted}`)
  return { creations, createDiagram, deleteDiagram }
}
const referring = (id: string): PartCommand => ({ op: 'diagram.part.create', node: 'r', kind: 'interaction_use',
  fields: { label: 'Stage', refers_to: id } })

describe('creating new diagrams at Save', () => {
  it('creates the new diagram, writes the reference by its real id, and says what was created', async () => {
    const { creations, createDiagram } = setup([result(true, 'SEQ@1.a.stage')])
    const placeholder = creations.register('Stage', 'sequence')
    const write = vi.fn(async () => null)

    const outcome = await creations.writeWith([referring(placeholder.id)], 'platform', write)

    expect(createDiagram).toHaveBeenCalledWith(expect.objectContaining({ diagram_type: 'sequence', name: 'Stage',
      group: 'platform', dry_run: false }))
    expect(write).toHaveBeenCalledWith([referring('SEQ@1.a.stage')])
    expect(outcome).toEqual({ created: [{ id: 'SEQ@1.a.stage', name: 'Stage' }] })
    expect(creations.isPending(placeholder.id)).toBe(false)
  })

  it('creates nothing the commands no longer name: an undone reference takes its creation with it', async () => {
    const { creations, createDiagram } = setup([])
    creations.register('Undone', 'sequence')

    expect(await creations.writeWith([], undefined, async () => null)).toEqual({ created: [] })
    expect(createDiagram).not.toHaveBeenCalled()
  })

  it('refuses Save whole where a create fails: the diagram is not written, and what was created is taken back',
    async () => {
      const { creations, deleteDiagram } = setup([result(true, 'SEQ@1.a.first'), result(false, '', 'name taken')])
      const first = creations.register('First', 'sequence')
      const second = creations.register('Second', 'sequence')
      const write = vi.fn(async () => null)

      const outcome = await creations.writeWith([referring(first.id), referring(second.id)], undefined, write)

      expect(write).not.toHaveBeenCalled()
      expect(deleteDiagram).toHaveBeenCalledWith('SEQ@1.a.first')
      expect(outcome).toEqual({ refused:
        'Nothing was saved: the new diagram “Second” could not be created — E1: name taken.' })
      expect(creations.isPending(second.id)).toBe(true)
    })

  it('takes the new diagram back where the write is refused after it was created', async () => {
    const { creations, deleteDiagram } = setup([result(true, 'SEQ@1.a.stage')])
    const placeholder = creations.register('Stage', 'sequence')

    const outcome = await creations.writeWith([referring(placeholder.id)], undefined,
      async () => 'The diagram was not written: it changed since it was read.')

    expect(deleteDiagram).toHaveBeenCalledWith('SEQ@1.a.stage')
    expect(outcome).toEqual({ refused: 'The diagram was not written: it changed since it was read.' })
  })
})
