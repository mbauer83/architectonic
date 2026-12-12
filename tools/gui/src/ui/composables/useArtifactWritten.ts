import { onBeforeUnmount, onMounted } from 'vue'
import { ARTIFACT_WRITTEN, onServerEvent } from '../lib/serverEvents'

/** Call *written* after every repository write the server completes, while the component is mounted. */
export function useArtifactWritten(written: () => void): void {
  let stop: (() => void) | null = null
  onMounted(() => { stop = onServerEvent(ARTIFACT_WRITTEN, written) })
  onBeforeUnmount(() => stop?.())
}
