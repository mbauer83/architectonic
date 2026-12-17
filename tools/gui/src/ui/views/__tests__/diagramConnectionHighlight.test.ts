// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { compileStyle } from 'vue/compiler-sfc'
import { addConnectionHitAreas } from '../../lib/svgHitAreas'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

afterEach(() => {
  document.head.replaceChildren()
  document.body.replaceChildren()
})

describe.each(['DiagramDetailView', 'ViewpointDiagramView'])('%s connection highlighting', (view) => {
  it.each(['hover', 'selection'])('keeps the hit stroke stable during %s', (state) => {
    // The selection and hover rules are shared with the portable reader (`styles/diagramSelection.css`); each view's own
    // scoped rules apply over them.
    const shared = readFileSync(join(import.meta.dirname, '..', '..', 'styles', 'diagramSelection.css'), 'utf8')
    const filename = join(import.meta.dirname, '..', view + '.css')
    const source = readFileSync(filename, 'utf8')
    const css = shared + compileStyle({ source, filename, id: 'data-v-test', scoped: true }).code
    document.body.innerHTML = `<div data-v-test class="svg-wrap"><svg>
      <g data-conn-id="edge"><path d="M0 0 L100 0" stroke-width="1"/></g>
    </svg></div>`
    const group = document.querySelector('g')!
    const line = group.querySelector('path')!
    addConnectionHitAreas(group)
    const hit = group.querySelector('[data-conn-hit]')!
    // jsdom omits SVG presentation attributes from computed style. Give the fixture their
    // CSS equivalents so we can exercise the cascade with the viewer's real scoped rules.
    const style = document.createElement('style')
    style.textContent = `[data-conn-hit] {
      stroke-width: ${hit.getAttribute('stroke-width')}px;
      stroke: ${hit.getAttribute('stroke')};
    }
    ${css}`
    document.head.append(style)
    if (state === 'hover') hit.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }))
    else group.classList.add('svg-conn-selected')

    expect(getComputedStyle(line).strokeWidth).toBe(state === 'hover' ? '2' : '2.5')
    expect(getComputedStyle(hit).strokeWidth).toBe('12px')
    expect(getComputedStyle(hit).stroke).toBe('rgba(0, 0, 0, 0)')
  })
})
