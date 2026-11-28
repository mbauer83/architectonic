/**
 * The add menu offers only what is valid at a place, and a missing prerequisite comes with the thing asked for
 * in one entry (owner 2026-11-27). Read over the structures the catalogue serves (`structure_offers.json`).
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Schema } from 'effect'
import { describe, expect, it } from 'vitest'
import { addEntries } from '../addMenuEntries'
import { isPartCommand, partCommandText, proposedContent } from '../partCommands'
import { DiagramStructureSchema } from '../schemas/diagramStructure'
import { structureContent } from '../structureOffers'

const { types } = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../../../tests/fixtures/structure_offers.json', import.meta.url)), 'utf-8'),
) as { types: Record<string, { structure: unknown }> }

const structureOf = (type: string) => Schema.decodeUnknownSync(DiagramStructureSchema)(types[type].structure)
const minting = () => {
  let next = 0
  return (kind: string) => `${kind}-${++next}`
}
const empty = structureContent({}, [])

describe('the add menu at a place', () => {
  it('on an empty banded diagram offers the bands at their minimum, and a step only with its band', () => {
    const entries = addEntries(empty, structureOf('activity'), null, minting())

    const [bands, ...withBand] = entries
    expect(bands.commands).toHaveLength(2)
    expect(bands.label).toBe('Two swimlanes here')
    expect(entries.every((entry) => entry.commands.every(isPartCommand))).toBe(true)
    const action = withBand.find((entry) => entry.kind === 'action')
    expect(action?.label).toBe('Two swimlanes here, with an action in the first')
    expect(action?.commands.map((command) => command.op === 'diagram.part.create' && command.kind))
      .toEqual(['swimlane', 'swimlane', 'action'])
  })

  it('places what it creates inside a band in that band', () => {
    const structure = structureOf('activity')
    const lanes = structureContent({ swimlane: [{ id: 'you' }, { id: 'sys' }] }, [])

    const inside = addEntries(lanes, structure, 'sys', minting())

    expect(inside.map((entry) => entry.kind)).toEqual(['action', 'decision', 'end', 'fork', 'object_node', 'switch'])
    expect(inside[0].commands[0]).toMatchObject({ kind: 'action', ends: [{ connection: 'step-in-lane', node: 'sys' }] })
    expect(addEntries(lanes, structure, null, minting()).map((entry) => entry.kind)).not.toContain('action')
  })

  it('offers on a sequence\'s empty paper a lifeline, and a message only with its lifeline', () => {
    const entries = addEntries(empty, structureOf('sequence'), null, minting())

    expect(entries.map((entry) => entry.label)).toContain('Lifeline here')
    expect(entries.find((entry) => entry.kind === 'message')?.commands).toHaveLength(2)
  })

  it('sees what the session already created, so the next menu builds on it', () => {
    const structure = structureOf('activity')
    const [bands] = addEntries(empty, structure, null, minting())

    const now = proposedContent(empty, bands.commands)

    expect(now.nodes.map((node) => node.kind)).toEqual(['swimlane', 'swimlane'])
    expect(addEntries(now, structure, now.nodes[0].id, minting()).map((entry) => entry.kind)).toContain('action')
    expect(partCommandText(bands.commands[0], { node: (id) => id, kind: (kind) => kind, part: (_n, part) => part }))
      .toBe('Add swimlane')
  })
})
