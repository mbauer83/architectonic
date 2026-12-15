/**
 * The relation a canvas popover drafts (sketch 03·8): between two elements, either one the model already
 * holds and this diagram does not draw — kept, it is drawn, diagram content only ("In the model: draw
 * it") — or a new one of a type the ontology permits between them and the model does not hold yet —
 * kept, it is a model change proposed to the session ("Not in the model: create it"). Or a drawn one
 * read back for editing: its stated label, and any edit already pending in the session over the model's.
 */
import { ref, shallowRef, type ComputedRef, type Ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../application/ModelService'
import type { PictureContext } from '../../domain'
import { connectionId, stableConnectionId, stableEntityId } from '../../domain/artifactId'
import { isRecord } from '../../domain/records'
import { relationsDrawn } from '../../domain/layout/canvasComposition'
import { connectionTypeLabel } from '../../domain/connectionTypeLabel'
import { relationshipTypeChoices, type RelationshipTypeChoice } from '../../domain/relationshipTypeChoices'
import type { CanvasCommand } from '../../ports/diagramWriteBodies'
import type { OntologyPair } from '../../domain/schemas/diagram-types'
import type { DiagramEditing } from './useDiagramEditing'
import type { Connecting } from './useContentGestures'

type Member = { readonly alias: string; readonly id: string; readonly type: string; readonly name?: string }

/** Whether a relation drawn from one element may end on another: the ontology permits some type from the one to the
 * other, or permits none, or has not been asked yet. */
export type ConnectVerdict = 'joins' | 'refuses' | 'asking'

export function useCanvasRelation(
  svc: ModelService, editing: DiagramEditing, context: () => PictureContext,
  members: ComputedRef<readonly Member[]>, ends: { source: Ref<string>; target: Ref<string> },
  opened: () => void, failed: (message: string) => void,
  apply: (command: CanvasCommand, overlay: Record<string, unknown>) => void,
  draw: (id: string, overlay: Record<string, unknown>) => void,
) {
  /** The types that may be created between the two, each said to be derived where the ontology derives it. */
  const options = ref<readonly RelationshipTypeChoice[]>([])
  /** The relations the model holds from the source to the target that this diagram does not draw. */
  const inModel = ref<readonly { readonly id: string; readonly type: string; readonly derived: boolean }[]>([])
  /** The one of those chosen to be drawn; empty while a type to create is chosen instead. */
  const drawing = ref('')
  /** Whether the diagram draws the edited line's description on it; a created relation's is not drawn. */
  let showsDescription = false
  const kind = ref('')
  const label = ref('')
  const srcCount = ref('')
  const tgtCount = ref('')
  const description = ref('')
  const currentLine = ref('')
  const member = (alias: string) => members.value.find((e) => e.alias === alias)

  /** What the ontology permits from one type to another, asked once per pair and kept: what `pair` offers, and what
   * a relation being drawn says of the element under the pointer (`verdictOf`). */
  const permitted = shallowRef<ReadonlyMap<string, OntologyPair>>(new Map())
  const asked = new Map<string, Promise<OntologyPair>>()
  const permittedBetween = (fromType: string, toType: string): Promise<OntologyPair> => {
    const key = `${fromType} ${toType}`
    const known = asked.get(key)
    if (known) return known
    const asking = Effect.runPromise(svc.getOntologyPair(fromType, toType))
    asked.set(key, asking)
    asking.then((answer) => { permitted.value = new Map(permitted.value).set(key, answer) }, () => asked.delete(key))
    return asking
  }

  /** Whether a relation drawn from *source* may end on *target*: an element of the diagram the ontology permits some
   * type of relation to, from the source's type; a box, or a pair it permits nothing between, refuses. */
  const verdictOf = (source: string, target: string): ConnectVerdict => {
    const [from, to] = [member(source), member(target)]
    if (!from || !to) return 'refuses'
    const answer = permitted.value.get(`${from.type} ${to.type}`)
    if (!answer) {
      void permittedBetween(from.type, to.type).catch(() => undefined)
      return 'asking'
    }
    return answer.connection_types.length + answer.symmetric.length > 0 ? 'joins' : 'refuses'
  }


  /**
   * A relation from the source to *alias*: offered first those the model holds and this diagram does not
   * draw, then the types the ontology permits between them that the model does not hold.
   */
  const pair = async (alias: string) => {
    const from = member(ends.source.value)
    const to = member(alias)
    if (!from || !to) return
    ends.target.value = alias
    options.value = []
    inModel.value = []
    kind.value = drawing.value = label.value = description.value = srcCount.value = tgtCount.value = ''
    showsDescription = false
    currentLine.value = ''
    opened()
    try {
      const [between, held] = await Promise.all([
        permittedBetween(from.type, to.type),
        Effect.runPromise(svc.getConnectionsAmong([from.id, to.id])),
      ])
      if (ends.target.value !== alias || ends.source.value !== from.alias) return
      const same = (one: string, other: string) => stableEntityId(one) === stableEntityId(other)
      const drawn = relationsDrawn(context(), editing.session.state.value)
      inModel.value = held.filter((one) => same(one.source, from.id) && same(one.target, to.id)
        && !drawn.has(stableConnectionId(one.artifact_id)))
        .map((one) => ({ id: one.artifact_id, type: one.conn_type, derived: one.relationship_standing === 'derived' }))
      const types = [...new Set([...between.connection_types, ...between.symmetric])]
      options.value = relationshipTypeChoices({ ...between, connection_types: types }, (type) => !held.some(
        (one) => same(one.source, from.id) && same(one.target, to.id) && one.conn_type === type)).offered
      drawing.value = inModel.value[0]?.id ?? ''
      kind.value = drawing.value ? '' : options.value[0]?.type ?? ''
    } catch (e) {
      failed(String(e))
    }
  }

  /** A relation being drawn, as its cue shows it: the line to the pointer, and whether the element under it may be
   * joined — said in words, so colour never carries it alone. */
  const cueOf = (now: Connecting | null) => {
    if (!now) return null
    const target = now.target
    const verdict = target ? verdictOf(now.source, target.alias) : null
    // Named as the session names a drawn shape — an element by its name, a box by its label — never by its alias.
    const named = editing.nameOf
    const words = !target || verdict === null ? null
      : verdict === 'joins' ? `Connect to ${named(target.alias)}`
        : verdict === 'refuses' ? `No relationship from ${named(now.source)} to ${named(target.alias)}` : '…'
    return { ...now, verdict, words }
  }

  /**
   * The drawn relation at *index* as the session has it: its record, the label this diagram states on it,
   * and its description and multiplicities with any pending edit over the model's. Null for a line that
   * draws no relation of the context read.
   */
  const drawnLine = (index: number) => {
    const row = editing.session.geometry.value?.relations.find((r) => r.index === index)
    const record = editing.relationAt(index)
    if (!row || !record) return null
    const pending = editing.session.state.value
    const prior: unknown = context().diagram.extra?.connections
    const stored = Array.isArray(prior) ? prior.filter(isRecord) : []
    const overlay = [...stored, ...(pending?.overlays ?? [])].reverse()
      .find(r => stableConnectionId(String(r.artifact_id ?? r.connection_id)) === row.key)
    const stated = overlay?.label ?? record.edge_label_override
    const edit = pending?.commands?.find(c => c.artifact_id === record.artifact_id && c.op === 'model.relation.edit')
    const edited = edit && 'src_multiplicity' in edit ? edit : null
    return {
      row, record, label: typeof stated === 'string' ? stated : '',
      showsDescription: overlay?.include_description === true,
      description: edited?.description ?? record.content_text,
      src: edited?.src_multiplicity ?? record.src_multiplicity ?? '',
      tgt: edited?.tgt_multiplicity ?? record.tgt_multiplicity ?? '',
    }
  }

  /** The drawn relation at *index*, read back with its stated label and any pending edit over the model's. */
  const editLine = (index: number) => {
    const line = drawnLine(index)
    if (!line) return
    ends.source.value = line.row.source
    ends.target.value = line.row.target
    currentLine.value = line.record.artifact_id
    options.value = [{
      type: line.record.conn_type, derived: line.record.relationship_standing === 'derived', follows: '',
    }]
    kind.value = line.record.conn_type
    drawing.value = ''
    inModel.value = []
    label.value = line.label
    showsDescription = line.showsDescription
    description.value = line.description
    srcCount.value = line.src
    tgtCount.value = line.tgt
    opened()
  }

  /**
   * The label of the drawn relation at *index*, to be typed in place (02·5): the relation, its sentence,
   * the label this diagram states, and its multiplicities, which are drawn before the label and are not
   * part of it. Null for a line that draws no relation of the context read.
   */
  const labelOf = (index: number) => {
    const line = drawnLine(index)
    return line && {
      id: line.record.artifact_id, text: line.label,
      sentence:
        `${line.record.source_name} — ${connectionTypeLabel(line.record.conn_type)} → ${line.record.target_name}`,
      multiplicity: line.src || line.tgt ? `${line.src || '·'} → ${line.tgt || '·'}` : '',
    }
  }

  const keep = () => {
    const from = member(ends.source.value)
    const to = member(ends.target.value)
    if (drawing.value) {
      draw(drawing.value, { artifact_id: drawing.value, label: label.value, include_multiplicity: true })
      return
    }
    if (!from || !to || !kind.value) return
    const id = currentLine.value || connectionId(from.id, kind.value, to.id)
    apply(
      {
        op: currentLine.value ? 'model.relation.edit' : 'model.relation.create',
        artifact_id: id,
        description: description.value,
        src_multiplicity: srcCount.value,
        tgt_multiplicity: tgtCount.value,
      },
      // The form asks for a label, not whether to draw the description: a line keeps what the diagram states.
      { artifact_id: id, label: label.value, include_multiplicity: true, include_description: showsDescription },
    )
  }

  return {
    options, inModel, drawing, kind, label, srcCount, tgtCount, description, currentLine, pair, editLine, keep, labelOf,
    verdictOf, cueOf,
  }
}
