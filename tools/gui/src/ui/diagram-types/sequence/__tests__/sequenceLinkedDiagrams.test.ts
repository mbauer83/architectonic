// @vitest-environment jsdom
//
// SQ-ref1: a reference that points at a stored diagram is drawn with its name as a sentinel link; the sequence
// viewer extension names each such anchor as a link to that diagram. The picture below is PlantUML 1.2026.3's own
// drawing of `ref over A, B : [[arch://SEQ@1.x.y Stage and commit]]`, trimmed to the reference.

import { describe, expect, it } from 'vitest'
import { sequenceLinkedDiagrams } from '../sequenceElementMapping'

const PICTURE = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><g>
<rect fill="none" height="39.1" width="128.2" x="2" y="104.5"/>
<path d="M2,104.5 L67,104.5 L67,111.5 L57,121.5 L2,121.5 L2,104.5" fill="#EEEEEE"/>
<text font-size="13" x="15" y="118.6">ref</text>
<a href="arch://SEQ@1.x.y" target="_top" title="arch://SEQ@1.x.y" xlink:href="arch://SEQ@1.x.y">
<text font-size="12" x="11" y="136.7">Stage and commit</text></a>
<a href="https://example.org"><text x="1" y="1">elsewhere</text></a>
</g></svg>`

const svg = (): SVGSVGElement =>
  new DOMParser().parseFromString(PICTURE, 'image/svg+xml').documentElement as unknown as SVGSVGElement

describe('the diagrams a sequence picture links to', () => {
  it('names each reference’s link by the diagram it points at and the name drawn, and nothing else', () => {
    const links = sequenceLinkedDiagrams(svg())

    expect(links.map(({ diagramId, name }) => ({ diagramId, name })))
      .toEqual([{ diagramId: 'SEQ@1.x.y', name: 'Stage and commit' }])
    expect(links[0].anchor.getAttribute('href')).toBe('arch://SEQ@1.x.y')
  })
})
