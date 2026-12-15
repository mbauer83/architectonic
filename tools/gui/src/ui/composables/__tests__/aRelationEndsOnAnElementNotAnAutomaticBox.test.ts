// @vitest-environment jsdom
/**
 * Where a relation being drawn would end (owner, 2026-12-15): the boxes the renderer computes — a domain's, a
 * type's — are helps for reading the picture and never an end. The pointer passes through them to the elements they
 * hold, and over the rest of one finds nothing; a box the diagram states, or an element drawn holding its parts,
 * is still found, and an element inside one wins over it.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { isAutomaticBox } from '../../../domain/layout/canvasBoxes'
import { connectionEnd } from '../useContentGestures'

const NS = 'http://www.w3.org/2000/svg'
let host: HTMLDivElement

/** A shape on the canvas, with a grip inside it as the canvas draws one: what the pointer actually hits. */
const shape = (alias: string, parent: Element): { g: SVGGElement; grip: SVGRectElement } => {
  const g = document.createElementNS(NS, 'g')
  g.dataset.alias = alias
  const grip = document.createElementNS(NS, 'rect')
  g.appendChild(grip)
  parent.appendChild(g)
  return { g, grip }
}

const picture = () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  const svg = document.createElementNS(NS, 'svg')
  host.appendChild(svg)
  return {
    source: shape('S', svg),
    layer: shape('DOM_Application', svg),
    inLayer: shape('A', svg),
    grouping: shape('GRPA_1', svg),
    inGrouping: shape('B', svg),
  }
}
const automatic = new Set(['DOM_Application'])

afterEach(() => host?.remove())

describe('the end of a relation being drawn', () => {
  it('is never an automatic box: over one alone, there is no end', () => {
    const { layer } = picture()
    expect(connectionEnd([layer.grip], 'S', automatic, host)).toBeNull()
  })

  it('passes through an automatic box to the element under the pointer, wherever it lies in the hits', () => {
    const { layer, inLayer } = picture()
    expect(connectionEnd([layer.grip, inLayer.grip], 'S', automatic, host)).toBe(inLayer.g)
    expect(connectionEnd([inLayer.grip, layer.grip], 'S', automatic, host)).toBe(inLayer.g)
  })

  it('finds a box the diagram states, and an element inside it over it', () => {
    const { grouping, inGrouping } = picture()
    expect(connectionEnd([grouping.grip], 'S', automatic, host)).toBe(grouping.g)
    expect(connectionEnd([inGrouping.grip, grouping.grip], 'S', automatic, host)).toBe(inGrouping.g)
  })

  it('is never the source, nor a shape off the canvas', () => {
    const { source } = picture()
    const elsewhere = shape('X', document.body)
    expect(connectionEnd([source.grip, elsewhere.grip], 'S', automatic, host)).toBeNull()
    elsewhere.g.remove()
  })
})

describe('an automatic box', () => {
  it('is a domain or a type box, and no other', () => {
    expect(isAutomaticBox({ kind: 'domain' })).toBe(true)
    expect(isAutomaticBox({ kind: 'type' })).toBe(true)
    expect(isAutomaticBox({ kind: 'authored-grouping' })).toBe(false)
    expect(isAutomaticBox({ kind: 'element' })).toBe(false)
  })
})
