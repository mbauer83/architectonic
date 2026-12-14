import type { ComputedRef, InjectionKey, Ref } from 'vue'
import type { ModelService } from '../application/ModelService'
import type { ReviewRepository } from '../ports/ReviewRepository'
import type { Permission } from '../domain/permissions'
import type { GitCredentialAnswer, GitCredentialRequest } from './lib/gitCredentials'
import type { EnterpriseSyncStatus } from '../domain'
import type { MissingReviewCapability } from '../domain/schemas/server'
import type { ClusterAction, ClusterModel } from './components/SyncStatusCluster.helpers'

/** Ask the person for a git credential a remote refused an operation for; null when they cancel.
 *  Provided once by the app shell, which owns the one dialog that asks (`useGitCredentialPrompt`). */
export type AskForGitCredential = (request: GitCredentialRequest) => Promise<GitCredentialAnswer | null>
export const gitCredentialPromptKey: InjectionKey<AskForGitCredential> = Symbol('gitCredentialPrompt')

export const modelServiceKey: InjectionKey<ModelService> = Symbol('modelService')
/** The review of what engagements propose to the enterprise repository, and the notices of rejected work. */
export const reviewRepositoryKey: InjectionKey<ReviewRepository> = Symbol('reviewRepository')
/** What a toast offers to do, such as *Undo*: pressing it runs it and closes the toast. */
export interface ToastAction {
  readonly label: string
  readonly run: () => void
}
export type ShowToast = (
  message: string, type?: 'info' | 'warn' | 'error', durationMs?: number, action?: ToastAction,
) => void
export const toastKey: InjectionKey<ShowToast> = Symbol('toast')

/** Whether a named operation may be done now, and why not (`domain/permissions`). */
export type Can = (operation: string) => Permission
/** The app shell's permission answer, provided once (`useSyncCoordination`) and read by `usePermissions`. */
export const permissionsKey: InjectionKey<ComputedRef<Can>> = Symbol('permissions')
/** Whether the backend runs in admin mode, read once by the app shell (`useSyncCoordination`). It names
 * which write a control performs (`useArtifactWrites`); whether that write may be done is `useCan`'s. */
export const adminModeKey: InjectionKey<Readonly<Ref<boolean>>> = Symbol('adminMode')

/** The enterprise workflow as the app shell reads it: where the working branch stands, which verbs it offers
 *  (`reduceCluster`), and running one, which opens the one dialog that saves, submits or discards. Provided
 *  once by the app shell and read by every surface that offers the verbs — the header's Changes menu and
 *  Proposed changes — so a page never offers a verb the menu would refuse. */
export interface EnterpriseWorkflow {
  readonly model: ComputedRef<ClusterModel>
  readonly enterprise: ComputedRef<EnterpriseSyncStatus | null>
  readonly run: (action: ClusterAction) => void
}
export const enterpriseWorkflowKey: InjectionKey<EnterpriseWorkflow> = Symbol('enterpriseWorkflow')

/** Whether this deployment can carry out a review of the enterprise repository, as `/admin/api/server-info` said:
 *  `known` false until it has, `missing` null where it can. Who may review is the role's (`useMayReview`). */
export interface ReviewCapability {
  readonly known: boolean
  readonly missing: MissingReviewCapability | null
}
export const reviewCapabilityKey: InjectionKey<Readonly<Ref<ReviewCapability>>> = Symbol('reviewCapability')
