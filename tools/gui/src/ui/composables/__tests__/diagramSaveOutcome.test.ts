// How a save ends, and what it leaves the session counting.
//
// A layout save of a small diagram took seconds and said nothing, so it looked abandoned (#65, #78). Two things
// are pinned here: every save that ran ends in an outcome the edit bar can say, and a step taken while the
// request was under way stays unsaved — read as the new starting point, it would never have been written.

import { describe, expect, it } from 'vitest'
import { ref, shallowRef } from 'vue'
import { Effect } from 'effect'
import { NetworkError } from '../../../domain/errors'
import type { ArrangedLayout, StoredLayout } from '../../../domain/layout/arrangementLayout'
import type { PendingChange } from '../../../domain/layout/sessionChanges'
import type { ArrangementSession, ArrangementState } from '../useArrangementSession'
import { type SaveTarget, useDiagramSave } from '../useDiagramSave'

const ELEMENT = 'APP@1000000001.aaaaaa'
/** A session state is read only by identity here: which one a save was made from. */
const state = (): ArrangementState => ({ arrangement: {}, byHand: true }) as unknown as ArrangementState
const moved: ArrangedLayout = { elements: { [ELEMENT]: { x: 40, y: 20 } } } as unknown as ArrangedLayout


/** What each layout write was sent as the revision its session read. */
const revisionsSent: (string | undefined)[] = []

/** A save over a session holding one moved element; *answer* is what the layout write says, when it does. */
const saving = (answer: () => Promise<{ errors: string[]; layout: StoredLayout }>, revision?: string) => {
  const opened = state()
  const now = shallowRef<ArrangementState | null>(state())
  const saved = shallowRef<ArrangementState | null>(opened)
  const error = ref<string | null>(null)
  const target = {
    svc: {
      patchLayout: (_id: string, _patch: unknown, _dryRun: boolean, baseRevision?: string) => {
        revisionsSent.push(baseRevision)
        return Effect.tryPromise({ try: answer, catch: (failure) => failure })
      },
    },
    session: { state: now, geometry: ref({}) } as unknown as ArrangementSession,
    diagramId: () => 'ARC@1',
    saved,
    stored: shallowRef<StoredLayout | null>(null),
    savedMembers: shallowRef(null),
    changes: ref<readonly PendingChange[]>([{} as PendingChange]),
    wanted: () => moved,
    removedIds: () => new Set<string>(),
    revisionRead: () => revision,
    reopen: () => Promise.resolve(),
    onMembershipSaved: () => {},
    error,
  } as unknown as SaveTarget
  return { ...useDiagramSave(target), now, saved, opened, error }
}

const written = { errors: [], layout: { elements: { [ELEMENT]: { x: 40, y: 20 } } } as unknown as StoredLayout }

describe('how a save ends', () => {
  it('says it was written, and when', async () => {
    const save = saving(() => Promise.resolve(written))
    expect(save.outcome.value).toBeNull()

    expect(await save.save()).toBe(true)

    expect(save.outcome.value?.kind).toBe('saved')
    expect(save.saving.value).toBe(false)
  })

  it('says it was refused, with the reason, and leaves the session where it was', async () => {
    const save = saving(() => Promise.resolve({ ...written, errors: ['The layout places an element outside its box.'] }))

    expect(await save.save()).toBe(false)

    expect(save.outcome.value).toEqual({ kind: 'refused' })
    expect(save.error.value).toContain('outside its box')
    expect(save.saved.value).toBe(save.opened)
  })

  it('states the revision its session read, and is stale where the layout write is refused as a conflict', async () => {
    const refused = new NetworkError({ status: 409, message: 'Diagram changed since it was read: what it draws.' })
    const save = saving(() => Promise.reject(refused), 'r-read')

    expect(await save.save()).toBe(false)

    expect(revisionsSent.at(-1)).toBe('r-read')
    expect(save.stale.value).toBe(true)
    expect(save.error.value).toContain('changed since it was read')
    expect(save.saved.value).toBe(save.opened)
  })

  it('says it was refused when the write never arrived', async () => {
    const save = saving(() => Promise.reject(new Error('Failed to fetch')))

    expect(await save.save()).toBe(false)

    expect(save.outcome.value).toEqual({ kind: 'refused' })
    expect(save.error.value).toContain('Failed to fetch')
    expect(save.saving.value).toBe(false)
  })

  it('counts as saved the state the write was made from, not one reached while it was under way', async () => {
    let answer!: (value: typeof written) => void
    const save = saving(() => new Promise((resolve) => { answer = resolve }))
    const asked = save.now.value

    const ended = save.save()
    await Promise.resolve()
    expect(save.saving.value).toBe(true)
    save.now.value = state()
    answer(written)
    await ended

    expect(save.saved.value).toBe(asked)
    expect(save.saved.value).not.toBe(save.now.value)
  })

  it('forgets the outcome when the session is opened again', async () => {
    const save = saving(() => Promise.resolve(written))
    await save.save()

    save.forget()

    expect(save.outcome.value).toBeNull()
  })
})
