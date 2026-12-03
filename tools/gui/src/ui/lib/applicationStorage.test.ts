import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'
import { PREFERENCE_KEYS, STORAGE_KEYS, WORK_KEYS, forgetTheReadersWork } from './applicationStorage'

/**
 * Signing out clears what the application kept in the browser, which it can only do for keys it knows.
 * So every key is declared in `applicationStorage`, and this holds the writers to that list: a file
 * that writes to a browser store takes its key from the list, and no file spells a listed key a second
 * time. A writer that kept its own literal would survive signing out unnoticed.
 */

const SOURCE_ROOT = join(import.meta.dirname, '..', '..')
const REGISTRY = 'ui/lib/applicationStorage.ts'
/** A write to a browser store, under whatever name the writer holds it by. */
const STORE_WRITE = /\b(localStorage|sessionStorage|storage|store\??)\.setItem\(/

const sourcesUnder = (directory: string): string[] => readdirSync(directory).flatMap((name) => {
  const path = join(directory, name)
  if (statSync(path).isDirectory()) return name === '__tests__' ? [] : sourcesUnder(path)
  return /\.(ts|vue)$/.test(name) && !/\.test(-d)?\.ts$/.test(name) ? [path] : []
})

const sources = (): readonly { name: string; text: string }[] => sourcesUnder(SOURCE_ROOT)
  .map((path) => ({ name: relative(SOURCE_ROOT, path), text: readFileSync(path, 'utf8') }))

class MemoryStore {
  readonly held = new Map<string, string>()
  removeItem(key: string): void { this.held.delete(key) }
}

describe('the keys the application keeps in the browser', () => {
  it('reads the writers it means to hold to the list', () => {
    const writers = sources().filter((source) => STORE_WRITE.test(source.text)).map((source) => source.name)
    expect(writers).toContain('ui/composables/useSyncCoordination.ts')
    expect(writers).toContain('ui/lib/diagramReturn.ts')
  })

  it('has every writer take its key from the list', () => {
    const own = sources().filter((source) => STORE_WRITE.test(source.text) && source.name !== REGISTRY
      && !source.text.includes('applicationStorage'))
    expect(own.map((source) => source.name)).toEqual([])
  })

  it('has no file spell a listed key a second time', () => {
    const spelled = sources().filter((source) => source.name !== REGISTRY).flatMap((source) =>
      Object.values(STORAGE_KEYS).filter((key) => source.text.includes(`'${key}'`)).map((key) => `${source.name}: ${key}`))
    expect(spelled).toEqual([])
  })

  it('names each key once', () => {
    const keys = Object.values(STORAGE_KEYS)
    expect(new Set(keys).size).toBe(keys.length)
  })

  it('puts each key in one kind', () => {
    const work = new Set<string>(Object.values(WORK_KEYS))
    expect(Object.values(PREFERENCE_KEYS).filter((key) => work.has(key))).toEqual([])
  })

  it('clears what the reader worked on, and keeps their preferences and what another page wrote', () => {
    const store = new MemoryStore()
    for (const key of Object.values(STORAGE_KEYS)) store.held.set(key, 'x')
    store.held.set('another-page', 'kept')

    forgetTheReadersWork([store])

    expect(new Set(store.held.keys())).toEqual(new Set(['another-page', ...Object.values(PREFERENCE_KEYS)]))
  })
})
