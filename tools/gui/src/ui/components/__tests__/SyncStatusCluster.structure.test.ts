import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, it, expect } from 'vitest'

/**
 * Structural pin for the workflow cluster's menu (asserted against the SFC template, as the
 * suite runs without DOM mounting).
 *
 * The menu carries both halves of "changes": the page listing what has been proposed, and the
 * verbs that save, submit, discard and promote. The two are not the same kind of entry and the
 * distinction is load-bearing — the verbs are fail-closed behind the reducer's authority
 * handling, the destination is a read and is not gated at all. So the button must not disable
 * itself when the reducer offers no verb: that is precisely the state a submission sits in while
 * it waits for review, and it would put the page holding it out of reach.
 */

const source = readFileSync(resolve(__dirname, '../SyncStatusCluster.vue'), 'utf8')
const template = source.slice(source.indexOf('<template>'), source.indexOf('</template>'))

describe('SyncStatusCluster structure', () => {
  it('opens the proposed-changes page from the menu', () => {
    expect(template).toContain('to="/changes"')
    expect(template).toContain('Proposed changes')
  })

  it('leaves candidate architectures to the Plan menu', () => {
    // Candidates are artifacts a reader plans with, not workflow state; they moved to the primary
    // navigation's Plan menu, where they were looked for.
    expect(template).not.toContain('Candidate architectures')
  })

  it('never disables the control that holds the destination', () => {
    expect(template).not.toContain(':disabled="!hasActions"')
    expect(template).toContain('v-if="menuOpen"')
  })

  it('links to the pull request while a submission awaits review, in a new tab without an opener', () => {
    expect(template).toContain('v-if="enterprise?.review_url"')
    expect(template).toContain(':href="enterprise.review_url"')
    expect(template).toContain('rel="noopener noreferrer"')
    expect(template).toContain('Open the pull request')
  })

  it('counts what waits beside each destination and on the button that holds them', () => {
    expect(template).toContain('data-testid="notices-waiting"')
    expect(template).toContain('data-testid="reviews-waiting"')
    expect(template).toContain('data-testid="changes-waiting"')
    expect(source).toContain('if (menuOpen.value) void attention.refresh()')
  })

  it('keeps the verbs behind the reducer', () => {
    expect(template).toContain('v-for="action in menuActions"')
    expect(template).toContain('ACTION_LABELS[action]')
  })

  it('tells each clone that is off its remote in the menu and in the chip', () => {
    expect(template).toContain('v-for="sentence in model.standing"')
    expect(template).toContain('data-testid="cluster-standing"')
    expect(template).toContain('...model.standing')
  })
})
