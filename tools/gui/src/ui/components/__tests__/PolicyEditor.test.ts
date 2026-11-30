// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, ref, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import PolicyEditor from '../policies/PolicyEditor.vue'

/** Activation follows a preview; when what it changes moved since, the text stays and a new preview is asked for. */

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
const PREVIEW = { digest: 'abc123', gained: [], gained_total: 0, lost: [], lost_total: 0, problems: [] }

const shown = async (answers: Response[]) => {
  const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>()
  for (const answer of answers) fetched.mockResolvedValueOnce(answer)
  vi.stubGlobal('fetch', fetched)
  const text = ref('permit(principal, action, resource);')
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: { render: () => null } }] })
  await router.push('/')
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(PolicyEditor, { modelValue: text.value, 'onUpdate:modelValue': (next: string) => { text.value = next }, nameOf: (id: string) => id }),
  })
  app.use(router)
  app.mount(host)
  await settle()
  return { fetched, text }
}
const button = (label: string) => [...document.querySelectorAll('button')].find((candidate) => candidate.textContent?.trim().startsWith(label))

describe('the policy editor', () => {
  it('activates what it previewed, by the preview digest', async () => {
    const { fetched } = await shown([json(200, PREVIEW), json(200, {
      activation_id: 'a', activated_at: 1, activated_by: 'u', engine_version: '4', policies: '', roles: [],
      awaiting_reactivation: [],
    })])
    button('Preview changes')?.click()
    await settle()
    button('Activate…')?.click()
    await settle()
    button('Activate: 0 gained, 0 lost')?.click()
    await settle()

    expect(JSON.parse(fetched.mock.calls[1]?.[1]?.body as string)).toMatchObject({ expected_digest: 'abc123' })
    expect(host.querySelector('[data-testid="policy-activated"]')).not.toBeNull()
  })

  it('keeps the text and asks for a new preview when the server refuses a stale one (409)', async () => {
    const { text } = await shown([json(200, PREVIEW), json(409, {
      detail: { code: 'conflict', message: 'What the set changes moved.', request_id: 'r' },
    })])
    button('Preview changes')?.click()
    await settle()
    button('Activate…')?.click()
    await settle()
    button('Activate: 0 gained, 0 lost')?.click()
    await settle()

    expect(host.querySelector('[data-testid="policy-stale"]')).not.toBeNull()
    expect(button('Preview again')).toBeDefined()
    expect(button('Activate…')).toBeUndefined()
    expect(text.value).toBe('permit(principal, action, resource);')
  })
})
