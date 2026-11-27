import { register as registerArchimate } from './archimate'
import { register as registerActivity } from './activity'
import { register as registerC4 } from './c4'
import { register as registerDatatype } from './datatype'
import { register as registerSequence } from './sequence'

registerActivity()
registerArchimate()
registerC4()
registerDatatype()
registerSequence()
