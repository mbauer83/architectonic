import { registerExtension } from '../../lib/diagramAuthoringExtensions'
import { registerGlyphProvider } from '../../lib/canvasGlyphs'
import { registerStructureCanvas } from '../../lib/structureCanvases'
import { registerActivityElementMap } from './activityElementMapping'
import { activityCanvas } from './activityCanvas'
import { registerActivityReading } from './activityDrawnFlows'
import { activityGlyphs } from './activityGlyphs'
import ActivityStepEditor from './ActivityStepEditor.vue'

export function register(): void {
  registerExtension('activity-steps', ActivityStepEditor, {
    managedOwnTypes: ['action', 'decision', 'fork', 'partition', 'note'],
  })
  registerActivityElementMap()
  registerActivityReading()
  registerStructureCanvas('activity', activityCanvas)
  registerGlyphProvider(activityGlyphs)
}
