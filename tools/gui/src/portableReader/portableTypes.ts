/**
 * The diagram types the portable reader is built with: each type's element map, and how its relations are
 * read off the picture where that is the type's to say.
 *
 * The reader's counterpart of `ui/diagram-types/index.ts`. It registers from the types' own modules and not
 * through their `register()`, which brings each type's editor with it: the file carries one script, without Vue.
 *
 * Not yet the diagram page's reading (`pictureReadingOf`): the file states a sequence's message as a relation
 * from one lifeline to another and carries neither the placements nor the activation fields the page's
 * sequence reading follows, and it does not carry its type's reading offer, so the reader offers the flow on
 * every type. Both need the file's statement (`PortableContents`, `PortableReading`) to carry more.
 */
import { registerActivityElementMap } from '../ui/diagram-types/activity/activityElementMapping'
import { registerC4ElementMaps } from '../ui/diagram-types/c4/c4ElementMapping'
import { registerDatatypeElementMap } from '../ui/diagram-types/datatype/datatypePicture'
import {
  registerSequenceElementMap, withDrawnSequenceReturns,
} from '../ui/diagram-types/sequence/sequenceElementMapping'
import { drawnAsLines, registerPortableRelations } from './portableRelations'

export const registerPortableTypes = (): void => {
  registerC4ElementMaps()
  registerSequenceElementMap()
  registerActivityElementMap()
  registerDatatypeElementMap()
  registerPortableRelations('activity', drawnAsLines)
  registerPortableRelations('datatype', drawnAsLines)
  registerPortableRelations('sequence', withDrawnSequenceReturns)
}
