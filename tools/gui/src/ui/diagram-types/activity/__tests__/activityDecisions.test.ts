/**
 * A decision's words and shape, an end's kind, and an object node left out of the flow (AC-2, AC-11, AC-12, AC-15,
 * AC-16, AC-24): what the menus offer and the commands they make, the naming strip, and the tags on the picture.
 */
import { describe, expect, it } from 'vitest'
import type { AddEntry } from '../../../../domain/partCommands'
import { structureContent } from '../../../../domain/structureOffers'
import { activityMenuAt } from '../activityMenus'
import { activityNaming } from '../activitySheet'
import { activityNotices } from '../activityNotices'
import { readingOrder, stepOf } from '../activityOrder'
import { diagram, edge, plus, session } from './fixtures/activitySession'

const box = { x: 10, y: 20, width: 30, height: 40 }
const stepAt = (node: string, kind: string) => ({ place: { node, kind, box }, point: null })
const entry = (entries: readonly AddEntry[], label: string): AddEntry => entries.find((one) => one.label === label)!

describe('a decision', () => {
  it('AC-11: is named in one strip — condition, then, else — and an empty one is kept, nothing invented', () => {
    const naming = activityNaming('d1', session(diagram()))!

    expect(naming.label).toBe('Condition')
    expect(naming.also?.map((one) => [one.label, one.value])).toEqual([['then', 'yes'], ['else', 'no']])
    expect(naming.edit('Valid', null, { then_label: 'ok', else_label: '' })).toEqual([
      { op: 'diagram.part.edit', node: 'd1', fields: { then_label: 'ok', else_label: '' } }])
    expect(naming.edit('Valid', null, { then_label: 'yes', else_label: 'no' })).toEqual([])
  })

  it('AC-12: "Make it a switch" asks the same question once, an arm per case, in the decision\'s place', () => {
    const made = entry(activityMenuAt(stepAt('d1', 'decision'), session(diagram())).entries, 'Make it a switch')
    const create = made.commands.find((one) => one.op === 'diagram.part.create')

    expect(made.commands.slice(0, 4).map((one) => one.op)).toEqual(['diagram.part.disconnect', 'diagram.part.disconnect',
      'diagram.part.disconnect', 'diagram.part.create'])
    expect(create).toMatchObject({ kind: 'switch', fields: { expression: 'Valid' }, ends: [
      { connection: 'step-in-lane', node: 'sys' },
      { connection: 'step-flow', node: 'a2', direction: 'in' },
      { connection: 'step-case', node: 'a3' }, { connection: 'step-case', node: 'a4' },
    ] })
    expect(made.commands.filter((one) => one.op === 'diagram.part.edit').map((one) =>
      one.op === 'diagram.part.edit' && one.fields['label'])).toEqual(['yes', 'no'])
    expect(made.commands.at(-1)).toEqual({ op: 'diagram.part.remove', node: 'd1' })
  })

  it('AC-12, AC-24: F2 is an entry — a decision\'s strip, another step\'s name — naming as a step of its own', () => {
    const decision = entry(activityMenuAt(stepAt('d1', 'decision'), session(diagram())).entries,
      'Edit condition and labels')
    const action = entry(activityMenuAt(stepAt('a2', 'action'), session(diagram())).entries, 'Rename')

    expect([decision.key, decision.names, decision.commands]).toEqual(['F2', 'd1', []])
    expect([action.key, action.names]).toEqual(['F2', 'a2'])
  })
})

describe('an end', () => {
  it('AC-15: its kind is chosen as it is made — stop, kill or detach — not set afterwards', () => {
    const end = entry(activityMenuAt({ place: null, point: plus(null, 'sys', 'a4') }, session(diagram())).entries,
      'End…')
    const kinds = end.follow && 'menu' in end.follow ? end.follow.menu.entries : []

    expect(kinds.map((one) => one.label)).toEqual(['Stop — the activity ends', 'Kill — the activity is aborted',
      'Detach — only this flow ends'])
    expect(kinds.map((one) => one.commands.find((command) => command.op === 'diagram.part.create')))
      .toMatchObject([{ fields: { end_kind: 'stop' } }, { fields: { end_kind: 'kill' } },
        { fields: { end_kind: 'detach' } }])
  })
})

describe('a lane named in place', () => {
  it('AC-2: Tab goes on from a lane\'s name to the lane on its right; the last lane has none to go to', () => {
    const lanes = session(diagram())

    expect(activityNaming('you', lanes)?.next).toBe('sys')
    expect(activityNaming('sys', lanes)?.next).toBeUndefined()
  })
})

describe('an object node out of the flow', () => {
  it('AC-16: is tagged on the picture until a flow joins it', () => {
    const content = structureContent({ swimlane: [{ id: 'you', label: 'You' }],
      object_node: [{ id: 'o1', label: 'Order' }, { id: 'o2', label: 'Bill' }], action: [{ id: 'a', label: 'A' }] },
    [edge('step-in-lane', 'o1', 'you'), edge('step-in-lane', 'o2', 'you'), edge('step-in-lane', 'a', 'you'),
      edge('object-flow', 'a', 'o2')])
    const places = [{ node: 'o1', kind: 'object_node', box }, { node: 'o2', kind: 'object_node', box }]

    expect(activityNotices({ places, points: [] }, session(content))).toEqual([
      { x: 44, y: 20, text: 'not in the flow — connect it', tone: 'warn' }])
  })
})

describe('the Tab order', () => {
  it('AC-10: puts each step\'s "+"s right after it, in the order the picture holds them', () => {
    const after = (id: string, step: string) => ({ id, x: 0, y: 0, container: 'sys', at: { after: step },
      heading: id })
    const reading = { places: [], points: [after('p-a2', 'a2'), after('p-a1-you', 'a1'), after('p-a1-sys', 'a1')] }

    expect(readingOrder(session(diagram()), reading).slice(0, 7)).toEqual(['you', 'sys', 'a1', 'p-a1-you', 'p-a1-sys',
      'a2', 'p-a2'])
  })
})

describe('connecting a step (AC-18, AC-24, AC-26)', () => {
  const connectMenu = (node: string, kind: string) => {
    const entry = activityMenuAt(stepAt(node, kind), session(diagram())).entries.find((one) => one.key === 'C')
    return entry?.follow && 'menu' in entry.follow ? entry.follow.menu : null
  }

  it('connects a step with no way on at once — how a loose end is reconnected', () => {
    const store = connectMenu('a4', 'action')!

    expect(store.entries.map((one) => one.label)).toContain('‘Ask’')
    expect(store.entries.find((one) => one.label === '‘Ask’')?.commands).toMatchObject([{ op: 'diagram.part.connect',
      source: 'a4', target: 'a1', connection: 'step-flow' }])
  })

  it('asks a step that already flows on: replace its flow, or add a decision whose arms go to both', () => {
    const target = connectMenu('a1', 'action')!.entries.find((one) => one.label === '‘Store’')!
    const asked = target.follow && 'menu' in target.follow ? target.follow.menu.entries : []

    expect(asked.map((one) => one.label)).toEqual(['Replace: flow to ‘Store’ instead', 'Add a decision here'])
    expect(asked[0].commands).toMatchObject([{ op: 'diagram.part.disconnect', link: 'step-flow-a1-a2' },
      { op: 'diagram.part.connect', source: 'a1', target: 'a4' }])
    expect(asked[1].commands.at(-1)).toMatchObject({ kind: 'decision', ends: [{ connection: 'step-in-lane' },
      { connection: 'step-flow', node: 'a1' }, { connection: 'step-then', node: 'a2' },
      { connection: 'step-else', node: 'a4' }] })
  })

  it('is judged by the server before a target is chosen, so a W049 target is dimmed (AC-17)', () => {
    expect(connectMenu('a4', 'action')?.judgedBy).toEqual(['W049'])
  })

  it('AC-17: on a branching step, points one of its arms elsewhere — the arm first, then a judged target list', () => {
    const arms = connectMenu('d1', 'decision')!
    const no = arms.entries.find((one) => one.label === 'the ‘no’ arm')!
    const targets = no.follow && 'menu' in no.follow ? no.follow.menu : null

    expect(arms.heading).toBe('Point an arm of ‘Valid’ elsewhere')
    expect(arms.entries.map((one) => one.label)).toEqual(['the ‘yes’ arm', 'the ‘no’ arm'])
    expect(targets?.judgedBy).toEqual(['W049'])
    expect(targets?.heading).toBe('Point the ‘no’ arm to')
    expect(targets?.entries.map((one) => one.label)).toEqual(['‘Ask’', '‘Check’', '‘Fix’'])
    expect(targets?.entries[0].commands).toEqual([{ op: 'diagram.part.disconnect', link: 'step-else-d1-a4' },
      { op: 'diagram.part.connect', link: expect.stringMatching(/^d1-step-else-/) as string, connection: 'step-else',
        source: 'd1', target: 'a1' }])
  })
})

describe('moving a step along its flow (AC-29)', () => {
  const chain = () => structureContent({ swimlane: [{ id: 'you', label: 'You' }],
    action: ['p', 's', 'n', 'm'].map((id) => ({ id, label: id.toUpperCase() })) }, [
    ...['p', 's', 'n', 'm'].map((id) => edge('step-in-lane', id, 'you')),
    edge('step-flow', 'p', 's'), edge('step-flow', 's', 'n'), edge('step-flow', 'n', 'm')])
  const flows = (commands: readonly { op: string }[]) => commands.flatMap((one) =>
    ('source' in one && 'target' in one ? [`${String(one.source)}→${String(one.target)}`] : []))

  it('Alt+↓ changes places with the next step, the flow joined where it left', () => {
    const moved = stepOf('s', 'ArrowDown', session(chain()))

    expect(moved && 'commands' in moved ? flows(moved.commands) : moved).toEqual(['p→n', 'n→s', 's→m'])
    expect(moved && 'says' in moved ? moved.says : '').toBe('‘S’ after ‘N’ — the flow is joined where it left')
  })

  it('Alt+↑ changes places with the step before; at a branch or an end it says why not', () => {
    const moved = stepOf('n', 'ArrowUp', session(chain()))

    expect(moved && 'commands' in moved ? flows(moved.commands) : moved).toEqual(['p→n', 'n→s', 's→m'])
    expect(stepOf('m', 'ArrowDown', session(chain()))).toHaveProperty('refused',
      '‘M’ moves along a plain chain only: a branch, a join or an end is after it')
    expect(stepOf('a3', 'ArrowUp', session(diagram()))).toHaveProperty('refused')
  })
})

describe('a switch\'s cases and a fork\'s branches (AC-13, AC-14)', () => {
  /** Ask → a switch "Kind" with two cases, and a fork with `branches` empty branches, all meeting at Store. */
  const branching = (branches: number) => structureContent({ swimlane: [{ id: 'sys', label: 'System' }],
    action: [{ id: 'a1', label: 'Ask' }, { id: 'a4', label: 'Store' }], switch: [{ id: 's1', expression: 'Kind' }],
    fork: [{ id: 'f1' }] }, [
    ...['a1', 's1', 'f1', 'a4'].map((id) => edge('step-in-lane', id, 'sys')),
    edge('step-flow', 'a1', 's1'), { ...edge('step-case', 's1', 'f1'), id: 'c1' },
    { ...edge('step-case', 's1', 'f1'), id: 'c2' },
    ...Array.from({ length: branches }, (_, at) => ({ ...edge('step-fork-branch', 'f1', 'a4'), id: `b${at + 1}` })),
  ])
  const picture = { places: [{ node: 's1', kind: 'switch', box }, { node: 'f1', kind: 'fork', box }], points: [] }

  it('AC-13, AC-14: "+ case" and "+ branch" stand beside the switch and the fork, as their menus offer them', () => {
    const buttons = activityNotices(picture, session(branching(2))).filter((one) => one.tone === 'act')

    expect(buttons.map((one) => [one.text, one.x, one.y])).toEqual([['+ case', 44, 20], ['+ branch', 44, 20]])
    expect(buttons.map((one) => ('entry' in one ? one.entry.commands[0] : null))).toMatchObject([
      { op: 'diagram.part.connect', connection: 'step-case', source: 's1', target: 'f1' },
      { op: 'diagram.part.connect', connection: 'step-fork-branch', source: 'f1', target: 'a4' }])
  })

  it('AC-14: a fork of two branches keeps them, offering to remove the fork instead (A10)', () => {
    const removal = entry(activityMenuAt(stepAt('f1', 'fork'), session(branching(2))).entries, 'Remove a branch…')
    const menu = removal.follow && 'menu' in removal.follow ? removal.follow.menu : null

    expect(menu?.heading).toBe('A fork keeps at least two branches (A10)')
    expect(menu?.entries.map((one) => [one.label, one.commands])).toEqual([['Remove the fork instead',
      [{ op: 'diagram.part.remove', node: 'f1' }]]])
  })

  it('AC-14: a fork of three loses an empty branch at once', () => {
    const removal = entry(activityMenuAt(stepAt('f1', 'fork'), session(branching(3))).entries,
      'Remove an empty branch')

    expect(removal.commands).toEqual([{ op: 'diagram.part.disconnect', link: 'b1' }])
  })
})
