/**
 * Whether the optional Shapes panel is open (owner 2026-11-27): hidden by default, opened by *▤ Shapes* in the
 * edit bar or `Shift`+`P`, and remembered in this browser (`useRememberedOpen`).
 */
import { onBeforeUnmount, onMounted } from 'vue'
import { isTypingIn } from '../lib/keyboardScheme'
import { useRememberedOpen } from './useRememberedOpen'
import { STORAGE_KEYS } from '../lib/applicationStorage'

/** `Shift`+`P` toggles the panel while *active* (edit mode), unless focus is in a text field. */
export function useShapesPanel(active: () => boolean) {
  const { open, toggle, close } = useRememberedOpen(STORAGE_KEYS.shapesPanel, false)
  const onKey = (event: KeyboardEvent) => {
    if (!active() || isTypingIn(event.target) || !event.shiftKey || event.ctrlKey || event.metaKey || event.altKey)
      return
    if (event.key === 'P' || event.key === 'p') {
      event.preventDefault()
      toggle()
    }
  }
  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
  return { open, toggle, close }
}
