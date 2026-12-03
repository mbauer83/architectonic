/**
 * Whether a panel is open, remembered in this browser under `key` — a per-viewer convenience (the canvas's Shapes
 * and Properties panels), so a storage that refuses (a private window) only means the panel opens as `initially`.
 */
import { ref } from 'vue'
import type { StorageKey } from '../lib/applicationStorage'

const read = (key: StorageKey, initially: boolean): boolean => {
  try {
    const stored = window.localStorage.getItem(key)
    return stored === null ? initially : stored === 'open'
  } catch {
    return initially
  }
}

const remember = (key: StorageKey, open: boolean) => {
  try {
    window.localStorage.setItem(key, open ? 'open' : 'closed')
  } catch {
    // Not kept in this browser; the panel still opens and closes.
  }
}

export function useRememberedOpen(key: StorageKey, initially: boolean) {
  const open = ref(read(key, initially))
  const set = (value: boolean) => {
    open.value = value
    remember(key, value)
  }
  return { open, toggle: () => set(!open.value), close: () => set(false) }
}
