/**
 * The paper is as large as the drawing, and the viewport it is shown in is larger: an empty or small picture leaves
 * most of the canvas outside it. A right-click on that open paper is a right-click on the picture's paper, so the
 * viewport hands it to the canvas's menu — never one on the viewport's own controls, which are elements of their own.
 */
import { onBeforeUnmount, onMounted, type Ref } from 'vue'

export function useViewportPaperMenu(host: Ref<HTMLElement | null>, menu: (event: MouseEvent) => void): void {
  const onPaper = (event: MouseEvent) => {
    const viewport = event.currentTarget as HTMLElement
    const target = event.target as Element
    if (target === viewport || (target.parentElement === viewport && target.contains(host.value))) menu(event)
  }
  let viewport: HTMLElement | null = null
  onMounted(() => {
    viewport = host.value?.closest<HTMLElement>('.viewport-host') ?? null
    viewport?.addEventListener('contextmenu', onPaper)
  })
  onBeforeUnmount(() => viewport?.removeEventListener('contextmenu', onPaper))
}
