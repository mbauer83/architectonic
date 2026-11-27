/**
 * An edit session over a diagram's own content, for a type that declares its structure but whose picture the
 * canvas does not read yet (sequence, activity, data-type until stages 4a–4c give each its reader).
 *
 * It holds the session's part commands in one undo history — one step per menu entry, so a missing prerequisite
 * created together with the thing asked for is undone together — offers what the declaration admits at a place
 * (`addEntries`), and writes everything in one Save through the diagram write, which applies the commands in
 * order and refuses what the type's rules refuse (`diagram_part_save.py`).
 */
import { computed, ref, shallowRef } from 'vue'
import type { Ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../application/ModelService'
import type { DiagramDetail } from '../../domain/schemas/diagrams'
import { addEntries } from '../../domain/addMenuEntries'
import { arrangementPolicy } from '../../domain/arrangementPolicy'
import { membershipOf } from '../../domain/layout/diagramMembership'
import { contentChanges } from '../../domain/layout/sessionChanges'
import { type AddEntry, kindWords, proposedContent } from '../../domain/partCommands'
import type { DiagramStructure } from '../../domain/schemas/diagramStructure'
import { paletteOffer, placementOffers, structureContent } from '../../domain/structureOffers'
import type { PartCommand } from '../../ports/diagramWriteBodies'

/** The diagram-local connections a detail carries, beside its node arrays. */
const CONNECTIONS = '_connections'

/** A fresh id for a part this session creates; unique in the session and in what the diagram stores. */
const minter = () => {
  const stamp = Date.now().toString(36)
  let next = 0
  return (kind: string): string => `${kind.replace(/[^a-z0-9]+/gi, '-')}-${stamp}-${++next}`
}

export function useStructureEditing(
  svc: Pick<ModelService, 'getDiagramTypeStructure' | 'editDiagram'>,
  detail: Readonly<Ref<DiagramDetail | null>>,
  onSaved: () => void,
) {
  const structure = shallowRef<DiagramStructure | null>(null)
  /** Each step the session took: the commands one choice proposed. Undo takes the last step back whole. */
  const steps = shallowRef<readonly (readonly PartCommand[])[]>([])
  const undone = shallowRef<readonly (readonly PartCommand[])[]>([])
  const saving = ref(false)
  const error = ref<string | null>(null)
  const mint = minter()

  const stored = computed(() => {
    const { [CONNECTIONS]: links, ...entities } = detail.value?.diagram_entities ?? {}
    return structureContent(entities, links)
  })
  const commands = computed(() => steps.value.flat())
  const content = computed(() => proposedContent(stored.value, commands.value))
  const policy = computed(() => arrangementPolicy(structure.value?.arrangement ?? null))
  const named = (id: string): string => {
    const node = content.value.nodes.find((one) => one.id === id)
    const label = node?.fields['label'] ?? node?.fields['name']
    return typeof label === 'string' && label ? label : node ? kindWords(node.kind) : id
  }
  const changes = computed(() => contentChanges({ commands: commands.value }, new Set(), named, named, named))

  /** Read what the diagram's type declares; false where it declares no arrangement the canvas can edit by. */
  const open = async (): Promise<boolean> => {
    const type = detail.value?.diagram_type
    if (!type) return false
    error.value = null
    try {
      structure.value = await Effect.runPromise(svc.getDiagramTypeStructure(type))
    } catch (failure) {
      error.value = failure instanceof Error ? failure.message : String(failure)
      return false
    }
    steps.value = []
    undone.value = []
    return structure.value.arrangement !== null
  }

  /** What may be created at `container` (null: the paper), each one step. */
  const entriesAt = (container: string | null): readonly AddEntry[] =>
    structure.value ? addEntries(content.value, structure.value, container, mint) : []

  /** The kinds the Shapes panel lists: every kind the type declares that may be created at all, yet or later. */
  const shapes = computed(() => structure.value ? [...structure.value.kinds].sort() : [])
  /** Whether a dragged kind may be dropped at `container`: the Shapes panel's drop answers as the menu would. */
  const admits = (kind: string, container: string | null): boolean =>
    structure.value !== null && placementOffers(content.value, structure.value, container).includes(kind)
  /** Whether a kind could be created now anywhere — a panel entry is never disabled, this only orders it. */
  const creatable = (kind: string): boolean =>
    structure.value !== null && paletteOffer(content.value, structure.value, kind).offered

  const choose = (entry: AddEntry) => {
    steps.value = [...steps.value, entry.commands]
    undone.value = []
  }
  const undo = () => {
    const last = steps.value.at(-1)
    if (!last) return
    steps.value = steps.value.slice(0, -1)
    undone.value = [last, ...undone.value]
  }
  const redo = () => {
    const [next, ...rest] = undone.value
    if (!next) return
    steps.value = [...steps.value, next]
    undone.value = rest
  }
  const discard = () => {
    steps.value = []
    undone.value = []
  }

  /** Write the session's commands in one save; the diagram as stored is what they apply to. */
  const save = async (): Promise<boolean> => {
    const drawn = membershipOf(detail.value)
    if (!drawn || !detail.value || commands.value.length === 0) return commands.value.length === 0
    saving.value = true
    error.value = null
    try {
      const written = await Effect.runPromise(svc.editDiagram(detail.value.artifact_id, {
        ...drawn, entity_ids: [...drawn.entity_ids], connection_ids: [...drawn.connection_ids],
        commands: commands.value, base_revision: detail.value.revision, dry_run: false,
      }))
      if (!written.wrote) {
        error.value = `The diagram was not written: ${written.warnings.join(' ') || 'it was refused'}`
        return false
      }
      discard()
      onSaved()
      return true
    } catch (failure) {
      error.value = failure instanceof Error ? failure.message : String(failure)
      return false
    } finally {
      saving.value = false
    }
  }

  return {
    structure, policy, content, changes, saving, error, open, entriesAt, shapes, admits, creatable, choose,
    undo, redo, discard, save,
    canUndo: computed(() => steps.value.length > 0),
    canRedo: computed(() => undone.value.length > 0),
    /** The step Undo would take back, named as the change list names its first row. */
    undoName: computed(() => {
      const last = steps.value.at(-1)
      return last ? contentChanges({ commands: last }, new Set(), named, named, named)[0]?.text ?? '' : ''
    }),
  }
}

export type StructureEditing = ReturnType<typeof useStructureEditing>
