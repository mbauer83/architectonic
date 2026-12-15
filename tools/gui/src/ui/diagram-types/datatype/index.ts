import { registerExtension } from '../../lib/diagramAuthoringExtensions'
import { registerViewerExtension } from '../../lib/diagramViewerExtensions'
import { registerGlyphProvider } from '../../lib/canvasGlyphs'
import { registerStructureCanvas } from '../../lib/structureCanvases'
import { datatypeCanvas } from './datatypeCanvas'
import { datatypeGlyphs } from './datatypeGlyphs'
import { registerDatatypeElementMap } from './datatypePicture'
import AttributeDetailPanel from './AttributeDetailPanel.vue'
import { attachClassifierAttributeRows } from './attributeSelection'
import ClassifierMetadataSection from './ClassifierMetadataSection.vue'
import DatatypeEditor from './DatatypeEditor.vue'

export function register(): void {
  registerExtension('datatype-editor', DatatypeEditor, {
    // Every own type the bespoke editor covers — anything omitted here is ALSO rendered by
    // the generic DiagramOwnEntityTypeSection, producing two competing UIs for one concept.
    managedOwnTypes: ['classifier', 'generalization_set'],
  })
  // Viewer: make classifier attribute rows selectable, with a sidebar detail panel; and a
  // classifier metadata section rendered inside the generic selected-entity panel.
  registerViewerExtension('datatype', {
    attachNodeSubParts: attachClassifierAttributeRows,
    detailComponent: AttributeDetailPanel,
    entityDetailSection: ClassifierMetadataSection,
  })
  // The picture's element map, which a portable file's reader registers too: the page finds a relation's line by
  // the aliases the picture draws, as the file does.
  registerDatatypeElementMap()
  // Edit and `E` open the canvas on a data-type diagram (owner OD-edit, DT-0).
  registerStructureCanvas('datatype', datatypeCanvas)
  registerGlyphProvider(datatypeGlyphs)
}
