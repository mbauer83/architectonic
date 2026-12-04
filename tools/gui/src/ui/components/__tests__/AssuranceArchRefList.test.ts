// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import AssuranceArchRefList from '../AssuranceArchRefList.vue'
import {
  parseRetargeted,
  referenceKey,
  refusalMessage,
  removalPath,
  retargetBody,
  retargetSummary,
} from '../AssuranceArchRefList.helpers'

/** A node's architecture references: each removed at its own address, and moved to another element after a preview. */

const NODE = 'CSN@1712870400.aaaa.111111'
const REPLACED = 'APP@1712870400.abc123'
const SURVIVOR = 'APP@1712870401.def456'
const BOUND = { arch_artifact_id: REPLACED, ref_type: 'binds-to' }

const retargeted = (over: Record<string, unknown> = {}) => ({
  from_arch_artifact_id: REPLACED,
  to_arch_artifact_id: SURVIVOR,
  dry_run: true,
  moved: [{ assurance_node_id: NODE, ref_type: 'binds-to', outcome: 'moved' }],
  moved_count: 1,
  visibility_limited: false,
  ...over,
})

describe('addressing and reading a reference change', () => {
  it('keys two references of one node apart by kind as well as by element', () => {
    expect(referenceKey(BOUND)).not.toBe(referenceKey({ ...BOUND, ref_type: 'evidences' }))
  })

  it('removes a reference at the collection, with the three values that name it', () => {
    const url = new URL(removalPath(NODE, { arch_artifact_id: 'GSN@1.x#nodes/G1', ref_type: 'binds-to' }), 'http://h')

    expect(url.pathname).toBe('/api/assurance/arch-refs')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      assurance_node_id: NODE, arch_artifact_id: 'GSN@1.x#nodes/G1', ref_type: 'binds-to',
    })
  })

  it('asks for a re-targeting by the two elements, trimmed, and says whether it is a preview', () => {
    expect(retargetBody(REPLACED, `  ${SURVIVOR} `, true)).toEqual({
      from_arch_artifact_id: REPLACED, to_arch_artifact_id: SURVIVOR, dry_run: true,
    })
  })

  it('counts a reference already held at the target apart from one that moves', () => {
    const outcome = parseRetargeted(retargeted({
      moved: [
        { assurance_node_id: NODE, ref_type: 'binds-to', outcome: 'moved' },
        { assurance_node_id: 'FMD@2', ref_type: 'binds-to', outcome: 'already-held' },
      ],
      moved_count: 2,
    }) as Parameters<typeof parseRetargeted>[0])

    expect(outcome).toMatchObject({ moved: 1, alreadyHeld: 1, applied: false, visibilityLimited: false })
    expect(retargetSummary(outcome)).toBe(
      `2 references would move to ${SURVIVOR}. 1 of them is already held there and would be removed here.`,
    )
  })

  it('says so where nothing the reader can change names the element', () => {
    const outcome = parseRetargeted(retargeted({ moved: [], moved_count: 0 }) as Parameters<typeof parseRetargeted>[0])

    expect(retargetSummary(outcome)).toBe('No reference you can change names this element.')
  })

  it('reads a refusal from the error envelope, and falls back to the status', () => {
    expect(refusalMessage(422, { detail: { code: 'validation_error', message: 'Not an element.' } })).toBe('Not an element.')
    expect(refusalMessage(423, {})).toBe('Store locked')
    expect(refusalMessage(404, null)).toBe('Reference not found')
    expect(refusalMessage(500, 'x')).toBe('HTTP 500')
  })
})

let app: App | null = null
let host = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove(); vi.unstubAllGlobals() })

const settle = async () => {
  for (let turn = 0; turn < 6; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}

interface Call { method: string; url: string; body: Record<string, unknown> | null }

const mount = async (answer: (call: Call) => Response) => {
  const calls: Call[] = []
  const changed = vi.fn()
  vi.stubGlobal('fetch', vi.fn((input: string, init?: RequestInit) => {
    const call: Call = {
      method: init?.method ?? 'GET',
      url: input,
      body: typeof init?.body === 'string' ? JSON.parse(init.body) as Record<string, unknown> : null,
    }
    calls.push(call)
    return Promise.resolve(answer(call))
  }))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { render: () => null } }],
  })
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(AssuranceArchRefList, { nodeId: NODE, refs: [BOUND], onChanged: changed }) })
  app.use(router)
  app.mount(host)
  await settle()
  return { calls, changed }
}

const button = (label: string) => {
  const found = [...host.querySelectorAll<HTMLButtonElement>('button')]
    .find((candidate) => candidate.textContent?.trim() === label)
  if (found === undefined) throw new Error(`no button "${label}"`)
  return found
}
const press = async (label: string) => { button(label).click(); await settle() }
const typeTarget = async (value: string) => {
  const input = host.querySelector<HTMLInputElement>('input[name="target"]')
  if (input === null) throw new Error('no target input')
  input.value = value
  input.dispatchEvent(new Event('input'))
  await nextTick()
}

describe('the architecture references of an assurance node', () => {
  it('shows each reference with the kind the store holds it under', async () => {
    await mount(() => new Response(null, { status: 204 }))

    expect(host.querySelector('.ref-id')?.textContent).toBe(REPLACED)
    expect(host.querySelector('.ref-rel')?.textContent).toBe('binds-to')
  })

  it('removes a reference at its address and tells the parent to read the node again', async () => {
    const { calls, changed } = await mount(() => new Response(null, { status: 204 }))

    await press('×')

    expect(calls).toHaveLength(1)
    expect(calls[0]?.method).toBe('DELETE')
    expect(calls[0]?.url).toContain(removalPath(NODE, BOUND))
    expect(changed).toHaveBeenCalledTimes(1)
  })

  it('shows why a removal was refused and reports no change', async () => {
    const { changed } = await mount(() => Response.json(
      { detail: { code: 'not_found', message: 'No such reference.' } }, { status: 404 },
    ))

    await press('×')

    expect(host.querySelector('[role="alert"]')?.textContent).toContain('No such reference.')
    expect(changed).not.toHaveBeenCalled()
  })

  it('previews a re-targeting before anything moves, and moves only once that is confirmed', async () => {
    const { calls, changed } = await mount((call) => Response.json(retargeted({ dry_run: call.body?.['dry_run'] })))

    await press('Re-target…')
    expect(button('Preview').disabled).toBe(true)
    await typeTarget(SURVIVOR)
    await press('Preview')

    expect(calls.map((call) => call.body)).toEqual([retargetBody(REPLACED, SURVIVOR, true)])
    expect(host.querySelector('.ref-move-preview')?.textContent).toContain(`1 reference would move to ${SURVIVOR}.`)
    expect(changed).not.toHaveBeenCalled()

    await press('Move references')

    expect(calls.map((call) => call.body?.['dry_run'])).toEqual([true, false])
    expect(host.querySelector('[role="status"]')?.textContent).toContain(`1 reference moved to ${SURVIVOR}.`)
    expect(host.querySelector('form')).toBeNull()
    expect(changed).toHaveBeenCalledTimes(1)
  })

  it('asks for a new preview when the target is changed after one', async () => {
    await mount(() => Response.json(retargeted()))
    await press('Re-target…')
    await typeTarget(SURVIVOR)
    await press('Preview')

    await typeTarget('APP@1712870402.other0')

    expect(host.querySelector('.ref-move-preview')).toBeNull()
    expect(button('Preview')).toBeDefined()
  })

  it('says a reference above the reader’s clearance stays, without counting it', async () => {
    await mount(() => Response.json(retargeted({ visibility_limited: true })))
    await press('Re-target…')
    await typeTarget(SURVIVOR)
    await press('Preview')

    expect(host.querySelector('.ref-move-preview')?.textContent)
      .toContain('A reference on a record above your clearance stays where it is.')
  })

  it('shows the refusal of a target that is not an element and offers no move', async () => {
    const { changed } = await mount(() => Response.json(
      { detail: { code: 'validation_error', message: 'APP@x is not an element of the architecture model.' } },
      { status: 422 },
    ))
    await press('Re-target…')
    await typeTarget('APP@x')
    await press('Preview')

    expect(host.querySelector('[role="alert"]')?.textContent).toContain('is not an element')
    expect(() => button('Move references')).toThrow()
    expect(changed).not.toHaveBeenCalled()
  })
})
