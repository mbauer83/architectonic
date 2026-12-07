// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import AssuranceDanglingReferences from '../AssuranceDanglingReferences.vue'
import { danglingSummary, holdersOf } from '../AssuranceDanglingReferences.helpers'

/**
 * The references whose architecture element is gone, from the verification, offered beside the node list
 * with the node page's own remove and re-target controls.
 */

const gone = (node: string, element: string, kind = 'binds-to') => ({
  assurance_node_id: node, arch_artifact_id: element, ref_type: kind, resolved_at: null,
})
const report = (dangling: ReturnType<typeof gone>[]) => ({
  architecture_references: {
    store: 'unlocked', checked: 9, dangling: dangling.length, dangling_refs: dangling, proxied: 0, proxied_refs: [],
  },
})

describe('grouping the dangling references', () => {
  it('holds each node\'s references together, nodes in report order', () => {
    const holders = holdersOf([gone('HAZ@1', 'APP@a'), gone('CSN@2', 'APP@a'), gone('HAZ@1', 'APP@b', 'analyses')])

    expect(holders.map((holder) => [holder.nodeId, holder.refs.length])).toEqual([['HAZ@1', 2], ['CSN@2', 1]])
    expect(danglingSummary(holders)).toBe(
      '3 references on 2 nodes name an architecture element that no longer exists.',
    )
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

const mount = async (answers: Response[]) => {
  const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>()
  for (const answer of answers) fetched.mockResolvedValueOnce(answer)
  vi.stubGlobal('fetch', fetched)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:rest(.*)*', component: { render: () => null } }] })
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(AssuranceDanglingReferences) })
  app.use(router)
  app.mount(host)
  await settle()
  return fetched
}

describe('the dangling references beside the node list', () => {
  it('lists each holding node with its references and their controls', async () => {
    const fetched = await mount([Response.json(report([gone('HAZ@1', 'APP@gone')]))])

    expect(String(fetched.mock.calls[0]?.[0])).toContain('/api/assurance/verify')
    expect(host.querySelector('summary')?.textContent).toContain('1 reference on 1 node')
    expect(host.querySelector('.dangling__node')?.textContent?.trim()).toBe('HAZ@1')
    expect(host.querySelector('.ref-id')?.textContent).toBe('APP@gone')
    expect([...host.querySelectorAll('button')].map((b) => b.textContent?.trim())).toContain('Re-target…')
  })

  it('reads the report again once a reference is removed', async () => {
    const fetched = await mount([
      Response.json(report([gone('HAZ@1', 'APP@gone')])),
      new Response(null, { status: 204 }),
      Response.json(report([])),
    ])

    host.querySelector<HTMLButtonElement>('.ref-remove-btn')?.click()
    await settle()

    expect(fetched).toHaveBeenCalledTimes(3)
    expect(host.querySelector('.dangling')).toBeNull()
  })

  it('says nothing when nothing dangles or no model is loaded', async () => {
    await mount([Response.json({ architecture_references: null })])

    expect(host.querySelector('.dangling')).toBeNull()
  })
})
