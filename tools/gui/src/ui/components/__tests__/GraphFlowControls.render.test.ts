// @vitest-environment jsdom
//
// What a graph explorer offers of a reading: the flow toggle always, the reach only while the flow is
// on — the flow is all a graph shows of a reach, so the control is not offered where it changes nothing.

import { describe, expect, it } from 'vitest'
import { createApp, h } from 'vue'
import GraphFlowControls from '../GraphFlowControls.vue'
import type { Reach } from '../../../domain/diagramReading'

const mount = (over: { flowOn?: boolean; reducedMotion?: boolean } = {}) => {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const events: [string, unknown][] = []
  createApp({
    render: () => h(GraphFlowControls, {
      reach: { incoming: 1, outgoing: 1 }, flowOn: false, reducedMotion: false, ...over,
      'onUpdate:reach': (reach: Reach) => { events.push(['reach', reach]) },
      onToggleFlow: () => { events.push(['flow', undefined]) },
    }),
  }).mount(host)
  const flow = host.querySelector<HTMLElement>('[data-testid="reader-flow"]') as HTMLElement
  return { host, events, flow }
}

describe('a graph explorer\'s reading controls', () => {
  it('offer the flow toggle alone while the flow is off', () => {
    const { host, events, flow } = mount()
    expect(flow.getAttribute('aria-pressed')).toBe('false')
    expect(host.querySelectorAll('[data-reach]')).toHaveLength(0)
    flow.click()
    expect(events).toEqual([['flow', undefined]])
  })

  it('offer the reach with the flow on, and report a new one', () => {
    const { host, events, flow } = mount({ flowOn: true })
    expect(flow.getAttribute('aria-pressed')).toBe('true')
    expect([...host.querySelectorAll('[role="group"]')].map((group) => group.getAttribute('aria-label')))
      .toEqual(['Incoming reach', 'Outgoing reach'])
    host.querySelector<HTMLElement>('[data-reach="outgoing:all"]')?.click()
    expect(events).toEqual([['reach', { incoming: 1, outgoing: 'all' }]])
  })

  it('say why the toggle is unavailable under reduced motion', () => {
    const { host, flow } = mount({ reducedMotion: true })
    expect(flow.getAttribute('aria-disabled')).toBe('true')
    expect(flow.textContent?.trim()).toBe('Flow off')
    expect(host.textContent).toContain('Reduced motion')
  })

  it('reflects the active still emphasis when flow is on under reduced motion', () => {
    const { host, flow } = mount({ flowOn: true, reducedMotion: true })
    expect(flow.getAttribute('aria-pressed')).toBe('true')
    expect(flow.textContent?.trim()).toBe('Flow on (still)')
    expect(host.textContent).toContain('still emphasis')
    expect(host.querySelectorAll('[data-reach]').length).toBeGreaterThan(0)
  })
})
