// @vitest-environment jsdom
//
// Opening the diagram a part links to (OD-ref, SQ-ref3, SQ-ref4): with nothing unsaved it opens at once and leaves a
// return point for Back; with unsaved changes the leave question holds it — a new tab loses nothing and keeps
// editing, Cancel opens nothing — and the return point is read only on the way back from the page it opened.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useStructureLinkOpening } from '../useStructureLinkOpening'
import { clearReturnPoint, returnPointFor } from '../../lib/diagramReturn'
import type { EditSessionExits } from '../useEditSessionExits'

const push = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push, resolve: (path: string) => ({ fullPath: path, href: `/app${path}` }) }),
}))

const exits = (unsaved: boolean) => {
  let held: (() => void) | null = null
  return {
    mayLeave: (proceed: () => void) => {
      if (!unsaved) return true
      held = proceed
      return false
    },
    keepEditing: vi.fn(() => { held = null }),
    answer: () => held?.(),
  }
}
const here = () => ({ diagramId: 'SEQ@1.here', editing: true, unsaved: false, selection: ['r'],
  scroll: { left: 40, top: 10 } })
const target = { id: 'SEQ@2.there', name: 'There' }

afterEach(() => { push.mockReset(); clearReturnPoint() })

describe('opening a linked diagram from the canvas', () => {
  it('opens at once with nothing unsaved, leaving a return point read only on the way back', () => {
    const links = useStructureLinkOpening(exits(false) as unknown as EditSessionExits, here)
    links.open(target)

    expect(push).toHaveBeenCalledWith('/diagrams/SEQ%402.there')
    window.history.replaceState({ forward: '/diagrams/SEQ%402.there' }, '')
    expect(returnPointFor('SEQ@1.here')).toMatchObject({ selection: ['r'], editing: true })
    window.history.replaceState({ forward: '/diagrams/elsewhere' }, '')
    expect(returnPointFor('SEQ@1.here')).toBeNull()
    window.history.replaceState(null, '')
    expect(returnPointFor('SEQ@1.here')).toBeNull()
  })

  it('waits on the question with unsaved changes, and opens once it is answered by saving or discarding', () => {
    const asked = exits(true)
    const links = useStructureLinkOpening(asked as unknown as EditSessionExits, here)
    links.open(target)

    expect(push).not.toHaveBeenCalled()
    expect(links.opening.value).toEqual(target)
    asked.answer()
    expect(push).toHaveBeenCalledWith('/diagrams/SEQ%402.there')
  })

  it('opens it in a new tab and goes on editing, or opens nothing on Cancel', () => {
    const asked = exits(true)
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    const links = useStructureLinkOpening(asked as unknown as EditSessionExits, here)
    links.open(target)
    links.inNewTab()

    expect(open).toHaveBeenCalledWith('/app/diagrams/SEQ%402.there', '_blank', 'noopener')
    expect(asked.keepEditing).toHaveBeenCalled()
    expect(links.opening.value).toBeNull()
    links.open(target)
    links.cancel()
    expect(push).not.toHaveBeenCalled()
  })
})
