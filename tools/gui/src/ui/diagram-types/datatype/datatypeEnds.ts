/**
 * A relation's end multiplicities, typed in one field each (DT-14, sketch 01·5 `01-05-mult`): the field opens on what
 * the end states, suggests "1 · 0..1 · * · 1..* · n..m", and says while typing why what is typed may not stand — not a
 * multiplicity ("1..0"), or more than the end may be ("*" on a composition's whole, D11) — and `Enter` does not take
 * it then. An n-ary association's end has one multiplicity, at the classifier it reaches. Role, navigability and
 * qualifier are the Properties panel's (DT-15).
 */
import type { LineEntry } from '../../../domain/canvasMenu'
import { endMultiplicityRefusal } from '../../../domain/connectOffers'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureLink } from '../../../domain/structureOffers'
import type { CanvasSession } from '../../lib/structureCanvases'
import { CLASSIFIER, NARY_END, editPart, named } from './datatypeContent'
import { MULTIPLICITIES } from './datatypeFields'

/** The relations whose two ends each state a multiplicity. */
export const ENDED: readonly string[] = ['dt-association', 'dt-aggregation', 'dt-composition']

const text = (value: unknown): string => (typeof value === 'string' ? value : '')

const multiplicityEntry = (session: CanvasSession, link: StructureLink, field: string, at: string): LineEntry => {
  const refusal = (typed: string) => endMultiplicityRefusal(session.structure, link.connection, field, typed)
  return {
    title: `Multiplicity at ${named(session.content, at)}`, placeholder: 'n..m', initial: text(link.fields?.[field]),
    keys: [{ key: 'Enter', does: 'keep' }, { key: 'Esc', does: 'cancel' }],
    suggest: (typed) => [
      ...MULTIPLICITIES.map((one) => ({ label: one, note: 'multiplicity', text: one })),
      { label: 'n..m', note: 'a range', text: '0..' },
    ].filter((one) => one.text.startsWith(typed.trim()) && one.text !== typed.trim()),
    warn: () => null,
    refuses: refusal,
    make: (typed) => {
      const refused = refusal(typed)
      return refused ? { refused }
        : { commands: [editPart(link.id, { [field]: typed.trim() === '' ? null : typed.trim() })] }
    },
  }
}

/** The entries that edit a relation's end multiplicities, one per end, named after the classifier at that end. */
export const endEntries = (session: CanvasSession, link: StructureLink): readonly AddEntry[] => {
  const ends: readonly (readonly [string, string])[] = ENDED.includes(link.connection)
    ? [['src_multiplicity', link.source], ['tgt_multiplicity', link.target]]
    : link.connection === NARY_END ? [['multiplicity', link.target]] : []
  return ends.map(([field, at]) => ({ kind: CLASSIFIER, label: `Multiplicity at ${named(session.content, at)}…`,
    commands: [], follow: { entry: multiplicityEntry(session, link, field, at) } }))
}
