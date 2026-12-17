// @vitest-environment jsdom
/**
 * The portable file's panel and window controls are the diagram page's, in the page's words: the file had its
 * own for each ("Leads here", "Show flow", a bare step count) and no zoom at all.
 */
import { describe, expect, it, vi } from 'vitest'
import { BUTTON_STEP } from '../ui/lib/pictureWindow'
import {
  DRAWN_HERE, FLOW_WORDS, REACH_WAYS, RELATION_WORDS, VIEW_HINT, ZOOM_WORDS, stepsWord,
} from '../ui/lib/readingWords'
import { renderPanel, windowControls, type PanelState } from './readerPanel'

const element = (id: string, name: string) => ({
  artifact_id: id, name, artifact_type: 'action', summary: '', attributes: {}, display_alias: id,
  status: '', domain: '', content: '', correspondences: [], metadata: [],
})
const STATE: PanelState = {
  selected: [element('a', 'Ship parcel')], relation: null, incoming: [element('b', 'Wrap gift')], outgoing: [],
  reach: { incoming: 1, outgoing: 'all' }, flowOn: false, flowOffered: true, follows: 'Reach follows.', terms: 'Terms.',
}

describe('the portable panel', () => {
  it('offers the reach, the flow and what it finds in the diagram page\'s words', () => {
    const panel = document.createElement('aside')
    renderPanel(panel, STATE, { select: vi.fn(), reach: vi.fn(), toggleFlow: vi.fn() })
    for (const [, label] of REACH_WAYS) {
      const group = panel.querySelector(`[role="group"][aria-label="${label} reach"]`)
      expect([...group?.querySelectorAll('button') ?? []].map((one) => one.textContent))
        .toEqual([0, 1, 2, 'all'].map((steps) => stepsWord(steps as 0 | 1 | 2 | 'all')))
    }
    expect(panel.querySelector('[data-reach="incoming:1"]')?.getAttribute('aria-pressed')).toBe('true')
    expect(panel.querySelector('[data-reach="outgoing:all"]')?.getAttribute('aria-pressed')).toBe('true')
    expect(panel.querySelector('[data-testid="reader-flow"]')?.textContent).toBe(FLOW_WORDS.off)
    expect(panel.querySelector('[data-testid="reader-drawn"]')?.textContent)
      .toBe(`${DRAWN_HERE} 1 incoming · 0 outgoingIncomingWrap giftaction`)
    expect(panel.textContent).not.toContain('Leads')
  })

  it('sets the reach each way from its own row', () => {
    const panel = document.createElement('aside')
    const reach = vi.fn()
    renderPanel(panel, STATE, { select: vi.fn(), reach, toggleFlow: vi.fn() })
    panel.querySelector<HTMLButtonElement>('[data-reach="outgoing:0"]')?.click()
    expect(reach).toHaveBeenCalledWith({ incoming: 1, outgoing: 0 })
  })
})

const HOSTILE = '<img src=x onerror=alert(1)>'
const RELATION = {
  artifact_id: 'C1', source: 'a', target: 'b', conn_type: 'archimate-serving', directed: true,
  source_alias: 'A', target_alias: 'B', source_name: 'Intake', target_name: HOSTILE,
  content_text: `Hands over ${HOSTILE} nightly`, edge_label_override: 'nightly',
  label: '', src_multiplicity: '', tgt_multiplicity: '', src_role: '', tgt_role: '', note: '',
  src_navigable: false, tgt_navigable: false, src_qualifiers: [], tgt_qualifiers: [],
}

const ACTIONS = { select: vi.fn(), reach: vi.fn(), toggleFlow: vi.fn() }

describe('a relation selected in the portable panel', () => {
  it('shows what the page\'s sidebar shows of it: type in words, ends, description and label, as text', () => {
    const panel = document.createElement('aside')
    renderPanel(panel, { ...STATE, selected: [], relation: RELATION }, ACTIONS)
    const read = panel.querySelector('[data-testid="reader-relation"]')
    expect(read?.querySelector('h2')?.textContent).toBe('serving')
    expect(read?.textContent).toContain(RELATION_WORDS.ends('Intake', HOSTILE))
    expect(read?.textContent).toContain(`Hands over ${HOSTILE} nightly`)
    expect([...read?.querySelectorAll('dt, dd') ?? []].map((one) => one.textContent))
      .toEqual([RELATION_WORDS.label, 'nightly'])
    expect(panel.querySelector('img')).toBeNull()
    expect(panel.querySelector('[role="group"]')).toBeNull()
  })

  it('leaves out a description and a label the relation does not have', () => {
    const panel = document.createElement('aside')
    renderPanel(panel, { ...STATE, relation: { ...RELATION, content_text: ' ', edge_label_override: null } }, ACTIONS)
    expect(panel.querySelector('.pr-summary')).toBeNull()
    expect(panel.querySelector('dl')).toBeNull()
  })

  it('shows what a held relation\'s line states: its label, and each end\'s role and multiplicity', () => {
    const panel = document.createElement('aside')
    const held = { ...RELATION, conn_type: 'dt-association', source_name: 'Customer', target_name: 'Order',
      edge_label_override: null, label: 'places', src_role: 'buyer', src_multiplicity: '1', tgt_multiplicity: '0..*' }
    renderPanel(panel, { ...STATE, relation: held }, ACTIONS)
    expect([...panel.querySelectorAll('dt, dd')].map((one) => one.textContent)).toEqual([
      RELATION_WORDS.stated, 'places', RELATION_WORDS.end('Customer'), 'buyer · 1', RELATION_WORDS.end('Order'), '0..*',
    ])
  })
})

describe('a held data-type relation in the portable panel', () => {
  const bankAccount = { ...RELATION, conn_type: 'dt-association', source_name: 'Bank', target_name: 'Order',
    content_text: '', edge_label_override: null }

  it('names its type in words, not by its id', () => {
    const panel = document.createElement('aside')
    renderPanel(panel, { ...STATE, relation: bankAccount }, ACTIONS)
    expect(panel.querySelector('[data-testid="reader-relation"] h2')?.textContent).toBe('association')
  })

  it('shows its note as its description, its one-way navigability and its qualifiers', () => {
    const panel = document.createElement('aside')
    renderPanel(panel, { ...STATE, relation: { ...bankAccount, note: 'Held per branch.', tgt_navigable: true,
      src_qualifiers: [{ name: 'account number', type: 'String' }] } }, ACTIONS)
    expect([...panel.querySelectorAll('dt, dd')].map((one) => one.textContent)).toEqual([
      'Description', 'Held per branch.', 'Navigability', 'Navigable towards Order only',
      'Qualifiers', 'Qualified at Bank by account number',
    ])
  })

  it('lists nothing a default says: no note, navigable both ways, no qualifiers', () => {
    const panel = document.createElement('aside')
    renderPanel(panel, { ...STATE, relation: { ...bankAccount, note: '  ', src_navigable: true, tgt_navigable: true } },
      ACTIONS)
    expect(panel.querySelector('dl')).toBeNull()
  })
})

describe('the portable window\'s controls', () => {
  it('zoom by the page\'s step, fit the whole picture, and report the zoom', () => {
    const host = document.createElement('div')
    const zoomBy = vi.fn()
    const fitWhole = vi.fn()
    const controls = windowControls(host, { zoomBy, fitWhole })
    controls.show(1.234, 'qwertz')
    const cluster = host.querySelector('[role="group"]')
    expect(cluster?.getAttribute('aria-label')).toBe(ZOOM_WORDS.group)
    host.querySelector<HTMLButtonElement>(`[aria-label="${ZOOM_WORDS.in.label}"]`)?.click()
    host.querySelector<HTMLButtonElement>(`[aria-label="${ZOOM_WORDS.out.label}"]`)?.click()
    host.querySelector<HTMLButtonElement>(`[aria-label="${ZOOM_WORDS.fit.label}"]`)?.click()
    expect(zoomBy.mock.calls).toEqual([[BUTTON_STEP], [1 / BUTTON_STEP]])
    expect(fitWhole).toHaveBeenCalledOnce()
    expect(host.querySelector('[data-testid="zoom-percent"]')?.textContent).toBe('123%')
    expect(host.querySelector(`[aria-label="${ZOOM_WORDS.in.label}"]`)?.getAttribute('title')).toBe('Zoom in (+)')
    expect(host.querySelector('[data-testid="viewport-hint"]')?.textContent).toBe(VIEW_HINT)
  })
})
