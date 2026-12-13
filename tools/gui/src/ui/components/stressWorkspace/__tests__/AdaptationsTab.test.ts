// @vitest-environment jsdom
/**
 * *Stack on …* writes a candidate whose parent is the candidate it names. Until both the analysis (which names
 * its naive architecture) and the candidate list (which names that candidate) are read, there is nothing to
 * stack on: a click then posted a candidate with no parent, and the server refused it.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { computed, createApp, h, nextTick, ref, shallowRef, type App } from 'vue'
import { ALLOWED } from '../../../../domain/permissions'
import { modelServiceKey, permissionsKey } from '../../../keys'
import type { CandidateSummary } from '../../../../domain/schemas/candidates'
import type { Candidates } from '../../../composables/useCandidates'
import type { StressAnalysis } from '../../../composables/useStressAnalysis'
import type { ModelService } from '../../../../application/ModelService'
import AdaptationsTab from '../AdaptationsTab.vue'

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.replaceChildren() })

const NAIVE: CandidateSummary = {
  id: 'CAND@1.naive', name: 'Naive architecture', description: '', state: 'draft', parent: null, scope: [],
  diagram: null, operations: 0, outside_reach: 0,
}

/** The tab over an analysis naming *naiveId* and a candidate list holding *listed*, both changeable after mounting. */
const render = async (naiveId: string, listed: readonly CandidateSummary[]) => {
  const naive = ref(naiveId)
  const all = shallowRef(listed)
  const stackOn = vi.fn(() => Promise.resolve(null))
  const candidates = {
    all, selected: ref<string | null>(null), inStack: computed(() => all.value), stackOn,
    select: () => Promise.resolve(), load: () => Promise.resolve(),
  } as unknown as Candidates
  const analysis = {
    naiveId: naive, adaptations: ref([]), stressors: ref([]), endStates: ref([]), nameOf: (id: string) => id,
    edit: () => Promise.resolve([]),
  } as unknown as StressAnalysis
  const host = document.createElement('div')
  document.body.append(host)
  app = createApp({ render: () => h(AdaptationsTab, { analysis, candidates }) })
  app.provide(permissionsKey, computed(() => () => ALLOWED))
  app.provide(modelServiceKey, {} as ModelService)
  app.mount(host)
  await nextTick()
  const open = host.querySelector<HTMLButtonElement>('[data-testid="new-candidate"]')!
  return { host, open, naive, all, stackOn }
}

/** The form opened past a disabled *open*, to reach the submit button's own guard and the write's behind it. */
const openForm = async (host: HTMLElement, open: HTMLButtonElement) => {
  open.disabled = false
  open.click()
  await nextTick()
  host.querySelector<HTMLInputElement>('.new-form input')!.value = 'Rule set'
  host.querySelector<HTMLInputElement>('.new-form input')!.dispatchEvent(new Event('input'))
  return host.querySelector<HTMLButtonElement>('.new-form button[type="submit"]')!
}

describe('AdaptationsTab', () => {
  it('offers nothing to stack on before the candidate list is read', async () => {
    const { host, open, stackOn } = await render(NAIVE.id, [])
    expect(open.disabled).toBe(true)
    const submit = await openForm(host, open)
    expect(submit.disabled).toBe(true)
    host.querySelector('form')!.dispatchEvent(new Event('submit'))
    await nextTick()
    expect(stackOn).not.toHaveBeenCalled()
  })

  it('offers nothing to stack on before the analysis names its naive architecture', async () => {
    const { host, open, stackOn } = await render('', [NAIVE])
    expect(open.disabled).toBe(true)
    const submit = await openForm(host, open)
    expect(submit.disabled).toBe(true)
    host.querySelector('form')!.dispatchEvent(new Event('submit'))
    await nextTick()
    expect(stackOn).not.toHaveBeenCalled()
  })

  it('names the candidate it stacks on and stacks on it once both are read', async () => {
    const { host, open, naive, all, stackOn } = await render('', [])
    naive.value = NAIVE.id
    all.value = [NAIVE]
    await nextTick()
    expect(open.disabled).toBe(false)
    expect(open.textContent).toContain('New candidate on top of Naive architecture')
    const submit = await openForm(host, open)
    expect(submit.disabled).toBe(false)
    expect(submit.textContent?.trim()).toBe('Stack on Naive architecture')
    submit.click()
    await nextTick()
    expect(stackOn).toHaveBeenCalledWith(NAIVE.id, 'Rule set', '')
  })
})
