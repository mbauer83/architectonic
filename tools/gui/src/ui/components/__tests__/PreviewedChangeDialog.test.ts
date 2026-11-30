// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import PreviewedChangeDialog from '../administration/PreviewedChangeDialog.vue'

/** A change is asked with ?preview=true first, shown, and made only on confirmation; a refusal makes nothing. */

let app: App | null = null
let host: HTMLElement = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

const settle = async () => {
  for (let turn = 0; turn < 5; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })
const CHANGE = { kind: 'disable_account', account_id: 'usr_tom' } as const

const shown = async (answers: Response[], onDone: (made: number) => void = () => undefined) => {
  const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>()
  for (const answer of answers) fetched.mockResolvedValueOnce(answer)
  vi.stubGlobal('fetch', fetched)
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(PreviewedChangeDialog, {
      title: 'Disable Tom?', confirmLabel: 'Disable', changes: [CHANGE], nameOf: (id: string) => id, onDone,
    }),
  })
  app.mount(host)
  await settle()
  return fetched
}
const button = (label: string) => [...host.querySelectorAll('button')].find((candidate) => candidate.textContent?.trim() === label)

describe('a previewed change', () => {
  it('is previewed first, then made as one batch on confirmation', async () => {
    const done = vi.fn()
    const fetched = await shown([
      json(200, { made: 0, batch: null, created: {}, would_change: { digest: 'd', gained: [], gained_total: 0, lost: [
        { subject: 'usr_tom', repository: 'ENG', space: null, kind: 'entity', type: '', action: 'read' },
      ], lost_total: 1 } }),
      json(200, { made: 1, batch: 'bat_1', created: {}, would_change: null }),
    ], done)
    expect(fetched.mock.calls[0]?.[0]).toContain('preview=true')
    expect(host.querySelector('[data-testid="change-preview"]')?.textContent).toContain('usr_tom loses read Entities in ENG')

    button('Disable')?.click()
    await settle()

    expect(fetched.mock.calls[1]?.[0]).toContain('preview=false')
    expect(JSON.parse(fetched.mock.calls[1]?.[1]?.body as string)).toEqual({ changes: [CHANGE] })
    expect(done).toHaveBeenCalledWith(1, expect.objectContaining({ batch: 'bat_1', made: 1 }))
  })

  it('shows a refusal and offers nothing to confirm', async () => {
    await shown([json(409, {
      detail: { code: 'conflict', message: 'That would leave no active system administrator.', request_id: 'r' },
    })])

    expect(host.querySelector('[data-testid="change-refused"]')?.textContent).toContain('no active system administrator')
    expect(button('Disable')?.disabled).toBe(true)
  })
})
