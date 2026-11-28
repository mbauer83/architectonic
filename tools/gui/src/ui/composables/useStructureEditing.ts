/**
 * An edit session over a diagram's own content, for a type that declares its structure (canvas stages 3–4).
 *
 * It holds the session's part commands in one undo history — one step per menu entry, so a missing prerequisite
 * created together with the thing asked for is undone together — and after every step asks the server for the
 * picture Save would write (`parts/preview`): the content, the SVG and the findings the type's rules give. Its places
 * and offers are read from that answer, never from a second application of the rules here. Save writes every step in
 * one diagram write, which applies the commands in order and refuses what the type's rules refuse — first creating
 * the new diagrams the steps refer to (`useDiagramCreations`), and refused whole where any of that fails.
 */
import { computed, ref, shallowRef } from 'vue'
import type { Ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../application/ModelService'
import type { DiagramDetail } from '../../domain/schemas/diagrams'
import type { DiagramLayoutBreach, DiagramPartFinding, DiagramPartsPreview } from '../../domain/schemas/diagramParts'
import { arrangementPolicy } from '../../domain/arrangementPolicy'
import { membershipOf } from '../../domain/layout/diagramMembership'
import { contentChanges } from '../../domain/layout/sessionChanges'
import { stepName } from '../../domain/layout/sessionSteps'
import { type AddEntry, joinedStep, namedBy } from '../../domain/partCommands'
import { capitalised, kindWords } from '../../domain/words'
import type { DiagramStructure } from '../../domain/schemas/diagramStructure'
import type { DiagramOwnEntityTypeUiConfig } from '../../domain/schemas/diagram-types'
import type { DeclaredKind } from '../../domain/canvasProperties'
import { structureContent } from '../../domain/structureOffers'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import type { LinkedDiagram } from '../../domain/canvasMenu'
import { useDiagramCreations } from './useDiagramCreations'
import { saveHold } from '../../domain/sessionBlocking'
import { type LayoutStep, changesLayout, layoutPatchOf, sessionLayout } from '../../domain/layout/sessionLayout'
import { introducedBreaches } from '../../domain/layout/sessionBreaches'

/** The diagram-local connections a detail carries, beside its node arrays. */
const CONNECTIONS = '_connections'

/** A fresh id for a part this session creates; unique in the session and in what the diagram stores. */
const minter = () => {
  const stamp = Date.now().toString(36)
  let next = 0
  return (kind: string): string => `${kind.replace(/[^a-z0-9]+/gi, '-')}-${stamp}-${++next}`
}

const asMessage = (failure: unknown): string => (failure instanceof Error ? failure.message : String(failure))

/** The warnings a step would bring, as a menu entry says them: their codes, and the first one's first sentence. */
const warningSaid = (findings: readonly DiagramPartFinding[]): string | null => {
  const warned = findings.filter((one) => one.severity !== 'advice')
  const codes = [...new Set(warned.map((one) => one.code))].join(', ')
  return warned[0] ? `${codes} · ${warned[0].message.split(/(?<=[.!?])\s/)[0]}` : null
}

const contentOf = (entities: Readonly<Record<string, unknown>> | null | undefined) => {
  const { [CONNECTIONS]: links, ...nodes } = entities ?? {}
  return structureContent(nodes, links)
}

/**
 * One step of the session: the commands one choice proposed, and — where they would read as several rows (a step moved
 * along its flow lets three flows go and makes three) — the words that say it as one (AC-29, CC-B13).
 */
interface SessionStep {
  readonly commands: readonly PartCommand[]
  readonly says: string | null
  /** Where the step put things, on a type laid out freely (DT-28): one undo history for content and layout. */
  readonly layout?: LayoutStep
}

/** The one row the change list gives the session's arranging, as ArchiMate's does. */
const LAYOUT_ROW = { key: 'layout', text: 'Layout changed' }

type Service = Pick<ModelService, 'getDiagramTypeStructure' | 'getDiagramTypeUiConfig' | 'editDiagram'
  | 'previewDiagramParts' | 'createDiagram' | 'deleteDiagram'>

export function useStructureEditing(svc: Service, detail: Readonly<Ref<DiagramDetail | null>>, onSaved: () => void) {
  const structure = shallowRef<DiagramStructure | null>(null)
  const kinds = shallowRef<ReadonlyMap<string, DiagramOwnEntityTypeUiConfig>>(new Map())
  const primitives = shallowRef<readonly string[]>([])
  /** Each step the session took: the commands one choice proposed. Undo takes the last step back whole. */
  const steps = shallowRef<readonly SessionStep[]>([])
  const undone = shallowRef<readonly SessionStep[]>([])
  const preview = shallowRef<DiagramPartsPreview | null>(null)
  const saving = ref(false)
  /** Whether *Check layout* is on: the picture's breaches marked and counted (CC-L3). */
  const checking = ref(false)
  /** The breaches of the picture before the last one drawn: what a step brought is marked without asking. */
  const breachesBefore = shallowRef<readonly DiagramLayoutBreach[]>([])
  const drawing = ref(false)
  const error = ref<string | null>(null)
  const mint = minter()
  const creations = useDiagramCreations(svc, mint)
  /** The new diagrams the last Save created, the latest last. */
  const created = shallowRef<readonly LinkedDiagram[]>([])
  let asked = 0

  const commands = computed(() => steps.value.flatMap((one) => one.commands))
  const layout = computed(() => sessionLayout(steps.value.map((one) => one.layout)))
  const content = computed(() => contentOf(preview.value?.diagram_entities ?? detail.value?.diagram_entities))
  const policy = computed(() => arrangementPolicy(structure.value?.arrangement ?? null))
  /** The session's layout as the server takes it, on a type laid out freely; nothing on any other. */
  const layoutAsked = () => (policy.value.movesFreely
    ? { patch: layoutPatchOf(layout.value), automatic: layout.value.automatic } : null)
  const labelOf = (kind: string): string => kinds.value.get(kind)?.label ?? kindWords(kind)
  const declared = (kind: string): DeclaredKind => {
    const served = kinds.value.get(kind)
    return { properties: served?.properties ?? [], represents: served?.permitted_mappings.entity_types ?? [] }
  }
  /** A node by its name: as the session has it, else as stored — what a deletion took is still named. */
  const stored = computed(() => contentOf(detail.value?.diagram_entities))
  const named = (id: string): string => {
    const node = [...content.value.nodes, ...stored.value.nodes].find((one) => one.id === id)
    const label = node?.fields['label'] ?? node?.fields['name'] ?? node?.fields['text']
    return typeof label === 'string' && label ? label : node ? labelOf(node.kind) : id
  }
  /** A part inside a node (an attribute, a literal) by its name: a record names it, a plain value is its name. */
  const partNamed = (node: string, part: string): string => {
    const fields = content.value.nodes.find((one) => one.id === node)?.fields ?? {}
    const items = Object.values(fields).flatMap((value: unknown): readonly unknown[] => (Array.isArray(value) ? value
      : []))
    const record = items.find((item) => typeof item === 'object' && item !== null && 'id' in item && item.id === part)
    const name = typeof record === 'object' && record !== null && 'name' in record ? record.name : null
    return typeof name === 'string' ? name : part
  }
  /** The rows of what Save would write: a step in its own words where it has them, else by what it is named by, so
   * an insert is one row (CC-B13). */
  const changesOf = (taken: readonly SessionStep[]) => [...taken.flatMap((one, index) => (one.says
    && one.commands.length ? [{ key: `step:${index}`, content: true, text: capitalised(one.says) }]
    : contentChanges({ commands: namedBy(one.commands) }, new Set(),
      { alias: named, instance: named, box: named, kind: labelOf, part: partNamed })
      .map((row) => ({ ...row, key: `step:${index}:${row.key}` })))),
  ...(changesLayout(sessionLayout(taken.map((one) => one.layout))) ? [LAYOUT_ROW] : [])]
  const changes = computed(() => changesOf(steps.value))
  /** What the step from *before* to *after* did, named as the ArchiMate session names its steps (`stepName`). */
  const stepBetween = (before: readonly SessionStep[], after: readonly SessionStep[]) => {
    const taken = after.at(-1)
    return stepName({ returnedToAutomatic: taken?.layout?.kind === 'automatic', before: changesOf(before),
      after: changesOf(after),
      // A step that only puts things somewhere is named by what it says ("Move Tag").
      arranged: taken && !taken.commands.length && taken.says ? [taken.says] : [] })
  }

  /** Ask for the picture the steps make; a refused step is taken back, and the refusal said. */
  const draw = async (): Promise<boolean> => {
    const drawn = membershipOf(detail.value)
    if (!drawn || !detail.value) return false
    const ask = ++asked
    drawing.value = true
    try {
      const asking = layoutAsked()
      const answer = await Effect.runPromise(svc.previewDiagramParts(detail.value.artifact_id, {
        commands: commands.value, entity_ids: drawn.entity_ids, connection_ids: drawn.connection_ids,
        ...(asking ? { layout: asking } : {}),
      }))
      if (ask !== asked) return true
      if (answer.refusal) {
        error.value = `Not possible: ${answer.refusal.message}`
        steps.value = steps.value.slice(0, -1)
        return draw()
      }
      // A placement the layout cannot be drawn with (a line it leaves no route that keeps the rules) is not taken:
      // the picture would fall back to PlantUML's arrangement, and Save would store a layout nobody sees.
      if (steps.value.at(-1)?.layout?.kind === 'place' && !answer.laid_out) {
        error.value = `Not possible: ${answer.warnings.at(-1) ?? 'the layout cannot be drawn'}`
        steps.value = steps.value.slice(0, -1)
        return draw()
      }
      breachesBefore.value = (preview.value ?? answer).layout_breaches
      preview.value = answer
      return true
    } catch (failure) {
      if (ask === asked) error.value = asMessage(failure)
      return false
    } finally {
      if (ask === asked) drawing.value = false
    }
  }

  /**
   * What the rules of `codes` would say of each entry's step, taken on top of the session (AC-17): one preview call
   * judging them all, in the entries' order; null where nothing.
   */
  const judgeEntries = async (
    entries: readonly AddEntry[], codes: readonly string[],
  ): Promise<readonly (string | null)[]> => {
    const drawn = membershipOf(detail.value)
    if (!drawn || !detail.value) return entries.map(() => null)
    const answer = await Effect.runPromise(svc.previewDiagramParts(detail.value.artifact_id, {
      commands: commands.value, entity_ids: drawn.entity_ids, connection_ids: drawn.connection_ids,
      candidates: entries.map((entry, index) => ({ key: String(index), commands: entry.commands })),
    }))
    const judged = new Map(answer.judged.map((one) => [one.key, one.findings]))
    return entries.map((_, index) => warningSaid((judged.get(String(index)) ?? [])
      .filter((one) => codes.includes(one.code))))
  }

  /** Read what the diagram's type declares and draw the diagram as stored; false where it cannot be edited here. */
  const open = async (): Promise<boolean> => {
    const type = detail.value?.diagram_type
    if (!type) return false
    error.value = null
    try {
      const [declared, ui] = await Promise.all([
        Effect.runPromise(svc.getDiagramTypeStructure(type)),
        Effect.runPromise(svc.getDiagramTypeUiConfig(type)).catch(() => null),
      ])
      structure.value = declared
      kinds.value = new Map((ui?.diagram_only_types ?? []).map((one) => [one.entity_type, one]))
      primitives.value = ui?.primitive_types ?? []
    } catch (failure) {
      error.value = asMessage(failure)
      return false
    }
    steps.value = []
    undone.value = []
    return structure.value.arrangement !== null && await draw()
  }

  /** Take one step: the commands one menu entry, drop or choice proposes, the words saying it where it has them, and
   * where it puts things on a type laid out freely (a card moved, and joining a package where it was dropped). */
  const apply = (step: readonly PartCommand[], says: string | null = null, placed?: LayoutStep) => {
    if (!step.length && !placed) return
    error.value = null
    steps.value = [...steps.value, { commands: step, says, ...(placed ? { layout: placed } : {}) }]
    undone.value = []
    void draw()
  }
  /** Add commands to the last step, so one undo takes both back (a name typed in place joins its create, SQ-2). */
  const amend = (more: readonly PartCommand[]) => {
    const last = steps.value.at(-1)
    if (!more.length) return
    if (!last) return apply(more)
    error.value = null
    steps.value = [...steps.value.slice(0, -1), { ...last, commands: joinedStep(last.commands, more) }]
    undone.value = []
    void draw()
  }
  const undo = () => {
    const last = steps.value.at(-1)
    if (!last) return
    steps.value = steps.value.slice(0, -1)
    undone.value = [last, ...undone.value]
    void draw()
  }
  const redo = () => {
    const [next, ...rest] = undone.value
    if (!next) return
    steps.value = [...steps.value, next]
    undone.value = rest
    void draw()
  }
  /** Take back `step` and every step after it; nothing where it is no longer in the history (a notice's Undo). */
  const takeBack = (step: readonly PartCommand[]) => {
    const at = steps.value.findIndex((one) => one.commands === step)
    if (at < 0) return
    undone.value = [...steps.value.slice(at), ...undone.value]
    steps.value = steps.value.slice(0, at)
    void draw()
  }
  const discard = () => {
    steps.value = []
    undone.value = []
    error.value = null
    void draw()
  }

  /** Write the session's commands in one save — the new diagrams they refer to created first; the diagram as stored
   * is what they apply to. */
  const save = async (): Promise<boolean> => {
    const drawn = membershipOf(detail.value)
    const stored = detail.value
    const unchanged = commands.value.length === 0 && !changesLayout(layout.value)
    if (!drawn || !stored || unchanged) return unchanged
    const asking = layoutAsked()
    saving.value = true
    error.value = null
    const write = async (written: readonly PartCommand[]): Promise<string | null> => {
      const answer = await Effect.runPromise(svc.editDiagram(stored.artifact_id, {
        ...drawn, entity_ids: [...drawn.entity_ids], connection_ids: [...drawn.connection_ids],
        commands: written, base_revision: stored.revision, dry_run: false,
        ...(asking ? { layout_patch: asking.patch, layout_automatic: asking.automatic } : {}),
      }))
      return answer.wrote ? null : `The diagram was not written: ${answer.warnings.join(' ') || 'it was refused'}`
    }
    try {
      const outcome = await creations.writeWith(commands.value, stored.group, write)
      if ('refused' in outcome) {
        error.value = outcome.refused
        return false
      }
      created.value = outcome.created
      steps.value = []
      undone.value = []
      onSaved()
      return true
    } finally {
      saving.value = false
    }
  }

  return {
    structure, policy, content, changes, saving, drawing, error, open, apply, amend, undo, redo, takeBack, discard,
    save, mint, labelOf, declared, named, created, primitives, judgeEntries,
    /** A new diagram to create at Save, named by the placeholder it returns until then (SQ-26). */
    newDiagram: creations.register, isNewDiagram: creations.isPending,
    svg: computed(() => preview.value?.svg ?? null),
    /** Whether the picture is drawn from a layout — arranged by hand — rather than PlantUML's own arrangement. */
    arrangedByHand: computed(() => preview.value?.laid_out ?? false),
    /** Where the picture breaks a layout rule, each by the nodes it concerns; marked while *Check layout* is on. */
    breaches: computed(() => preview.value?.layout_breaches ?? []),
    /** Each line of the picture as drawn, with the route its layout states (DT-28): what lines are shaped from. */
    lines: computed(() => preview.value?.drawn_lines ?? []),
    /** The breaches the canvas marks: every one while *Check layout* is on, else those the last step brought. */
    shownBreaches: computed(() => (checking.value ? preview.value?.layout_breaches ?? []
      : introducedBreaches(breachesBefore.value, preview.value?.layout_breaches ?? []))),
    checking, toggleCheck: () => { checking.value = !checking.value },
    /** Return the diagram to automatic layout, as one step Undo takes back (CC-L3). */
    automatic: () => apply([], 'Automatic layout', { kind: 'automatic' }),
    findings: computed(() => preview.value?.findings ?? []),
    /** The steps a deletion left without their flow, in the order the picture numbers their stubs (AC-26). */
    looseEnds: computed(() => preview.value?.loose_ends ?? []),
    /** What holds Save, or null where nothing does (CC-B8, CC-B14). */
    hold: computed(() => saveHold(preview.value?.loose_ends ?? [], preview.value?.findings ?? [], named)),
    /** The kinds the Shapes panel lists: every kind the type declares. */
    shapes: computed(() => structure.value ? [...structure.value.kinds].sort() : []),
    canUndo: computed(() => steps.value.length > 0),
    canRedo: computed(() => undone.value.length > 0),
    /** The step Undo would take back, and the one Redo would do again; null where there is none. */
    undoStep: computed(() => (steps.value.length ? stepBetween(steps.value.slice(0, -1), steps.value) : null)),
    redoStep: computed(() => {
      const next = undone.value[0]
      return next ? stepBetween(steps.value, [...steps.value, next]) : null
    }),
  }
}

export type StructureEditing = ReturnType<typeof useStructureEditing>
