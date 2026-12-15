// @vitest-environment jsdom
//
// The list Save shows before it writes, and the button that confirms it (owner 2026-12-15: "Confirm and save"
// appeared as an unstyled native button). It is the application's button for an act, and says when it is saving.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, type App } from 'vue'
import DiagramChangeList from '../DiagramChangeList.vue'

let app: App | null = null
let host: HTMLDivElement

const confirmButton = (saving: boolean): HTMLButtonElement | null => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(DiagramChangeList, { changes: [], confirming: true, saving }) })
  app.mount(host)
  return host.querySelector('button')
}

afterEach(() => { app?.unmount(); app = null; host.remove() })

describe('the confirmation of a diagram save', () => {
  it('is the application\'s main button', () => {
    const button = confirmButton(false)
    expect(button?.className).toContain('btn--primary')
    expect(button?.textContent?.trim()).toBe('Confirm and save')
  })

  it('says it is saving while the save is under way', () => {
    const button = confirmButton(true)
    expect(button?.disabled).toBe(true)
    expect(button?.textContent).toContain('Saving…')
  })
})
