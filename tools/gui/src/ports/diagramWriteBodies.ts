import type { AuthoredGrouping } from '../domain/authoredGrouping'
import type { PurposeEntry } from '../domain/purposeLines'
import type { LayoutPatch } from './DiagramLayoutRepository'

/**
 * What a diagram *draws* — everything that ends up in the picture, and nothing about the operation.
 *
 * Shared by preview and by both writes, because all three render the same diagram. Preview once kept
 * its own copy of this list and fell behind it: groupings reached the writes and never the preview,
 * so the picture shown was not the picture saved.
 */
export type DiagramComposition = {
  diagram_type: string
  name: string
  entity_ids: string[]
  connection_ids: string[]
  diagram_entities?: Record<string, unknown>
  authored_groupings?: readonly AuthoredGrouping[]
  /** Moves into and out of the diagram's own boxes, applied to `authored_groupings` as the body is read. */
  grouping_intents?: readonly GroupingIntent[]
  /** Values for the rendering options the diagram type offers, by option name; absent keeps a stored diagram's own. */
  rendering_options?: Readonly<Record<string, string>>
  /**
   * The rendering options the stated groupings were written under, where those are not the stored diagram's: a
   * session that adopted the boxes a turned switch made, or a preview of an edit that names no stored diagram.
   * What a box switch turns from, laid over the stored options.
   */
  switches_from?: Readonly<Record<string, string>>
}

/** A composition previewed as the write it stands for draws it. */
export type DiagramPreview = DiagramComposition

/**
 * Moving instances into one of the diagram's own boxes (`nest`, by grouping id) or out of the box they
 * are in (`unnest`), and deleting one of those boxes, never what it holds (`delete_grouping`), as the arrange
 * route spells them; the server compiles them in order (`grouping_intents.py`).
 */
export type GroupingIntent =
  | { readonly intent: 'nest'; readonly keys: readonly string[]; readonly grouping: string }
  | { readonly intent: 'unnest'; readonly keys: readonly string[] }
  | { readonly intent: 'delete_grouping'; readonly grouping: string }

/** A composition, plus what the write itself decides. */
export type DiagramWriteBody = DiagramComposition & {
  version?: string
  status?: string
  /**
   * The model-project collection the diagram is filed in — its home. Not part of the composition:
   * where a diagram lives is not something it draws, and `DiagramComposition` carries only what
   * ends up in the picture. On a replacement, omitting it leaves the diagram where it is.
   */
  group?: string
  viewpoint?: { slug: string; version: number; enforcement_override?: 'off' | 'warn' | 'ghost' } | null
  /** Who the diagram is for and what it answers. Omitted keeps the stored list; empty clears it. */
  stakeholders?: readonly PurposeEntry[]
  concerns?: readonly PurposeEntry[]
  dry_run?: boolean
}

/**
 * A replacement of a diagram: a write body, and the layout as a patch against what was read — written in
 * the same write as the membership and pruned to what the diagram then holds, so the stored layout
 * matches the body. Only a replacement takes one: a new diagram has no layout to patch.
 */
export type CanvasCommand =
  | {
      op: 'model.element.create'
      artifact_type: string
      artifact_id: string
      name: string
      group: string
      specializations?: string[]
      summary?: string
      attributes?: Record<string, string>
    }
  | { op: 'model.element.rename'; artifact_id: string; name: string }
  | ({ op: 'model.element.edit'; artifact_id: string } & ElementDetailsEdit)
  | { op: 'model.element.delete'; artifact_id: string }
  /** The relation deleted from the model at Save, and so from every diagram that draws it (B201). */
  | { op: 'model.relation.delete'; artifact_id: string }
  | {
      op: 'model.relation.create' | 'model.relation.edit'
      artifact_id: string
      description: string
      src_multiplicity: string
      tgt_multiplicity: string
    }

/** A command a save carries: a model command, or a change of the diagram's own content (plan §3.6). */
export type SaveCommand = CanvasCommand | PartCommand

/** A canvas session's part commands, and the membership the diagram is drawn with, to preview them. */
export interface DiagramPartsPreviewBody {
  readonly commands: readonly PartCommand[]
  readonly entity_ids: readonly string[]
  readonly connection_ids: readonly string[]
  /** Steps the session might take next, each judged on top of it under its key (AC-17). */
  readonly candidates?: readonly { readonly key: string; readonly commands: readonly PartCommand[] }[]
  /** On a type laid out freely: where the session put things, and whether it returned to automatic (DT-28). */
  readonly layout?: { readonly patch: LayoutPatch; readonly automatic: boolean }
}

/** A connection a part command gives its node: of `connection`, to (`out`) or from (`in`) `node`, id `link`. */
export interface PartEnd {
  readonly connection: string
  readonly node: string
  readonly link: string
  readonly direction?: 'out' | 'in'
}

/**
 * A change of the diagram's own content (plan §3.6, `diagram_part_wire.py`), carried in a save's `commands` beside
 * the model commands and applied in order. Ids are the caller's: a new node's and a new connection's.
 */
export type PartCommand =
  | {
      readonly op: 'diagram.part.create'
      readonly node: string
      readonly kind: string
      readonly fields?: Readonly<Record<string, unknown>>
      readonly ends?: readonly PartEnd[]
      readonly at?: { readonly after: string } | { readonly index: number }
    }
  /** `node` names a node or a connection: a relation's ends and label are its own fields. */
  | { readonly op: 'diagram.part.edit'; readonly node: string; readonly fields: Readonly<Record<string, unknown>> }
  | { readonly op: 'diagram.part.remove'; readonly node: string; readonly resolution?: PartResolution }
  | {
      readonly op: 'diagram.part.connect'
      readonly link: string
      readonly connection: string
      readonly source: string
      readonly target: string
      readonly fields?: Readonly<Record<string, unknown>>
    }
  | { readonly op: 'diagram.part.disconnect'; readonly link: string }
  | {
      readonly op: 'diagram.part.move'
      readonly node: string
      readonly at?: { readonly after: string } | { readonly index: number }
      readonly ends?: readonly PartEnd[]
    }
  | SubpartCommand

/**
 * A change of a part inside a node (`diagram.subpart.*`): an attribute (a mapping with an `id`) or a literal (a plain
 * value) of the node's `collection`; `part` names it by its id, or by its value in a list of plain values.
 */
export type SubpartCommand =
  | {
      readonly op: 'diagram.subpart.create'; readonly node: string; readonly collection: string
      readonly item: Readonly<Record<string, unknown>> | string; readonly at?: number
    }
  | {
      readonly op: 'diagram.subpart.edit'; readonly node: string; readonly collection: string
      readonly part: string; readonly fields: Readonly<Record<string, unknown>>
    }
  | { readonly op: 'diagram.subpart.remove'; readonly node: string; readonly collection: string; readonly part: string }
  | {
      readonly op: 'diagram.subpart.move'; readonly node: string; readonly collection: string; readonly part: string
      readonly to_index: number
    }

/** The author's answer to a deletion that waits for one (`PartResolution` in `diagram_part_wire.py`). */
export type PartResolution =
  | { readonly choice: 'clear-references' | 'remove-arms' }
  | { readonly choice: 'move-held' | 'retarget-references' | 'keep-arm'; readonly to: string }

/**
 * An element's details as its entity form edits them, kept in a canvas session until Save: the fields
 * `editEntity` takes, an omitted one left as it is; `properties` and `attribute_types` patch key by key.
 */
export interface ElementDetailsEdit {
  summary?: string
  notes?: string
  status?: string
  group?: string
  keywords?: string[]
  specializations?: string[]
  properties?: Record<string, string | null>
  attribute_types?: Record<string, string | null>
}

/**
 * What `editEntity` takes: an element's details as above — `group` moves it to that collection, an
 * omitted one leaves it where it is — and what only the entity edit itself carries.
 */
export type EntityEditBody = ElementDetailsEdit & {
  name?: string
  version?: string
  /** Acknowledged advice; replaces the stored set. Only advice codes are accepted. */
  accepted_advice?: readonly { code: string; reason: string }[]
  dry_run?: boolean
}

export type DiagramReplaceBody = DiagramWriteBody & {
  /** The diagram's `revision` as read: a diagram changed since is refused (409) rather than written over. */
  base_revision?: string
  /** false gives a hand-written body up: generated from the composition from then on, and arrangeable. */
  manual_layout?: boolean
  layout_patch?: LayoutPatch
  /** The stored layout set aside first: automatic layout, the patch (if any) taken over from PlantUML's picture. */
  layout_automatic?: boolean
  commands?: readonly SaveCommand[]
}
/**
 * What `patchDiagram` takes: deltas over the stored diagram, which keeps whatever none of them names. An edit
 * session of a diagram drawn from its own elements saves this — its part commands and where it put things —
 * and never restates the diagram.
 */
export type DiagramPatchBody = {
  parts?: readonly PartCommand[]
  layout_patch?: LayoutPatch
  /** The stored layout set aside first: automatic layout, the patch (if any) taken over from PlantUML's picture. */
  layout_automatic?: boolean
  /** The diagram's `revision` as read: a diagram changed since is refused (409) rather than patched. */
  base_revision?: string
  dry_run?: boolean
}
export type GeometryComposition = DiagramComposition & {
  arrangement?: import('../domain/layout/arrangementLayout').ArrangedLayout
  proposed_elements?: {
    artifact_id: string
    name: string
    specializations?: string[]
    attributes?: Record<string, string>
  }[]
  proposed_relations?: {
    artifact_id: string
    description: string
    src_multiplicity: string
    tgt_multiplicity: string
  }[]
}
