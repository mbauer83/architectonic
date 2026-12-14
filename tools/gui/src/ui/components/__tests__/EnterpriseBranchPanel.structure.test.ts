import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, it, expect } from 'vitest'

/**
 * A completed promotion is on the enterprise working branch, not in the list of recorded changes, so Proposed
 * changes read "Nothing changed yet" while the branch held files nobody had saved. The panel says where the
 * branch stands and offers the verbs that move it on — the header menu's own, from the one provided workflow.
 */

const panel = readFileSync(resolve(__dirname, '../EnterpriseBranchPanel.vue'), 'utf8')
const changes = readFileSync(resolve(__dirname, '../../views/ChangesView.vue'), 'utf8')
const shell = readFileSync(resolve(__dirname, '../../AppShell.vue'), 'utf8')
const cluster = readFileSync(resolve(__dirname, '../SyncStatusCluster.vue'), 'utf8')

describe('the enterprise working branch on Proposed changes', () => {
  it('is on the page', () => {
    expect(changes).toContain('<EnterpriseBranchPanel />')
  })

  it('offers the verbs the header menu offers, from the one workflow the app shell provides', () => {
    expect(shell).toContain('provide(enterpriseWorkflowKey')
    expect(panel).toContain('inject(enterpriseWorkflowKey)')
    expect(cluster).toContain('inject(enterpriseWorkflowKey)')
    expect(panel).toContain('workflow.run(action)')
    expect(panel).toContain('ACTION_LABELS[action]')
  })

  it('leaves promoting to the header', () => {
    expect(panel).toContain("action !== 'promote'")
  })
})
