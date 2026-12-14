import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { pictureReadingOf } from '../ui/lib/pictureReadings'
import { mapContextOf, pictureSourceOf, portableReadingFrom } from './portableReading'

/**
 * The reader a portable file carries (B101). It runs where no sanitiser and no served policy reaches, so
 * two things are held here beside what it reads: it writes stored text only as text (XC7), and it is built
 * without Vue, from the modules the diagram page reads its pictures with.
 */
const HOSTILE = '</script><img src=x onerror=alert(1)>'

const data = JSON.stringify({
  diagram_id: 'ARC@1.x.view', diagram_name: HOSTILE, diagram_type: 'archimate-layered', classification: null,
  stamp: { exported_at: '2026-12-08T10:00:00Z', source: 'ENG', product_version: '0.14.0', exported_by: null, decision_entry: null },
  elements: [
    { artifact_id: 'APP@1.a', name: HOSTILE, artifact_type: 'application-component', summary: 's', attributes: { a: '1', n: 2 }, display_alias: 'APP_a' },
    { name: 'no id, so not an element' },
    'not an object',
  ],
  relations: [
    { artifact_id: 'C1', source: 'APP@1.a', target: 'APP@1.b', conn_type: 'archimate-serving', directed: true, source_alias: 'APP_a', target_alias: 'APP_b' },
    { artifact_id: 'C2', source: 'APP@1.a', target: 'APP@1.b', conn_type: 'archimate-association', directed: false },
    { artifact_id: 'C3', source: 'APP@1.a' },
  ],
  diagram_entities: { occurrence: [] },
})

describe('reading a portable file', () => {
  it('keeps what has its shape, as data, and leaves out what has not', () => {
    const reading = portableReadingFrom(data)

    expect(reading.diagram_name).toBe(HOSTILE)
    expect(reading.elements.map((element) => element.name)).toEqual([HOSTILE])
    expect(reading.elements[0].attributes).toEqual({ a: '1' })
    expect(reading.relations.map((relation) => relation.artifact_id)).toEqual(['C1', 'C2'])
  })

  it('walks each drawn relation in its model direction, or both ways without one', () => {
    const reading = portableReadingFrom(data)
    expect(pictureReadingOf(reading.diagram_type, pictureSourceOf(reading), reading.reading).relations).toEqual([
      { id: 'C1', source: 'APP@1.a', target: 'APP@1.b', directed: true },
      { id: 'C2', source: 'APP@1.a', target: 'APP@1.b', directed: false },
    ])
  })

  it('resolves the picture from the context the diagram page resolves it from', () => {
    const context = mapContextOf(portableReadingFrom(data))

    expect(context.entities.map((entity) => entity.display_alias)).toEqual(['APP_a'])
    expect(context.connections.map((connection) => connection.artifact_id)).toEqual(['C1', 'C2'])
    expect(context.diagramEntities).toEqual({ occurrence: [] })
  })

  it('is no JSON at all: refused, not guessed', () => {
    expect(() => portableReadingFrom('<html>')).toThrow()
  })
})

const HERE = import.meta.dirname
const IMPORT = /^import\s+(type\s+)?[^'"]*from\s+'([^']+)'/gm

/** Every module the reader's entry reaches by a value import, with its source. */
const reached = (entry: string, seen = new Map<string, string>()): Map<string, string> => {
  if (seen.has(entry)) return seen
  const source = readFileSync(entry, 'utf8')
  seen.set(entry, source)
  for (const [, typeOnly, specifier] of source.matchAll(IMPORT)) {
    if (typeOnly || !specifier.startsWith('.') || specifier.endsWith('.css')) continue
    reached(resolve(dirname(entry), `${specifier}.ts`), seen)
  }
  return seen
}

describe('the reader as built', () => {
  const modules = reached(join(HERE, 'portableReader.ts'))

  it('reaches no Vue', () => {
    const vue = [...modules].filter(([, source]) => /^import\s+(?!type\b)[^'"]*from\s+'vue(-router)?'/m.test(source))
    expect(vue.map(([path]) => path)).toEqual([])
  })

  it('writes stored text only as text (XC7)', () => {
    const sinks = /\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|createContextualFragment|DOMParser|\beval\(|new Function\(/
    const writing = [...modules].filter(([, source]) => sinks.test(source.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, '')))
    expect(writing.map(([path]) => path)).toEqual([])
    expect(readdirSync(HERE).filter((file) => file.endsWith('.ts')).length).toBeGreaterThan(2)
  })
})
