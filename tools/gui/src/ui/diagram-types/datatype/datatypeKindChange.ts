/**
 * Changing a card's kind (DT-7, sketch 01·2 `01-02-kind`): a kind that cannot hold what the card holds — fields on a
 * primitive or an enumeration, literals off an enumeration — takes its rows away, and its keys with them; a relation
 * the new kind may not have (an enumeration specializes only an enumeration or a data type) goes too. Where anything
 * goes, the change asks once, listing it, with **Change kind and remove them** and Cancel (owner OD-r2: turning the
 * fields into literals is not offered); a change that takes nothing happens at once. Either way it is one step, so it
 * never stands refused.
 */
import type { Confirmation } from '../../../domain/canvasMenu'
import { connectRefusal } from '../../../domain/connectOffers'
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import { capitalised } from '../../../domain/words'
import { withArticle } from '../../lib/indefiniteArticle'
import type { CanvasSession } from '../../lib/structureCanvases'
import {
  type ClassifierKind, KIND_NAMES, editPart, linksOf, named, nameOf, rowCollection, rowsOf,
} from './datatypeContent'
import { relationWord } from './datatypeRelations'

/** What changing `card` to `kind` proposes, and the question it asks first where something goes. */
export interface KindChange {
  readonly commands: readonly PartCommand[]
  readonly asks: Confirmation | null
}

const plural = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`

const ids = (value: unknown): readonly string[] =>
  (Array.isArray(value) ? value.filter((one): one is string => typeof one === 'string') : [])

/** What the kind holds, said to the author ("An enumeration holds literals, not fields."). */
const holds = (kind: ClassifierKind, was: 'attributes' | 'literals'): string => {
  const noun = capitalised(withArticle(KIND_NAMES[kind].toLowerCase()))
  if (kind === 'primitive') return `${noun} holds no ${was === 'literals' ? 'literals' : 'fields'}.`
  return kind === 'enumeration' ? `${noun} holds literals, not fields.` : `${noun} holds fields, not literals.`
}

/** "its generalization to Artifact", read from the card. */
const relationWords = (session: CanvasSession, card: StructureNode, link: StructureLink): string =>
  link.source === card.id ? `its ${relationWord(link.connection)} to ${named(session.content, link.target)}`
    : `its ${relationWord(link.connection)} from ${named(session.content, link.source)}`

/** The relations of `card` the new kind may not have, judged as the chooser judges a new one (`connectRefusal`). */
const refusedLinks = (session: CanvasSession, card: StructureNode, changed: StructureNode): readonly StructureLink[] =>
  linksOf(session.content, card.id).filter((link) => {
    const without = { ...session.content, links: session.content.links.filter((one) => one.id !== link.id) }
    const end = (id: string) => (id === card.id ? changed : session.content.nodes.find((one) => one.id === id))
    const [source, target] = [end(link.source), end(link.target)]
    return source !== undefined && target !== undefined
      && connectRefusal(without, session.structure, link.connection, source, target, nameOf) !== null
  })

/** A row as the question lists it: "artifact_id : Id {id}", "created_at : String [0..1]", a literal by its name. */
const rowWords = (session: CanvasSession, card: StructureNode): readonly string[] => {
  const identity = ids(card.fields['identity'])
  return rowsOf(session.content, card).map((row) => [row.name, row.type && `: ${row.type}`,
    row.multiplicity && `[${row.multiplicity}]`, identity.includes(row.id) ? '{id}' : ''].filter(Boolean).join(' '))
}

/** Whether `card` states a key over its fields. */
const hasKey = (card: StructureNode): boolean =>
  ids(card.fields['identity']).length > 0 || (Array.isArray(card.fields['unique_keys'])
    && card.fields['unique_keys'].length > 0)

export const kindChange = (session: CanvasSession, card: StructureNode, kind: ClassifierKind): KindChange => {
  const changed = { ...card, fields: { ...card.fields, classifier_kind: kind } }
  const was = rowCollection(card)
  const rows = was !== null && was !== rowCollection(changed) ? rowWords(session, card) : []
  const keyGoes = rows.length > 0 && was === 'attributes' && hasKey(card)
  const links = refusedLinks(session, card, changed)
  const commands: readonly PartCommand[] = [
    ...links.map((link): PartCommand => ({ op: 'diagram.part.disconnect', link: link.id })),
    editPart(card.id, { classifier_kind: kind, ...(rows.length && was ? { [was]: null } : {}),
      ...(keyGoes ? { identity: null, unique_keys: null } : {}) }),
  ]
  if (!rows.length && !links.length) return { commands, asks: null }
  const relations = links.map((link) => relationWords(session, card, link))
  const also = [...(keyGoes ? ['its identity key'] : []), ...relations]
  const noun = withArticle(KIND_NAMES[kind].toLowerCase())
  return {
    commands,
    asks: {
      title: `Make ${nameOf(card)} ${noun}?`,
      lead: rows.length && was ? `${holds(kind, was)} ${nameOf(card)} has ${plural(rows.length,
        was === 'literals' ? 'literal' : 'field')}:`
        : `${capitalised(noun)} cannot keep ${plural(links.length, 'relation')} of ${nameOf(card)}:`,
      items: rows.length ? rows : relations,
      remains: rows.length && also.length ? `${capitalised(also.join(' and '))} would also go.` : null,
      action: 'Change kind and remove them',
      commands,
    },
  }
}
