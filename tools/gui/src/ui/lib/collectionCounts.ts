/**
 * The collections a list's sidebar offers, each counted as the list will show it under the filters in force.
 *
 * Both the documents and the diagrams list load every collection's items for the chosen tier (and, for
 * documents, type) and filter the collection in the browser, so counting the loaded items with the same
 * predicate the list applies gives the number the list then shows. The registry's whole-catalog
 * `member_count` stands in only until the list has loaded: counting it while a filter narrowed the list
 * promised items the list did not show ("Platform Core 30", then "0 documents").
 */

export interface CollectionEntry {
  readonly slug: string
  readonly name: string
  readonly member_count?: number | null
  readonly archived?: boolean | null
  readonly type_filter?: readonly string[] | null
}

export interface CollectionOption {
  slug: string
  name: string
  count: number
  archived?: boolean
  type_filter: string[]
}

export interface CollectedItem {
  readonly group?: string | null
}

/** Whether *item* is shown in collection *collection* — the list's own predicate, collection filter included. */
export type ShownIn<T> = (item: T, collection: CollectionOption) => boolean

export const collectionOf = (item: CollectedItem): string => item.group ?? 'uncategorized'

/** The registry's collections with the count the list shows; without a registry, the loaded items' groups. */
export function countedCollections<T extends CollectedItem>(
  registry: readonly CollectionEntry[],
  loaded: readonly T[] | null,
  shownIn: ShownIn<T>,
): CollectionOption[] {
  if (registry.length === 0) return fromLoadedItems(loaded ?? [])
  return registry.map((entry) => {
    const option: CollectionOption = {
      slug: entry.slug, name: entry.name, count: entry.member_count ?? 0,
      archived: entry.archived ?? false, type_filter: [...(entry.type_filter ?? [])],
    }
    return loaded === null ? option : { ...option, count: loaded.filter((item) => shownIn(item, option)).length }
  })
}

function fromLoadedItems(items: readonly CollectedItem[]): CollectionOption[] {
  const counts = new Map<string, number>()
  for (const item of items) counts.set(collectionOf(item), (counts.get(collectionOf(item)) ?? 0) + 1)
  return [...counts.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([slug, count]) => ({ slug, name: slug, count, type_filter: [] }))
}
