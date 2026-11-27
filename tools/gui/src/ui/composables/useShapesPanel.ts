/**
 * Whether the optional Shapes panel is open (owner 2026-11-27): hidden by default, opened by *▤ Shapes* in the
 * edit bar or `Shift`+`P`, and remembered in this browser — a per-viewer convenience, so a storage that refuses
 * (a private window) only means it opens closed.
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { isTypingIn } from '../lib/keyboardScheme'

const KEY = 'arch.canvas.shapes-panel'

const remembered = (): boolean => {
  try {
    return window.localStorage.getItem(KEY) === 'open'
  } catch {
    return false
  }
}

const remember = (open: boolean) => {
  try {
    window.localStorage.setItem(KEY, open ? 'open' : 'closed')
  } catch {
    // Not kept in this browser; the panel still opens and closes.
  }
}

/** `Shift`+`P` toggles the panel while *active* (edit mode), unless focus is in a text field. */
export function useShapesPanel(active: () => boolean) {
  const open = ref(remembered())
  const toggle = () => {
    open.value = !open.value
    remember(open.value)
  }
  const close = () => {
    open.value = false
    remember(false)
  }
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
