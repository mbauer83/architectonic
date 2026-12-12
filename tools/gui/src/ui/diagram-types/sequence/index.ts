import { defineComponent } from 'vue'
import { registerExtension } from '../../lib/diagramAuthoringExtensions'
import { registerViewerExtension } from '../../lib/diagramViewerExtensions'
import { registerGlyphProvider } from '../../lib/canvasGlyphs'
import { registerStructureCanvas } from '../../lib/structureCanvases'
import { sequenceCanvas } from './sequenceCanvas'
import { sequenceGlyphs } from './sequenceGlyphs'
import { registerSequenceElementMap, sequenceLinkedDiagrams } from './sequenceElementMapping'
import { registerSequenceReading } from './sequenceReading'
import SequenceEditor from './SequenceEditor.vue'

// Sequence has no node-subpart selection (unlike datatype's classifier attribute rows); this
// extension only contributes the anchors to other diagrams, so the panel is never shown.
const NoSubPartDetail = defineComponent({ render: () => null })

export function register(): void {
  registerExtension('sequence-editor', SequenceEditor, {
    managedOwnTypes: ['lifeline', 'message', 'grouping', 'note'],
  })
  registerViewerExtension('sequence', {
    attachNodeSubParts: () => {},
    detailComponent: NoSubPartDetail,
    linkedDiagrams: sequenceLinkedDiagrams,
  })
  registerSequenceElementMap()
  registerSequenceReading()
  registerStructureCanvas('sequence', sequenceCanvas)
  registerGlyphProvider(sequenceGlyphs)
}
