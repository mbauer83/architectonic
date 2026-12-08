/**
 * Elements deleted from the model on a canvas, one or several, as Save deletes them (sketch 03·6, B201).
 *
 * Save deletes them one after another, by the model's rule: an element's relations from it are deleted
 * with it, and a relation into it from an element still there keeps Save from deleting it. So among
 * several, each is deleted after the selected elements relating to it, whose relations go first; one a
 * cycle leaves held, and one related to from outside the selection, is named with what holds it.
 */
import { stableEntityId } from '../artifactId'

/** A relation, by its two ends. */
export interface Related {
  readonly source: string
  readonly target: string
}

export interface DeletionPlan<R extends Related> {
  /** The elements in the order Save is asked to delete them. */
  readonly order: readonly string[]
  /** The relations from each element, which go with it. */
  readonly going: (id: string) => readonly R[]
  /** The relations into each element that will still be there when Save comes to it. */
  readonly holding: (id: string) => readonly R[]
}

const same = (one: string, other: string) => stableEntityId(one) === stableEntityId(other)

/** How Save would delete *ids*, given *relations* — every relation each of them has, read from the model. */
export const deletionPlan = <R extends Related>(ids: readonly string[], relations: readonly R[]): DeletionPlan<R> => {
  const into = (id: string, from: readonly string[]) =>
    relations.some((one) => same(one.target, id) && !same(one.source, id) && from.some((s) => same(s, one.source)))
  const order: string[] = []
  let left = [...ids]
  while (left.length) {
    const next = left.find((id) => !into(id, left.filter((other) => other !== id))) ?? left[0]
    order.push(next)
    left = left.filter((id) => id !== next)
  }
  const goneBefore = (id: string) => order.slice(0, order.indexOf(id))
  return {
    order,
    going: (id) => relations.filter((one) => same(one.source, id)),
    holding: (id) => relations.filter((one) => same(one.target, id) && !same(one.source, id)
      && !goneBefore(id).some((gone) => same(gone, one.source))),
  }
}
