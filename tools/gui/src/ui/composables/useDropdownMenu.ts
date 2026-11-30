import { nextTick, onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'

/**
 * The behaviour every dropdown menu of the navigation bar shares: it opens from its button, closes on
 * a click elsewhere, on Escape and on navigation, and is operated from the keyboard — Enter or ↓ on the
 * button opens it on its first entry, ↑ and ↓ move between entries, Escape closes it and gives the
 * focus back to the button.
 *
 * The entries are the elements of the menu with `role="menuitem"`, in document order, so a menu whose
 * entries depend on who is reading needs no list of them here.
 *
 * `root` holds the button and the menu; `toggle` is the button. The component declares both as its own
 * template refs, so the template binds them by name.
 */
export const useDropdownMenu = (root: Ref<HTMLElement | null>, toggle: Ref<HTMLElement | null>) => {
  const route = useRoute()
  const open = ref(false)

  const entries = (): HTMLElement[] =>
    Array.from(root.value?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])

  const focusEntry = (index: number): void => {
    const all = entries()
    if (all.length === 0) return
    all[(index + all.length) % all.length]?.focus()
  }

  const close = (returnFocus: boolean): void => {
    open.value = false
    if (returnFocus) toggle.value?.focus()
  }

  const openOnFirst = async (): Promise<void> => {
    open.value = true
    await nextTick()
    focusEntry(0)
  }

  const onPointerDown = (event: PointerEvent): void => {
    if (root.value && event.target instanceof Node && !root.value.contains(event.target)) close(false)
  }

  const onMenuKey = (event: KeyboardEvent): void => {
    const current = entries().findIndex((entry) => entry === document.activeElement)
    const moves: Readonly<Record<string, () => void>> = {
      Escape: () => close(true),
      ArrowDown: () => focusEntry(current + 1),
      ArrowUp: () => focusEntry(current - 1),
      Home: () => focusEntry(0),
      End: () => focusEntry(-1),
    }
    const move = moves[event.key]
    if (move === undefined) return
    event.preventDefault()
    move()
  }

  /** Keys on the button: Enter, Space and ↓ open the menu on its first entry. */
  const onToggleKey = (event: KeyboardEvent): void => {
    if (!['Enter', ' ', 'ArrowDown'].includes(event.key)) return
    event.preventDefault()
    void openOnFirst()
  }

  watch(open, (isOpen) => {
    if (isOpen) document.addEventListener('pointerdown', onPointerDown)
    else document.removeEventListener('pointerdown', onPointerDown)
  })
  watch(() => route.fullPath, () => { open.value = false })
  onBeforeUnmount(() => { document.removeEventListener('pointerdown', onPointerDown) })

  return { open, close, onMenuKey, onToggleKey }
}
