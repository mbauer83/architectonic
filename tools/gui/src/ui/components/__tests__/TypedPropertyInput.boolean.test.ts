// @vitest-environment jsdom
//
// A boolean typed input reads "true"/"false" beside its checkbox where nothing names it; given the field's label
// (a canvas's Properties panel, coordinator decision on part 2's question 4), the checkbox carries that label
// instead, so "activate Model Verifier" is what is ticked, not "true".

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import TypedPropertyInput from '../TypedPropertyInput.vue'

let app: App | null = null
let host: HTMLDivElement
const values: string[] = []

const mount = async (props: Record<string, unknown>) => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(TypedPropertyInput, { modelValue: 'false', descriptor: { type: 'boolean' },
    ...props, 'onUpdate:modelValue': (value: string) => values.push(value) }) })
  app.mount(host)
  await nextTick()
  return host.querySelector('input[type="checkbox"]') as HTMLInputElement
}

afterEach(() => { app?.unmount(); app = null; host.remove(); values.length = 0 })

describe('a boolean typed input', () => {
  it('reads its value beside the checkbox where nothing names it', async () => {
    await mount({ modelValue: 'true' })
    expect(host.querySelector('label')?.textContent?.trim()).toBe('true')
  })

  it('carries the field’s label on the checkbox where it is given one, and still answers true/false', async () => {
    const box = await mount({ label: 'activate Model Verifier' })
    const label = host.querySelector('label')
    expect(label?.textContent?.trim()).toBe('activate Model Verifier')
    expect(label?.contains(box)).toBe(true)
    expect(host.textContent).not.toContain('false')

    box.checked = true
    box.dispatchEvent(new Event('change'))
    expect(values).toEqual(['true'])
  })
})
