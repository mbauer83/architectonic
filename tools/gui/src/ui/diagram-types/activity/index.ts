import { registerExtension } from '../../lib/diagramAuthoringExtensions'
import { registerElementMap } from '../../lib/diagramViewerExtensions'
import { registerGlyphProvider } from '../../lib/canvasGlyphs'
import { registerStructureCanvas } from '../../lib/structureCanvases'
import { activityMapElements } from './activityElementMapping'
import { activityCanvas } from './activityCanvas'
import { activityGlyphs } from './activityGlyphs'
import ActivityStepEditor from './ActivityStepEditor.vue'

export function register(): void {
  registerExtension('activity-steps', ActivityStepEditor, {
    managedOwnTypes: ['action', 'decision', 'fork', 'partition', 'note'],
  })
  registerElementMap('activity', activityMapElements)
  registerStructureCanvas('activity', activityCanvas)
  registerGlyphProvider(activityGlyphs)
}
