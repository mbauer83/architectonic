// @vitest-environment jsdom
//
// A new element on the canvas is filed into a project, and the write that records it refuses one that names
// none. The project is read when the form opens; a Create pressed before that read answers waits for it and then
// goes ahead. Clicked sooner, the create once named no project and was refused while the canvas drew the element
// anyway; refusing the press outright instead dropped it without a word.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import CanvasElementForm from '../CanvasElementForm.vue'
import { modelServiceKey } from '../../keys'
import type { ModelService } from '../../../application/ModelService'
import type { PictureContext } from '../../../domain'
import type { CanvasCommand } from '../../../ports/diagramWriteBodies'
import type { GroupEntry, GroupList } from '../../../domain/schemas/groups'

const project = (slug: string): GroupEntry => ({
  slug, id: `GRP@1.${slug}`, name: slug, description: '', order: 0, archived: false, default: false,
  meta_ontology: '', type_filter: [], member_count: 0,
})
const CONTEXT = { diagram: { diagram_type: 'archimate-layered' }, entities: [] } as unknown as PictureContext

let app: App | null = null
let host: HTMLDivElement

/** The form opened on a type, with the projects read held until *answer* is called. */
const opened = () => {
  let answer: (list: GroupList) => void = () => undefined
  const groups = new Promise<GroupList>((resolve) => { answer = resolve })
  const applied: CanvasCommand[] = []
  const svc = {
    listGroups: () => Effect.promise(() => groups),
    getAuthoringGuidance: () => Effect.succeed({ entity_types: [] }),
    getEntitySchemata: () => Effect.succeed({ properties: [] }),
    allocateDiagramEntityId: () => Effect.succeed({ id: 'GOL@1.new.evaluation-goal' }),
  } as unknown as ModelService
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({
    render: () => h(CanvasElementForm, {
      context: CONTEXT, initialType: 'goal', onApply: (command: CanvasCommand) => applied.push(command),
    }),
  })
  app.provide(modelServiceKey, svc)
  app.mount(host)
  return { answer, applied }
}
const flush = async () => {
  for (let i = 0; i < 3; i += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}
const named = async (name: string) => {
  const input = host.querySelector<HTMLInputElement>('.cp-form input')!
  input.value = name
  input.dispatchEvent(new Event('input'))
  await flush()
}
const create = () => host.querySelector<HTMLButtonElement>('button[type="submit"]')!

afterEach(() => { app?.unmount(); app = null; host.remove() })

describe('a new element on the canvas names its project', () => {
  it('a Create pressed while the projects are still being read waits for them, then creates into one', async () => {
    const form = opened()
    await named('Evaluation Goal')

    host.querySelector('form')!.dispatchEvent(new Event('submit'))
    await flush()
    expect(form.applied).toEqual([])

    form.answer({ 'model-projects': [project('assurance'), project('platform')] })
    await flush()
    expect(form.applied).toEqual([expect.objectContaining({ op: 'model.element.create', group: 'assurance' })])
  })

  it('offers no Create before a name is given', () => {
    opened()
    expect(create().disabled).toBe(true)
  })

  it('creates into the project the read preselects once it has answered', async () => {
    const form = opened()
    await named('Evaluation Goal')
    form.answer({ 'model-projects': [project('assurance'), project('platform')] })
    await flush()

    expect(create().disabled).toBe(false)
    create().click()
    await flush()
    expect(form.applied).toEqual([expect.objectContaining({ op: 'model.element.create', group: 'assurance' })])
  })
})
