/**
 * The data-type canvas's menus, field entry, relation chooser and deletions (DT-1 … DT-3, DT-8 … DT-12, DT-17 …
 * DT-23, DT-25), over the structure the catalogue serves.
 */
import { describe, expect, it } from 'vitest'
import {
  type ChoicePrompt, type Confirmation, type LineEntry, type MenuFollow, choiceCommands,
} from '../../../../domain/canvasMenu'
import type { AddEntry } from '../../../../domain/partCommands'
import type { InsertionPoint } from '../../../../domain/canvasPicture'
import { datatypeMenuAt, datatypeSelectionMenu } from '../datatypeMenus'
import { relationChooser } from '../datatypeRelations'
import { datatypeProperties } from '../datatypeSheet'
import { diagram, session } from './datatypeSession'

const node = (content: ReturnType<typeof diagram>, id: string) => {
  const found = content.nodes.find((one) => one.id === id)
  if (!found) throw new Error(`no ${id}`)
  return found
}
const labels = (entries: readonly AddEntry[]) => entries.map((entry) => entry.label)
const point = (container: string, index: number, heading = 'Inside'): InsertionPoint =>
  ({ id: `${container}:${index}`, x: 0, y: 0, container, at: { index }, heading })
const entryOf = (follow: MenuFollow | undefined): LineEntry => {
  if (!follow || !('entry' in follow)) throw new Error('no entry')
  return follow.entry
}

describe('the paper menu (DT-1)', () => {
  it('offers the classifier kinds, a package and a class with a first field — no relation', () => {
    const menu = datatypeMenuAt({ place: null, point: null }, session(diagram()))

    expect(menu.heading).toBe('Here')
    expect(labels(menu.entries)).toEqual(['Class here', 'Data type here', 'Enumeration here', 'Primitive here',
      'Interface here', 'Package here', 'Class here, with a first field'])
    expect(menu.entries[0].names).toBe(menu.entries[0].commands[0].op === 'diagram.part.create'
      ? menu.entries[0].commands[0].node : null)
  })
})

describe('a card\'s menu (DT-2, DT-3)', () => {
  it('between two rows offers a field there, what may be done to the row above, then to the card', () => {
    const content = diagram()
    const menu = datatypeMenuAt({ place: null, point: point('art', 1, 'Inside Artifact, after ‘artifact_id’') },
      session(content))

    expect(menu.heading).toBe('Inside Artifact, after ‘artifact_id’')
    expect(labels(menu.entries).slice(0, 3)).toEqual(['Field here', 'Add a unique key on artifact_id',
      'Delete field artifact_id (and take it out of its key)'])
    expect(menu.entries[2].tells).toBe('Field artifact_id deleted and taken out of Artifact’s key.')
    expect(labels(menu.entries)).toContain('Connect Artifact to…')
    expect(menu.entries.at(-1)?.danger).toBe(true)
  })

  it('on a primitive offers no field, and to make it a data type', () => {
    const menu = datatypeMenuAt({ place: { node: 'id', kind: 'classifier', box: { x: 0, y: 0, width: 1, height: 1 } },
      point: null }, session(diagram()))

    expect(labels(menu.entries)).not.toContain('Field here')
    expect(labels(menu.entries)).toContain('Make it a data type (then it can hold fields)')
  })

  it('on an enumeration offers a literal', () => {
    const menu = datatypeMenuAt({ place: null, point: point('st', 2) }, session(diagram()))

    expect(labels(menu.entries)[0]).toBe('Literal here')
  })

  it('offers a new interface realized by the card while there is none, as one step named in place (DT-19)', () => {
    const menu = datatypeMenuAt({ place: null, point: point('dia', 0) }, session(diagram()))
    const entry = menu.entries.find((one) => one.label === 'New interface, realized by Diagram')

    expect(entry?.commands.map((command) => command.op)).toEqual(['diagram.part.create', 'diagram.part.connect'])
    expect(entry?.names).toBeTruthy()
  })
})

describe('the one-line field entry (DT-8 … DT-10)', () => {
  const entry = () => {
    const content = diagram()
    return entryOf(datatypeMenuAt({ place: null, point: point('dia', 0) }, session(content)).entries[0].follow)
  }

  it('suggests primitives and this diagram\'s classifiers after `:`, and multiplicities after `[`', () => {
    expect(entry().suggest('kind : S').map((one) => [one.label, one.note])).toEqual([['String', 'primitive'],
      ['Status', 'enumeration']])
    expect(entry().suggest('tags : String [').map((one) => one.text)).toContain('tags : String [0..1]')
    expect(entry().keys.map((one) => one.key)).toEqual([':', '[', 'Enter', 'Esc'])
  })

  it('adds a typed field with its multiplicity at the boundary it was opened at', () => {
    const made = entry().make('owner : Artifact [0..1]')

    expect(made).toEqual({ commands: [{ op: 'diagram.subpart.create', node: 'dia', collection: 'attributes', at: 0,
      item: { id: expect.stringMatching(/^attribute-/) as unknown, name: 'owner',
        type: { kind: 'classifier', id: 'art' }, multiplicity: '0..1' } }] })
  })

  it('refuses a name the card already has, and a multiplicity that is none', () => {
    const art = entryOf(datatypeMenuAt({ place: null, point: point('art', 0) }, session(diagram())).entries[0].follow)

    expect(art.make('status : String')).toEqual({ refused: 'Artifact already has a field ‘status’.' })
    expect('refused' in entry().make('x [1..0]')).toBe(true)
  })

  it('offers to create an unknown type here as a data type, or to keep it unresolved', () => {
    const made = entry().make('digest : Hash')

    expect('choices' in made && made.choices.map((one) => one.label)).toEqual([
      '+ Create data type ‘Hash’ here, and use it', 'Keep ‘Hash’ unresolved — E332 until it is declared'])
    const created = 'choices' in made ? made.choices[0].commands : []
    expect(created.map((one) => one.op)).toEqual(['diagram.part.create', 'diagram.subpart.create'])
  })
})

describe('the relation chooser (DT-12)', () => {
  it('reads each choice from the drag\'s start, and refuses a class specializing an enumeration and a cycle', () => {
    const content = diagram()
    const chooser = relationChooser(session(content), node(content, 'art'), node(content, 'st'))

    expect(chooser.title).toBe('Artifact → Status')
    expect(chooser.options[0].label).toBe('Artifact is associated with Status · association')
    const generalization = chooser.options.find((one) => one.label.includes('specializes'))
    expect(generalization?.refused).toBe('not from a class to a enumeration')
    const back = relationChooser(session(content), node(content, 'art'), node(content, 'dia'))
    expect(back.options.find((one) => one.label.includes('specializes'))?.refused).toBe('it would close a cycle')
  })

  it('refuses a second whole for a composed part (D10)', () => {
    const content = diagram({}, [{ id: 'c1', conn_type: 'dt-composition', source: 'art', target: 'st' }])
    const chooser = relationChooser(session(content), node(content, 'dia'), node(content, 'st'))

    expect(chooser.options.find((one) => one.label.includes('composed'))?.refused)
      .toBe('Status already belongs to Artifact')
  })
})

describe('changing a card\'s kind (DT-7)', () => {
  const kindChoice = (id: string, kind: string) => {
    const field = datatypeProperties(id, session(diagram()))?.fields.find((one) => one.key === 'classifier_kind')
    const choice = field?.control === 'choice' ? field.choices.find((one) => one.value === kind) : undefined
    if (!choice) throw new Error(`no ${kind}`)
    return choice
  }

  it('asks once where it would orphan rows, listing them, with the key and the relations that go too', () => {
    const choice = kindChoice('art', 'enumeration')

    expect(choice.asks?.title).toBe('Make Artifact an enumeration?')
    expect(choice.asks?.lead).toBe('An enumeration holds literals, not fields. Artifact has 2 fields:')
    expect(choice.asks?.items).toEqual(['artifact_id : Id {id}', 'status : Status'])
    expect(choice.asks?.remains).toBe('Its identity key and its generalization from Diagram would also go.')
    expect(choice.asks?.action).toBe('Change kind and remove them')
    expect(choice.asks?.commands).toEqual([
      { op: 'diagram.part.disconnect', link: 'g1' },
      { op: 'diagram.part.edit', node: 'art', fields: { classifier_kind: 'enumeration', attributes: null,
        identity: null, unique_keys: null } },
    ])
    expect(choice.commands).toEqual(choice.asks?.commands)
  })

  it('asks where only a relation would go', () => {
    const choice = kindChoice('dia', 'datatype')

    expect(choice.asks?.lead).toBe('A data type cannot keep 1 relation of Diagram:')
    expect(choice.asks?.items).toEqual(['its generalization to Artifact'])
    expect(choice.asks?.remains).toBeNull()
  })

  it('happens at once where nothing would be orphaned', () => {
    const choice = kindChoice('id', 'datatype')

    expect(choice.asks).toBeUndefined()
    expect(choice.commands).toEqual([{ op: 'diagram.part.edit', node: 'id', fields: { classifier_kind: 'datatype' } }])
  })
})

describe('deleting (DT-18, DT-23, DT-25)', () => {
  it('a classifier typing fields asks what they become, in a choice (CC-B11), naming each field and its key', () => {
    const content = diagram()
    const entry = datatypeMenuAt({ place: { node: 'id', kind: 'classifier', box: { x: 0, y: 0, width: 1, height: 1 } },
      point: null }, session(content)).entries.at(-1)
    const follow = entry?.follow
    const prompt: ChoicePrompt | null = follow && 'choice' in follow ? follow.choice : null

    expect(prompt?.title).toBe('Delete Id?')
    expect(prompt?.lead).toBe('1 field on this diagram is typed by it:')
    expect(prompt?.items).toEqual([{ name: 'Artifact.artifact_id', rest: ' : Id {id} — in Artifact’s identity key' }])
    expect(prompt?.action).toBe('Delete Id')
    const [untyped, retype] = prompt?.options ?? []
    expect(untyped.label).toBe('Leave them untyped')
    expect(choiceCommands(untyped, 0)).toEqual([{ op: 'diagram.part.remove', node: 'id',
      resolution: { choice: 'clear-references' } }])
    expect(retype.label).toBe('Retype them to…')
    expect('values' in retype ? retype.values.map((one) => one.label) : []).toEqual(['Artifact', 'Diagram', 'Status'])
    expect(choiceCommands(retype, 1)).toEqual([{ op: 'diagram.part.remove', node: 'id',
      resolution: { choice: 'retarget-references', to: 'dia' } }])
  })

  it('a classifier with relations only counts them first', () => {
    const entry = datatypeMenuAt({ place: { node: 'dia', kind: 'classifier', box: { x: 0, y: 0, width: 1,
      height: 1 } }, point: null }, session(diagram())).entries.at(-1)
    const follow = entry?.follow
    const confirm: Confirmation | null = follow && 'confirm' in follow ? follow.confirm : null

    expect(confirm?.items).toEqual(['Diagram — generalization → Artifact'])
    expect(confirm?.remains).toBe('No field is typed by it.')
  })
})

describe('a relation\'s ends (DT-14, DT-22)', () => {
  const composition = { id: 'c1', conn_type: 'dt-composition', source: 'art', target: 'dia', src_multiplicity: '1',
    tgt_multiplicity: '0..*' }
  const menuOf = () => datatypeMenuAt({ place: { node: 'c1', kind: 'link', box: { x: 0, y: 0, width: 1,
    height: 1 } }, point: null }, session(diagram({}, [composition])))

  it('the relation\'s menu edits each end, then attaches an association class, then deletes', () => {
    expect(labels(menuOf().entries)).toEqual(['Multiplicity at Artifact…', 'Multiplicity at Diagram…',
      'Attach an association class', 'Delete relation'])
  })

  it('suggests the usual multiplicities and refuses, while typing, a bad one and "*" on the whole', () => {
    const whole = entryOf(menuOf().entries[0].follow)

    expect(whole.initial).toBe('1')
    expect(whole.suggest('').map((one) => one.label)).toEqual(['1', '0..1', '*', '1..*', 'n..m'])
    expect(whole.refuses?.('1..0')).toBe('‘1..0’ is not a multiplicity. Use n, n..m (m not below n), n..*, or *.')
    expect(whole.refuses?.('*')).toBe('‘*’ is more than this end may be: at most 1.')
    expect(whole.make('*')).toEqual({ refused: '‘*’ is more than this end may be: at most 1.' })
    expect(whole.refuses?.('0..1')).toBeNull()
    const part = entryOf(menuOf().entries[1].follow)
    expect(part.refuses?.('*')).toBeNull()
    expect(part.make('1..*')).toEqual({ commands: [{ op: 'diagram.part.edit', node: 'c1',
      fields: { tgt_multiplicity: '1..*' } }] })
  })
})

describe('a selection (DT-17, DT-20, DT-21)', () => {
  it('of three cards joins them in an n-ary association or puts them in a new package', () => {
    const menu = datatypeSelectionMenu(['art', 'dia', 'st'], session(diagram()))

    expect(labels(menu?.entries ?? [])).toEqual(['Join 3 classifiers in an n-ary association', 'Put in a new package',
      'Delete 3 parts'])
  })

  it('of generalizations to one general puts them in a set', () => {
    const content = diagram({}, [{ id: 'g2', conn_type: 'dt-generalization', source: 'st', target: 'art' }])

    expect(labels(datatypeSelectionMenu(['g1', 'g2'], session(content))?.entries ?? []))
      .toContain('Put in a generalization set')
  })
})

describe('the Properties panel (DT-5, DT-15)', () => {
  it('shows a card\'s name, kind, abstract, role and package; a relation\'s two ends', () => {
    const content = diagram({}, [{ id: 'a1', conn_type: 'dt-association', source: 'art', target: 'dia',
      tgt_multiplicity: '0..*' }])

    expect(datatypeProperties('art', session(content))?.fields.map((one) => one.label))
      .toEqual(['Name', 'Kind', 'Abstract', 'Role', 'Package'])
    const ends = datatypeProperties('a1', session(content))?.fields ?? []
    expect(ends.map((one) => one.label)).toContain('Diagram end · Multiplicity')
    expect(ends.find((one) => one.key === 'tgt_multiplicity')?.value).toBe('0..*')
  })
})
