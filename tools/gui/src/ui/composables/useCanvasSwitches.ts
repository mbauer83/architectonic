/**
 * The *Automatic* group of the canvas edit mode (B200 5.1): *Arrange automatically*, and one choice between two
 * states per box switch the diagram's type declares (`switch` on a rendering option), each change one undoable
 * step of the session, written by Save.
 *
 * Choosing a switch's off state hands the boxes drawn now over to the diagram: it is staged as the session's
 * option, and the preview the step draws applies it on the server, which writes those boxes down as the
 * diagram's own and answers the groupings the session adopts (`useDiagramEditing.preview`). Choosing its on
 * state gives them back, and asks first where the session's own boxes of that kind are not simply the ones its
 * own handover wrote down. Unchecking *Arrange automatically* keeps every position as it is drawn; re-checking
 * it asks before the positions are discarded.
 *
 * Nothing here names an option or a state: the switches and their words come from the declaration the type
 * serves.
 */
import { computed, ref, shallowRef } from 'vue'
import type { AuthoredGrouping } from '../../domain/authoredGrouping'
import type { RenderingOption } from '../../domain/schemas/diagramStructure'
import { ownBoxesOf, stateLabel } from '../../domain/layout/boxSwitches'
import type { DiagramEditMode } from './useDiagramEditMode'

/** A question the group asks before a re-check: what it would replace, and how to go on. */
export interface SwitchQuestion {
  readonly text: string
  readonly confirm: string
  readonly answer: () => void
}

export function useCanvasSwitches(edit: DiagramEditMode) {
  const editing = edit.editing
  const session = editing.session
  const question = shallowRef<SwitchQuestion | null>(null)
  /** The boxes each kind's uncheck wrote down in this session, as adopted: re-checking over them asks nothing. */
  const writtenDown = ref<Partial<Record<string, readonly AuthoredGrouping[]>>>({})

  const switches = editing.switches
  const valueOf = (option: RenderingOption): string =>
    session.state.value?.options?.[option.name] ?? editing.storedOptions()[option.name] ?? option.default
  const groupingsNow = (): readonly AuthoredGrouping[] =>
    session.state.value?.groupings ?? editing.statedGroupings()

  const turn = async (option: RenderingOption, value: string): Promise<void> => {
    question.value = null
    await editing.restate((now) => ({ ...now, options: { ...now.options, [option.name]: value } }))
    const kind = option.switch?.computes
    if (kind && value === option.switch?.off) {
      writtenDown.value = { ...writtenDown.value, [option.name]: ownBoxesOf(groupingsNow(), kind) }
    }
  }

  /** A state of *option* chosen: its off state at once; its on state asked first where it replaces a change. */
  const choose = (option: RenderingOption, value: string): void => {
    const sw = option.switch
    if (!sw || value === valueOf(option)) return
    if (value === sw.off) {
      void turn(option, sw.off)
      return
    }
    const own = sw.computes ? ownBoxesOf(groupingsNow(), sw.computes) : []
    const unchanged = JSON.stringify(own) === JSON.stringify(writtenDown.value[option.name] ?? null)
    if (own.length === 0 || unchanged) {
      void turn(option, sw.on)
      return
    }
    question.value = {
      text: `${option.label} ${stateLabel(option, sw.on)} again? This diagram's own `
        + `${option.label.toLowerCase()} are replaced by computed ones: `
        + `${own.map((one) => one.label).join(', ')}. Boxes you drew yourself stay.`,
      confirm: 'Replace them',
      answer: () => { void turn(option, sw.on) },
    }
  }

  const byHand = computed(() => session.state.value?.byHand ?? false)
  /** *Arrange automatically* clicked: unchecked, the positions drawn now become the arrangement; checked, asked. */
  const toggleArrange = (): void => {
    question.value = null
    if (!byHand.value) {
      session.change((_drawn, now) => now)
      return
    }
    const placed = session.geometry.value?.elements.length ?? 0
    question.value = {
      text: `Arrange automatically again? The positions of ${placed} element${placed === 1 ? '' : 's'} `
        + 'you placed are discarded.',
      confirm: 'Discard positions',
      answer: () => { question.value = null; editing.returnToAutomatic() },
    }
  }

  return { switches, valueOf, choose, byHand, toggleArrange, question }
}

export type CanvasSwitches = ReturnType<typeof useCanvasSwitches>
