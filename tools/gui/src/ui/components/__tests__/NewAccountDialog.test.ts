// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import NewAccountDialog from '../administration/NewAccountDialog.vue'

let app: App | null = null
const host = document.createElement('div')

afterEach(() => {
  app?.unmount()
  app = null
  host.remove()
  vi.unstubAllGlobals()
})

const enter = (selector: string, value: string): void => {
  const input = host.querySelector<HTMLInputElement>(selector)
  if (input === null) throw new Error(`Missing account input: ${selector}`)
  input.value = value
  input.dispatchEvent(new Event('input'))
}

it.each([
  ['  Ada Reader  ', 'Ada Reader'],
  ['', 'ada@example.test'],
])('uses the account ref to name the previewed account for name %j', async (name, expectedName) => {
  const cell = { repository: 'ENG', space: null, kind: 'entity', type: '', action: 'read' }
  const fetched = vi.fn().mockResolvedValue(new Response(JSON.stringify({
    made: 0, batch: null, created: { account: 'usr_preview', other: 'usr_unknown' },
    would_change: {
      digest: 'd', gained: [{ ...cell, subject: 'usr_preview' }], gained_total: 1,
      lost: [{ ...cell, subject: 'usr_unknown' }, { ...cell, subject: 'usr_known' }], lost_total: 2,
    },
  }), { status: 200 }))
  vi.stubGlobal('fetch', fetched)
  document.body.appendChild(host)
  app = createApp({
    render: () => h(NewAccountDialog, {
      roles: [], places: [], groups: [], initialPasswordAllowed: false,
      nameOf: (id: string) => id === 'usr_known' ? 'Existing account' : id,
    }),
  })
  app.mount(host)

  enter('input[maxlength="200"]', name)
  enter('input[type="email"]', 'ada@example.test')
  await nextTick()
  host.querySelector('form')?.dispatchEvent(new Event('submit', { cancelable: true }))

  await vi.waitFor(() => {
    const preview = host.querySelector('[data-testid="change-preview"]')?.textContent
    expect(preview).toContain(`${expectedName} gains read Entities in ENG`)
    expect(preview).toContain('usr_unknown loses read Entities in ENG')
    expect(preview).toContain('Existing account loses read Entities in ENG')
  })
})
