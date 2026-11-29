// @vitest-environment jsdom
//
// A question a canvas asks in a popup: its safe answer holds the focus once it is drawn, and Escape gives that answer
// without reaching the canvas behind it — one rule for the counted deletion, the choice and the refusal.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref, type App } from 'vue'
import { useSafeAnswer } from '../useSafeAnswer'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.innerHTML = '' })

const ask = async (answer: () => void) => {
  const Question = defineComponent(() => {
    const safe = ref<HTMLButtonElement | null>(null)
    const key = useSafeAnswer(() => safe.value, answer)
    return () => h('div', { onKeydown: key }, [h('button', { id: 'go' }, 'Delete'),
      h('button', { id: 'safe', ref: safe }, 'Cancel')])
  })
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp(Question)
  app.mount(host)
  await nextTick()
  await nextTick()
  return host
}

describe('the safe answer to a canvas question', () => {
  it('holds the focus once the question is drawn', async () => {
    await ask(() => undefined)

    expect(document.activeElement?.id).toBe('safe')
  })

  it('is given by Escape, which goes no further', async () => {
    const answer = vi.fn()
    const behind = vi.fn()
    const host = await ask(answer)
    host.addEventListener('keydown', behind)

    host.querySelector('#go')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    host.querySelector('#go')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))

    expect(answer).toHaveBeenCalledTimes(1)
    expect(behind).toHaveBeenCalledTimes(1)
  })
})
