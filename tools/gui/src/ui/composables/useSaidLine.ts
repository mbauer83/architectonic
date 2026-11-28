/**
 * A short line beside a structure canvas's selection: where a step put it, or why a key does nothing there. It goes
 * after three seconds, or with the next line said.
 */
import { computed, onBeforeUnmount, ref, type Ref } from 'vue'
import type { PictureBox } from '../../domain/canvasPicture'

const SHOWN_FOR = 3000

export function useSaidLine(
  bounds: Readonly<Ref<PictureBox | null>>, placed: (x: number, y: number) => { left: string; top: string },
) {
  const said = ref<string | null>(null)
  let unsay: ReturnType<typeof setTimeout> | undefined
  const say = (text: string) => {
    said.value = text
    clearTimeout(unsay)
    unsay = setTimeout(() => { said.value = null }, SHOWN_FOR)
  }
  /** Under the selection, or at the picture's corner where nothing is selected. */
  const at = computed(() => {
    const box = bounds.value
    return box ? placed(box.x, box.y + box.height + 6) : { left: '12px', top: '12px' }
  })
  onBeforeUnmount(() => clearTimeout(unsay))
  return { said, say, at }
}
