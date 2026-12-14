import type { EnterpriseSyncStatus, SyncAuthority, UpstreamStanding } from '../../domain'

/**
 * Status & action reducer for the workflow cluster.
 *
 * An action renders as available exactly when its intent is not denied for its
 * target AND the lifecycle row offers it; `behind` is an orthogonal warning
 * overlay applied AFTER action selection — never silently "up to date". A dirty
 * working tree is lifecycle state, never an authority block, so Save stays
 * available to resolve it. With authority unknown (no successful authority
 * response yet) everything is fail-closed.
 *
 * `standing` tells each clone that is off the branch it tracks, whatever else the cluster says: an
 * enterprise clone ahead on `main` is refused by sync until its commits are published or dropped, and
 * that is said in the row that offers sync.
 */

export type ClusterAction =
  | 'engagement_save'
  | 'enterprise_save'
  | 'enterprise_submit'
  | 'enterprise_discard_local'
  | 'enterprise_discard_pending'
  | 'promote'

export type ClusterTone = 'ok' | 'info' | 'warn' | 'error' | 'muted'

/** What a verb opens: the one dialog that saves, submits or discards (`SaveChangesDialog`). */
export type SaveMode = 'engagement-save' | 'enterprise-save' | 'enterprise-submit' | 'enterprise-withdraw'

/** Each verb as every surface that offers it names it: the header's Changes menu and Proposed changes. */
export const ACTION_LABELS: Record<ClusterAction, string> = {
  engagement_save: 'Save engagement changes',
  enterprise_save: 'Save enterprise changes',
  enterprise_submit: 'Submit for review',
  enterprise_discard_local: 'Discard working branch',
  enterprise_discard_pending: 'Discard submission',
  promote: 'Promote to enterprise…',
}

/** The dialog a verb opens, or null for the one verb that is a destination (`promote`). */
export const saveModeFor = (action: ClusterAction): SaveMode | null => {
  switch (action) {
    case 'engagement_save': return 'engagement-save'
    case 'enterprise_save': return 'enterprise-save'
    case 'enterprise_submit': return 'enterprise-submit'
    case 'enterprise_discard_local':
    case 'enterprise_discard_pending': return 'enterprise-withdraw'
    case 'promote': return null
  }
}

export interface ClusterModel {
  /** The status in a few words: what the pill shows, whole. */
  presentation: string
  /** What the status means or asks for, in a sentence: the pill's tooltip and the menu's first line. */
  detail: string | null
  tone: ClusterTone
  actions: ClusterAction[]
  behindWarning: string | null
  engagementSaveAvailable: boolean
  /** One sentence per clone that is ahead of or behind the branch it tracks. */
  standing: string[]
}

export interface ClusterInput {
  authorityKnown: boolean
  authority: SyncAuthority | null
  enterprise: EnterpriseSyncStatus | null
  engagementDirty: boolean
  engagementUpstream: UpstreamStanding | null
}

const _INTENT_FOR_ACTION: Record<ClusterAction, string> = {
  engagement_save: 'engagement_authoring',
  enterprise_save: 'enterprise_save',
  enterprise_submit: 'enterprise_submit',
  enterprise_discard_local: 'enterprise_discard_local',
  enterprise_discard_pending: 'enterprise_discard_pending',
  promote: 'promotion',
}

const _allowed = (authority: SyncAuthority | null, action: ClusterAction): boolean => {
  const decision = authority?.denied_intents[_INTENT_FOR_ACTION[action]]
  return decision !== undefined && !decision.denied
}

type LifecycleRow = { presentation: string; detail?: string; tone: ClusterTone; offered: ClusterAction[] }

const _standingSentence = (clone: string, standing: UpstreamStanding | null): string[] => {
  if (standing === null || (standing.ahead === 0 && standing.behind === 0)) return []
  const ahead = standing.ahead > 0 ? `${standing.ahead} commit(s) ahead of ${standing.upstream}, not published` : null
  const behind =
    standing.behind > 0
      ? (ahead ? `${standing.behind} behind it` : `${standing.behind} commit(s) behind ${standing.upstream}`)
      : null
  return [`${clone} clone: ${[ahead, behind].filter(Boolean).join('; ')}.`]
}

const _syncedRow = (enterprise: EnterpriseSyncStatus): LifecycleRow => {
  const unpublished = enterprise.upstream?.ahead ?? 0
  if (enterprise.has_uncommitted_changes) {
    return { presentation: 'Unsaved enterprise changes', tone: 'warn', offered: ['enterprise_save'] }
  }
  if (unpublished > 0) {
    return {
      presentation: 'Unpublished enterprise commits',
      detail:
        `The enterprise clone is ${unpublished} commit(s) ahead of ${enterprise.upstream?.upstream ?? 'its remote'}. ` +
        'Enterprise sync is blocked until they are published or dropped.',
      tone: 'warn',
      offered: ['promote'],
    }
  }
  return { presentation: 'Enterprise up to date', detail: 'Promote engagement work to publish it.', tone: 'ok', offered: ['promote'] }
}

const _lifecycleRow = (enterprise: EnterpriseSyncStatus): LifecycleRow => {
  const dirty = enterprise.has_uncommitted_changes
  const ahead = enterprise.commits_ahead ?? null
  switch (enterprise.status) {
    case 'synced':
      return _syncedRow(enterprise)
    case 'accumulating':
      if (dirty) {
        return { presentation: 'Unsaved enterprise changes', detail: 'Changes in progress on the enterprise working branch.', tone: 'warn', offered: ['enterprise_save'] }
      }
      if (ahead === 0) return { presentation: 'Empty working branch', tone: 'muted', offered: ['enterprise_discard_local'] }
      return { presentation: 'Ready to submit', detail: 'Submit the working branch for review.', tone: 'info', offered: ['enterprise_submit', 'enterprise_discard_local'] }
    case 'pending':
      return dirty
        ? {
            presentation: 'Manual recovery needed',
            detail: 'The pending branch has unsaved edits; resolve them in the repository.',
            tone: 'error',
            offered: [],
          }
        : { presentation: 'Awaiting review', detail: 'Submitted for review: an enterprise maintainer decides it under Changes → Reviews, or merges its pull request on the platform.', tone: 'info', offered: ['enterprise_discard_pending'] }
  }
}

export const reduceCluster = (input: ClusterInput): ClusterModel => {
  const { authorityKnown, authority, enterprise, engagementDirty, engagementUpstream } = input

  const engagementSaveAvailable =
    authorityKnown && engagementDirty && _allowed(authority, 'engagement_save')
  const standing = [
    ..._standingSentence('Engagement', engagementUpstream),
    ..._standingSentence('Enterprise', enterprise?.upstream ?? null),
  ]

  if (!authorityKnown || authority === null) {
    return {
      presentation: 'Checking repository status…',
      detail: null,
      tone: 'muted',
      actions: [],
      behindWarning: null,
      engagementSaveAvailable: false,
      standing: [],
    }
  }

  if (enterprise === null) {
    return {
      presentation: 'Enterprise not configured',
      detail: null,
      tone: 'muted',
      actions: [],
      behindWarning: null,
      engagementSaveAvailable,
      standing,
    }
  }

  const behindWarning =
    (enterprise.commits_behind ?? 0) > 0
      ? `${enterprise.commits_behind} commit(s) behind the enterprise main branch`
      : null

  if (authority.block_kind === 'read_only' || authority.block_kind === 'sync_in_progress') {
    const [presentation, detail] =
      authority.block_kind === 'read_only'
        ? ['Read-only', 'Repository changes are disabled.']
        : ['Sync in progress', 'Changes are paused until it finishes.']
    return { presentation, detail, tone: 'warn', actions: [], behindWarning, engagementSaveAvailable: false, standing }
  }

  const row = _lifecycleRow(enterprise)
  const actions = row.offered.filter((action) => _allowed(authority, action))

  if (authority.block_kind === 'sync_health' && enterprise.health !== null) {
    return {
      presentation: 'Sync problem',
      detail: `${enterprise.health.message || enterprise.health.reason} (${row.presentation.toLowerCase()})`,
      tone: 'error',
      actions,
      behindWarning,
      engagementSaveAvailable,
      standing,
    }
  }

  return {
    presentation: row.presentation,
    detail: row.detail ?? null,
    tone: row.tone,
    actions,
    behindWarning,
    engagementSaveAvailable,
    standing,
  }
}
