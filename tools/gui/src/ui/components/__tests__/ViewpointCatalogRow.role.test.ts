// @vitest-environment jsdom
/**
 * A diagram-scope viewpoint is marked in the catalogue, so a reader does not take its population for an
 * answer; a question carries no mark.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import ViewpointCatalogRow from '../ViewpointCatalogRow.vue'
import { viewpointEnvelope } from '../../__tests__/viewpointFixtures'
import type { ViewpointDefinitionEnvelope } from '../../../domain'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.innerHTML = '' })

const mark = async (definition: ViewpointDefinitionEnvelope) => {
  const host = document.createElement('table')
  const body = document.createElement('tbody')
  host.appendChild(body)
  document.body.appendChild(host)
  app = createApp({ render: () => h(ViewpointCatalogRow, { def: definition, pinned: false, scopeExpanded: false }) })
  app.mount(body)
  await nextTick()
  return body.querySelector('[data-testid="diagram-scope-mark"]')
}

describe('a viewpoint row', () => {
  it('marks a diagram scope', async () => {
    const found = await mark(viewpointEnvelope({ slug: 'layered', role: 'diagram-scope' }))
    expect(found?.textContent?.trim()).toBe('diagram scope')
  })

  it('leaves a question unmarked', async () => {
    expect(await mark(viewpointEnvelope({ slug: 'data-access', role: 'question' }))).toBeNull()
  })
})
