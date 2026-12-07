// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AttributeLink } from '../../../domain/schemas/entities'
import AttributeLinksCard from '../AttributeLinksCard.vue'
import { attributeLinkTarget } from '../attributeLinkTarget'
import { documentDetailRoute, entityDetailRoute } from '../../router/artifactRoutes'

/** An address an attribute holds is drawn in the state the server resolved: into the product, out, or nowhere. */

const INTERNAL: AttributeLink = {
  attribute: 'Decision', text: '../docs/adr/ADR@1.a.choose.md', state: 'internal',
  artifact_id: 'ADR@1.a.choose', kind: 'document',
}
const EXTERNAL: AttributeLink = {
  attribute: 'Source Paths', text: 'src/a.py#L3-L9', state: 'external',
  href: 'https://github.com/acme/shop/blob/HEAD/src/a.py#L3-L9',
}
const UNRESOLVABLE: AttributeLink = {
  attribute: 'Source Paths', text: 'src/*.py', state: 'unresolvable', reason: 'it is not a cited path: a glob',
}

describe('where an attribute address leads', () => {
  it('routes an internal address through the product page for its kind', () => {
    expect(attributeLinkTarget(INTERNAL)).toEqual({ state: 'internal', to: documentDetailRoute('ADR@1.a.choose') })
    expect(attributeLinkTarget({ ...INTERNAL, kind: 'entity', artifact_id: 'APP@1.b.shop' }))
      .toEqual({ state: 'internal', to: entityDetailRoute('APP@1.b.shop') })
  })

  it('keeps an external address as the page the server named', () => {
    expect(attributeLinkTarget(EXTERNAL)).toEqual({ state: 'external', href: EXTERNAL.href })
  })

  it('treats a state without what it needs as leading nowhere, never as a link', () => {
    expect(attributeLinkTarget({ attribute: 'X', text: 'y', state: 'external' }).state).toBe('unresolvable')
    expect(attributeLinkTarget(UNRESOLVABLE)).toEqual({ state: 'unresolvable', reason: UNRESOLVABLE.reason })
  })
})

let app: App | null = null
const host = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove() })

const mount = async (links: readonly AttributeLink[]) => {
  document.body.appendChild(host)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: { render: () => null } }] })
  app = createApp({ render: () => h(AttributeLinksCard, { links }) })
  app.use(router)
  app.mount(host)
  await router.isReady()
  await nextTick()
}

describe('the addresses card', () => {
  it('draws each state differently', async () => {
    await mount([INTERNAL, EXTERNAL, UNRESOLVABLE])

    const internal = host.querySelector('[data-link-state="internal"]')
    expect(internal?.getAttribute('href')).toBe(documentDetailRoute('ADR@1.a.choose'))

    const external = host.querySelector('[data-link-state="external"]')
    expect(external?.getAttribute('href')).toBe(EXTERNAL.href)
    expect(external?.getAttribute('target')).toBe('_blank')
    expect(external?.getAttribute('rel')).toContain('noopener')
    expect(external?.textContent).toContain('opens outside the application')

    const unresolvable = host.querySelector('[data-link-state="unresolvable"]')
    expect(unresolvable?.tagName).toBe('SPAN')
    expect(unresolvable?.querySelector('a')).toBeNull()
    expect(unresolvable?.textContent).toContain('it is not a cited path: a glob')
  })

  it('names the attribute each address is held by', async () => {
    await mount([EXTERNAL])

    expect(host.querySelector('.attribute-links__attribute')?.textContent).toBe('Source Paths')
  })
})
