/**
 * A diagram's box switches as a canvas session turns them (B200): which own boxes are of a kind, and what Save
 * will write for each switch the session turned, in the words of its list (5.3). A switch is read from the
 * declaration the type serves; nothing here names one.
 */
import type { AuthoredGrouping } from '../authoredGrouping'
import type { RenderingOption } from '../schemas/diagramStructure'
import type { PendingChange } from './sessionChanges'

/** The own boxes of *kind* among *groupings*, at any depth: ruled by that kind, or listed and marked with it. */
export const ownBoxesOf = (groupings: readonly AuthoredGrouping[], kind: string): readonly AuthoredGrouping[] =>
  groupings.flatMap((one) => [
    ...(one.rule?.[kind] !== undefined || (kind === 'type' && one['box-kind'] === 'type') ? [one] : []),
    ...ownBoxesOf(one.groups ?? [], kind),
  ])

/** What *option* calls one of its values. */
export const stateLabel = (option: RenderingOption, value: string): string =>
  option.values.find((one) => one.value === value)?.label ?? value

/** A row of the list for every switch whose value *options* changes from *stored*, in the option's own words. */
export const switchChanges = (
  switches: readonly RenderingOption[], stored: Readonly<Record<string, string>>,
  options: Readonly<Record<string, string>> | undefined, groupings: readonly AuthoredGrouping[],
): readonly PendingChange[] => switches.flatMap((option) => {
  const sw = option.switch
  const was = stored[option.name] ?? option.default
  const is = options?.[option.name] ?? was
  if (!sw || is === was) return []
  if (is === sw.off) {
    const own = sw.computes ? ownBoxesOf(groupings, sw.computes).map((one) => one.label) : []
    const listed = own.length ? `: ${own.join(', ')}` : ''
    return [{
      key: `switch:${option.name}`,
      text: `${option.label}: ${stateLabel(option, sw.off)} — handed over to this diagram as drawn${listed}`,
    }]
  }
  return [{ key: `switch:${option.name}`, text: `${option.label}: ${stateLabel(option, sw.on)} again` }]
})

/**
 * The rows of the box list a turned switch speaks for, by key: the diagram's own boxes of a kind given back to
 * the renderer are said once, by the switch's row, not once each as deleted.
 */
export const rowsSpokenFor = (
  switches: readonly RenderingOption[], stored: Readonly<Record<string, string>>,
  options: Readonly<Record<string, string>> | undefined, statedGroupings: readonly AuthoredGrouping[],
): ReadonlySet<string> => new Set(['boxes:automatic', ...switches.flatMap((option) => {
  const sw = option.switch
  const is = options?.[option.name] ?? stored[option.name] ?? option.default
  if (!sw?.computes || is !== sw.on || (stored[option.name] ?? option.default) === sw.on) return []
  return ownBoxesOf(statedGroupings, sw.computes).flatMap((one) => (one.id ? [`box-${one.id}`] : []))
})])
