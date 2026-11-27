// @vitest-environment jsdom
//
// SQ-12 / CC-B7: what the type's rules say about the selected part — a reply that answers no earlier call, A450 — is
// one line in the Properties panel, with its code and severity; never a dialog, and only for the part selected. An
// error is the edit bar's to report (it blocks Save), not an advice line here.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import type { DiagramPartFinding } from '../../../domain/schemas/diagramParts'
import CanvasPropertiesPanel from '../CanvasPropertiesPanel.vue'

let app: App | null = null
let host: HTMLDivElement

const finding = (code: string, severity: DiagramPartFinding['severity'], subject: string): DiagramPartFinding =>
  ({ code, severity, subjects: [subject], message: `${code} on ${subject}`, stored: false })

const mount = async (findings: readonly DiagramPartFinding[]) => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasPropertiesPanel, { sheet: { heading: 'back', kind: 'message', fields: [] },
    count: 1, node: 'm3', findings }) })
  app.mount(host)
  await nextTick()
}

afterEach(() => { app?.unmount(); app = null; host.remove(); window.localStorage.clear() })

describe('the Properties panel’s advice line', () => {
  it('says once what the rules advise about the selected part, with its code, and opens no dialog', async () => {
    await mount([finding('A450', 'advice', 'm3'), finding('A450', 'advice', 'm1'), finding('E120', 'error', 'm3')])

    const lines = [...host.querySelectorAll('[data-testid="canvas-properties-advice"]')]
    expect(lines.map((line) => line.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['ⓘ A450 on m3 A450 · advice'])
    expect(host.querySelector('[role="dialog"]')).toBeNull()
  })
})
