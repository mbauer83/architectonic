// @vitest-environment jsdom
//
// The application's button for an act, and its one busy state: disabled, marked busy, and saying what is under way
// in place of its label. Owner walk 3: a take-back ran for 16 seconds behind a button that looked unpressed.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import ActionButton from '../ActionButton.vue'
import { answered } from '../../composables/__tests__/permissionFixtures'

let app: App | null = null
let host: HTMLDivElement

const mounted = (props: Record<string, unknown>): HTMLButtonElement => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(ActionButton, props, () => 'Take back') })
  app.mount(host)
  return host.querySelector('button')!
}

afterEach(() => { app?.unmount(); app = null; host.remove() })

describe('an action button', () => {
  it('wears the shared face and says its act', () => {
    const button = mounted({ variant: 'primary', 'data-testid': 'act' })

    expect(button.className).toContain('btn')
    expect(button.className).toContain('btn--primary')
    expect(button.textContent).toBe('Take back')
    expect(button.disabled).toBe(false)
    expect(button.getAttribute('aria-busy')).toBeNull()
    expect(button.dataset.testid).toBe('act')
  })

  it('is disabled while busy and says what is under way instead', () => {
    const button = mounted({ busy: true, busyLabel: 'Taking back…' })

    expect(button.disabled).toBe(true)
    expect(button.getAttribute('aria-busy')).toBe('true')
    // The label is the button's content, so it names the button, and it is announced as it appears.
    expect(button.querySelector('[aria-live="polite"]')?.textContent).toBe('Taking back…')
    expect(button.textContent).toBe('Taking back…')
    expect(button.querySelector('.btn__spinner')).not.toBeNull()
  })

  it('says it is working when the caller names nothing', () => {
    expect(mounted({ busy: true }).textContent).toBe('Working…')
  })

  it('is disabled for the caller\'s reason without claiming to be busy', () => {
    const button = mounted({ disabled: true })

    expect(button.disabled).toBe(true)
    expect(button.getAttribute('aria-busy')).toBeNull()
  })
})

describe('an action button that writes', () => {
  const asked = async (refused: readonly string[], props: Record<string, unknown> = {}) => {
    host = document.createElement('div')
    document.body.appendChild(host)
    app = answered(createApp({
      render: () => h(ActionButton, { operation: 'candidates_apply_candidate', title: 'Apply it', ...props }, () => 'Apply'),
    }), refused)
    app.mount(host)
    await nextTick()
    return host.querySelector('button')!
  }

  it('is offered, with its own title, where its operation is allowed', async () => {
    const button = await asked([])
    expect(button.disabled).toBe(false)
    expect(button.title).toBe('Apply it')
  })

  it('is disabled with the reason as its title where its operation is refused', async () => {
    const button = await asked(['candidates_apply_candidate'])
    expect(button.disabled).toBe(true)
    expect(button.title).toBe('Not permitted for your role')
    expect(button.getAttribute('aria-busy')).toBeNull()
  })

  it('submits its form where the caller says so', async () => {
    expect((await asked([], { type: 'submit' })).type).toBe('submit')
  })
})
