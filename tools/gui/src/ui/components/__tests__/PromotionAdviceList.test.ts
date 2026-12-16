// @vitest-environment jsdom
//
// The promotion dry run shows the open advice on what it would carry, apart from what blocks it, as an element's
// page shows its own: one line per kind, opening to its items in words, each naming the element it is about.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import PromotionAdviceList from '../PromotionAdviceList.vue'
import type { AdviceFinding, AdviceKindReading } from '../../../domain/schemas/entities'

const RouterLinkStub = defineComponent({
  props: { to: { type: Object, required: true } },
  setup: (_props, { slots }) => () => h('a', { class: 'link' }, slots.default?.()),
})

let app: App | null = null
let host: HTMLDivElement

const mount = async (advice: readonly AdviceFinding[], kinds: readonly AdviceKindReading[]): Promise<HTMLDivElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(PromotionAdviceList, { advice, kinds }) })
  app.component('RouterLink', RouterLinkStub)
  app.mount(host)
  await nextTick()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove() })

const derived = (source: string, target: string): AdviceFinding => ({
  severity: 'advice', code: 'A127',
  message: `serving from '${source}' to '${target}' is a derived relationship: it stands for …`,
  details: {
    artifact_id: `APP@1.a.${source}`, name: source, status: 'active', parts: [`APP@2.b.${target}`],
    relationship: {
      connection_type: 'archimate-serving', other_end: { artifact_id: `APP@2.b.${target}`, name: target },
      held: false, routes: [[
        { connection_type: 'archimate-realization', reaches: 'application-service', forward: true },
        { connection_type: 'archimate-serving', reaches: 'application-component', forward: true },
      ]],
    },
  },
})

const KINDS: AdviceKindReading[] = [
  { code: 'A127', count: 2, title: 'Derived relationship', summary: '2 relationships stand for chains of direct ones' },
]

describe('advice in the promotion dry run', () => {
  it('shows one line per kind, not the items, and says it does not block', async () => {
    const root = await mount([derived('Billing', 'Ledger'), derived('Intake', 'Archive')], KINDS)

    const box = root.querySelector('[data-testid="promotion-advice"]')
    expect(box?.textContent).toContain('do not block the promotion')
    expect([...root.querySelectorAll('[data-testid="advice-kind"]')].map((kind) => kind.textContent?.trim()))
      .toEqual(['▸ 2 relationships stand for chains of direct ones'])
    expect(root.querySelectorAll('[data-testid="advice-item"]')).toHaveLength(0)
    expect(box?.textContent).not.toContain('derived relationship: it stands for')
  })

  it('opens a kind to its items in words, each naming the element it is about, linked', async () => {
    const root = await mount([derived('Billing', 'Ledger'), derived('Intake', 'Archive')], KINDS)

    root.querySelector<HTMLButtonElement>('.kind-summary')?.click()
    await nextTick()

    const items = [...root.querySelectorAll('[data-testid="advice-item"]')]
    expect(items.map((item) => item.querySelector('.link')?.textContent?.trim())).toEqual(['Billing', 'Intake'])
    expect(items[0]?.textContent).toContain('serving → Ledger')
    expect(items[0]?.textContent).toContain('stands for realization → application service, serving → Ledger')
    expect(items[0]?.textContent).not.toContain('archimate-')
  })

  it('is absent when there is no advice', async () => {
    const root = await mount([], [])

    expect(root.querySelector('[data-testid="promotion-advice"]')).toBeNull()
  })
})
