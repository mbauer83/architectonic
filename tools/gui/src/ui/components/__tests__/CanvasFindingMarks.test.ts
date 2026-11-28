// @vitest-environment jsdom
/**
 * A finding the type's rules give is an amber tag at the place it is about (CC-B7); one the stored diagram already had
 * says so — "already in the stored diagram — reported, never blocks Save" (CC-B8, AC-19) — and a loose end's stub
 * names the node it hangs from, so a drag from it reconnects that node (AC-26).
 */
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import CanvasFindingMarks from '../CanvasFindingMarks.vue'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.innerHTML = '' })

const finding = (stored: boolean) => ({ code: 'W050', severity: 'warning' as const, subjects: ['p2'], stored,
  message: 'Step p2 is drawn 3 times' })

const mount = async (stored: boolean) => {
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasFindingMarks, {
    findings: [finding(stored)], looseEnds: ['p2'],
    places: [{ node: 'p2', kind: 'action', box: { x: 0, y: 0, width: 10, height: 10 } }],
    placed: () => ({ left: '0px', top: '0px' }),
  }) })
  app.mount(host)
  await nextTick()
  return host
}

describe('the findings marked on a structure canvas', () => {
  it('says a finding the stored diagram already had never blocks Save (AC-19)', async () => {
    const mark = (await mount(true)).querySelector<HTMLElement>('[data-testid="finding-mark-W050"]')

    expect(mark?.title).toBe('W050 · already in the stored diagram — reported, never blocks Save · '
      + 'Step p2 is drawn 3 times')
    expect(mark?.dataset.stored).toBe('true')
  })

  it('says a finding the session introduced by its code and sentence alone', async () => {
    const mark = (await mount(false)).querySelector<HTMLElement>('[data-testid="finding-mark-W050"]')

    expect(mark?.title).toBe('W050 · Step p2 is drawn 3 times')
  })

  it('names the node a loose end\'s stub hangs from (AC-26)', async () => {
    const stub = (await mount(false)).querySelector<HTMLElement>('[data-testid="loose-end"]')

    expect(stub?.dataset.looseEnd).toBe('p2')
  })
})
