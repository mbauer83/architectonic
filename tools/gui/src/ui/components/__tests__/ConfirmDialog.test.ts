// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, ref, type App } from 'vue'
import ConfirmDialog from '../ConfirmDialog.vue'

/** A destructive act asks first: Cancel has the focus, Escape cancels, and the focus goes back. */

let app: App | null = null
let host: HTMLElement = document.createElement('div')

afterEach(() => { app?.unmount(); app = null; host.remove() })

const shown = async (onCancel: () => void, onConfirm: () => void) => {
  const opener = document.createElement('button')
  document.body.appendChild(opener)
  opener.focus()
  const open = ref(true)
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => (open.value
      ? h(ConfirmDialog, {
        title: 'Revoke it?', confirmLabel: 'Revoke', destructive: true,
        onCancel: () => { onCancel(); open.value = false }, onConfirm,
      }, () => h('p', 'It stops working.'))
      : null),
  })
  app.mount(host)
  await nextTick()
  await nextTick()
  return opener
}

describe('the confirm dialog', () => {
  it('focuses Cancel, cancels on Escape and gives the focus back to what opened it', async () => {
    const cancelled = vi.fn()
    const opener = await shown(cancelled, () => undefined)
    expect(document.activeElement?.textContent?.trim()).toBe('Cancel')

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await nextTick()

    expect(cancelled).toHaveBeenCalledOnce()
    expect(document.activeElement).toBe(opener)
    opener.remove()
  })

  it('confirms on its named button', async () => {
    const confirmed = vi.fn()
    const opener = await shown(() => undefined, confirmed)

    ;[...host.querySelectorAll('button')].find((button) => button.textContent?.trim() === 'Revoke')?.click()

    expect(confirmed).toHaveBeenCalledOnce()
    opener.remove()
  })
})
