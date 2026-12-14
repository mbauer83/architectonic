/**
 * The diagram types the portable reader is built with: each type's element map, and how its relations are
 * read off the picture where that is the type's to say.
 *
 * The reader's counterpart of `ui/diagram-types/index.ts`. It registers from the types' own modules and not
 * through their `register()`, which brings each type's editor with it: the file carries one script, without Vue.
 *
 * A sequence and an activity are read by the diagram page's own readings (`sequenceReading`,
 * `activityReading`): the file carries the placements, activation fields and flows they follow. An activity and
 * a data-type picture walk only the relations drawn as lines of their own.
 */
import { registerActivityReading } from '../ui/diagram-types/activity/activityDrawnFlows'
import { registerActivityElementMap } from '../ui/diagram-types/activity/activityElementMapping'
import { registerC4ElementMaps } from '../ui/diagram-types/c4/c4ElementMapping'
import { registerDatatypeElementMap } from '../ui/diagram-types/datatype/datatypePicture'
import { registerSequenceElementMap } from '../ui/diagram-types/sequence/sequenceElementMapping'
import { registerSequenceReading } from '../ui/diagram-types/sequence/sequenceReading'
import { drawnAsLines, registerPortableRelations } from './portableRelations'

export const registerPortableTypes = (): void => {
  registerC4ElementMaps()
  registerSequenceElementMap()
  registerSequenceReading()
  registerActivityElementMap()
  registerActivityReading()
  registerDatatypeElementMap()
  registerPortableRelations('activity', drawnAsLines)
  registerPortableRelations('datatype', drawnAsLines)
}
