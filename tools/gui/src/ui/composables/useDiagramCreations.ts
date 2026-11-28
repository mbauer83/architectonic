/**
 * The new diagrams a canvas session makes at Save (SQ-26 "+ New sequence diagram '…', opened after Save"). Choosing
 * "+ New" registers one under an id the session mints; a part names it by that id until Save. Save creates each one
 * the session's commands still name — through the one diagram create every editor uses, with nothing in it yet — and
 * then writes the commands with the real ids in the placeholders' places.
 *
 * Save is refused as a whole (owner, 2026-11-27): a create that fails stops it before the diagram is written, and a
 * write refused after the creates takes the new diagrams back, so nothing is left half-written.
 */
import { shallowRef } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../application/ModelService'
import type { LinkedDiagram } from '../../domain/canvasMenu'
import { type PendingDiagram, namedBy, withCreatedIds } from '../../domain/pendingDiagrams'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import { collectVerificationIssues } from '../lib/errors'

type Service = Pick<ModelService, 'createDiagram' | 'deleteDiagram'>

/** Writes the session's commands: null once written, else why it was not. */
export type CommandsWrite = (commands: readonly PartCommand[]) => Promise<string | null>

/** What a Save with creations came to: the diagrams it created, or why nothing was written. */
export type CreationsOutcome = { readonly created: readonly LinkedDiagram[] } | { readonly refused: string }

const asMessage = (failure: unknown): string => (failure instanceof Error ? failure.message : String(failure))

export function useDiagramCreations(svc: Service, mint: (kind: string) => string) {
  const registered = shallowRef<readonly PendingDiagram[]>([])

  /** A new diagram of `diagramType` named `name`, created at Save: the placeholder a part names it by until then. */
  const register = (name: string, diagramType: string): LinkedDiagram => {
    const made: PendingDiagram = { id: mint(`new-${diagramType}-diagram`), name, diagramType }
    registered.value = [...registered.value, made]
    return { id: made.id, name }
  }
  const isPending = (id: string): boolean => registered.value.some((one) => one.id === id)

  const create = async (one: PendingDiagram, group: string | undefined): Promise<string> => {
    const written = await Effect.runPromise(svc.createDiagram({
      diagram_type: one.diagramType, name: one.name, ...(group ? { group } : {}), entity_ids: [], connection_ids: [],
      dry_run: false,
    }))
    if (!written.wrote) {
      throw new Error(collectVerificationIssues(written.verification).join(' ') || written.warnings.join(' ')
        || 'it was refused')
    }
    return written.artifact_id
  }
  /** Take back the diagrams this Save created; a failure to is said, since one is then left behind. */
  const takeBack = async (created: readonly LinkedDiagram[]): Promise<string> => {
    const failed = (await Promise.allSettled(created.map((one) => Effect.runPromise(svc.deleteDiagram(one.id)))))
      .flatMap((result, index) => (result.status === 'rejected' ? [created[index].name] : []))
    return failed.length ? ` The new diagram ${failed.map((name) => `“${name}”`).join(', ')} could not be taken back.`
      : ''
  }

  /** Create the diagrams `commands` name, in `group`, then write the commands; refused whole if any step fails. */
  const writeWith = async (
    commands: readonly PartCommand[], group: string | undefined, write: CommandsWrite,
  ): Promise<CreationsOutcome> => {
    const created: LinkedDiagram[] = []
    const ids = new Map<string, string>()
    for (const one of namedBy(commands, registered.value)) {
      try {
        const id = await create(one, group)
        created.push({ id, name: one.name })
        ids.set(one.id, id)
      } catch (failure) {
        return { refused: `Nothing was saved: the new diagram “${one.name}” could not be created — `
          + `${asMessage(failure)}.${await takeBack(created)}` }
      }
    }
    const refusal = await write(withCreatedIds(commands, ids)).catch(asMessage)
    if (refusal !== null) return { refused: `${refusal}${await takeBack(created)}` }
    registered.value = []
    return { created }
  }

  return { register, isPending, writeWith }
}
