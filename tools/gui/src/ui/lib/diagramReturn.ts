import type { ReadingView } from '../../domain/diagramReading'
import { STORAGE_KEYS } from './applicationStorage'

/**
 * Where a reader was on a diagram when a link took them to another (owner OD-ref, SQ-ref4): so that Back comes
 * back to the picture as it was left — its selection, and its scroll or zoom — and to edit mode only where it was
 * left in edit mode with nothing unsaved.
 *
 * Kept for this tab only (`sessionStorage`), and read only on the way back: the router records, on the entry Back
 * returns to, where it came back from (`history.state.forward`), and that must be the page the link opened. A
 * storage that refuses leaves Back plain.
 */
const KEY = STORAGE_KEYS.diagramReturn

export interface ReturnPoint {
  readonly diagramId: string
  /** The page the link opened, as the router writes it. */
  readonly to: string
  readonly editing: boolean
  readonly unsaved: boolean
  readonly selection: readonly string[]
  readonly scroll: { readonly left: number; readonly top: number }
  /** The window onto the picture in view mode (its centre and zoom); the canvas has none of its own. */
  readonly view?: ReadingView | null
}

const isPoint = (value: unknown): value is ReturnPoint =>
  typeof value === 'object' && value !== null && typeof (value as ReturnPoint).diagramId === 'string'
  && typeof (value as ReturnPoint).to === 'string' && Array.isArray((value as ReturnPoint).selection)

export const leaveReturnPoint = (point: ReturnPoint): void => {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(point))
  } catch {
    // No storage: Back is plain.
  }
}

/** The page this arrival came back from, as the router records it on the entry Back returned to. */
const cameBackFrom = (): unknown => {
  const state: unknown = window.history.state
  return typeof state === 'object' && state !== null && 'forward' in state ? state.forward : null
}

/** The point left on `diagramId`, where this arrival is the way back from the page its link opened. */
export const returnPointFor = (diagramId: string): ReturnPoint | null => {
  const from = cameBackFrom()
  try {
    const stored: unknown = JSON.parse(window.sessionStorage.getItem(KEY) ?? 'null')
    return isPoint(stored) && stored.diagramId === diagramId && stored.to === from ? stored : null
  } catch {
    return null
  }
}

export const clearReturnPoint = (): void => {
  try {
    window.sessionStorage.removeItem(KEY)
  } catch {
    // Nothing to clear.
  }
}
