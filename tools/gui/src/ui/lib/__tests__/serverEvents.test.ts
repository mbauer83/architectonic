import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { beforeEach, describe, expect, it } from 'vitest'
import { ARTIFACT_WRITTEN, onServerEvent } from '../serverEvents'

class StreamStub {
  static opened: StreamStub[] = []
  readonly listeners = new Map<string, Array<(event: Event) => void>>()
  closed = false
  constructor(readonly url: string) { StreamStub.opened.push(this) }
  addEventListener(name: string, listener: (event: Event) => void): void {
    this.listeners.set(name, [...this.listeners.get(name) ?? [], listener])
  }
  close(): void { this.closed = true }
  emit(name: string): void { for (const listener of this.listeners.get(name) ?? []) listener(new Event(name)) }
}

beforeEach(() => {
  StreamStub.opened = []
  ;(globalThis as unknown as { EventSource: unknown }).EventSource = StreamStub
})

describe('the server event stream', () => {
  it('is opened once for every follower, and closed with the last', () => {
    const heard: string[] = []
    const stopList = onServerEvent(ARTIFACT_WRITTEN, () => heard.push('list'))
    const stopPage = onServerEvent(ARTIFACT_WRITTEN, () => heard.push('page'))
    const stopSync = onServerEvent('sync_status_changed', () => heard.push('sync'))

    expect(StreamStub.opened).toHaveLength(1)
    const [stream] = StreamStub.opened
    expect(stream.url).toContain('/api/events')

    stream.emit(ARTIFACT_WRITTEN)
    expect(heard).toEqual(['list', 'page'])

    stopList()
    stream.emit(ARTIFACT_WRITTEN)
    stream.emit('sync_status_changed')
    expect(heard).toEqual(['list', 'page', 'page', 'sync'])
    expect(stream.closed).toBe(false)

    stopPage()
    stopSync()
    expect(stream.closed).toBe(true)
  })

  it('is opened again by the next follower after the last one left', () => {
    onServerEvent(ARTIFACT_WRITTEN, () => {})()
    const heard: string[] = []
    const stop = onServerEvent(ARTIFACT_WRITTEN, () => heard.push('again'))

    expect(StreamStub.opened).toHaveLength(2)
    StreamStub.opened[1].emit(ARTIFACT_WRITTEN)
    expect(heard).toEqual(['again'])
    stop()
  })

  it('is the only place that opens the stream', () => {
    const source = resolve(dirname(fileURLToPath(import.meta.url)), '../../..')
    const files = (readdirSync(source, { recursive: true }) as string[])
      .filter((name) => /\.(ts|vue)$/.test(name) && !/\.test\.ts$|__tests__/.test(name))
    const opening = files.filter((name) => readFileSync(join(source, name), 'utf8').includes('new EventSource('))

    expect(opening.map((name) => name.replaceAll('\\', '/'))).toEqual(['ui/lib/serverEvents.ts'])
  })
})
