/**
 * Saying a step once it is taken, with Undo (CC-B9, sketch 00·6 `00-06-plain`): a deletion where nothing else changes
 * is made at once, and a notice says what went ("Field status deleted.") and offers to take it back. Its Undo takes
 * back that step — and whatever followed it — not merely the latest one, and does nothing once the step has left the
 * history. The notice is the application's toast, which a screen reader hears. Names no type.
 */
import { inject } from 'vue'
import { type ShowToast, toastKey } from '../keys'
import type { PartCommand } from '../../ports/diagramWriteBodies'

/** How long a notice stays: long enough to reach its Undo. */
const SHOWN_MS = 8000

/** Where the step is taken back from. */
export interface StepHistory {
  readonly takeBack: (step: readonly PartCommand[]) => void
}

export function useStepNotice(history: StepHistory, toast: ShowToast | null = inject(toastKey, null)) {
  /** Say `words` of `step`, just taken, with Undo. */
  return (words: string, step: readonly PartCommand[]) => {
    toast?.(words, 'info', SHOWN_MS, { label: 'Undo', run: () => history.takeBack(step) })
  }
}
