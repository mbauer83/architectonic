import type { EnterpriseWithdrawal } from '../../domain'

/** The answer of a withdrawal, naming the promotions it took back and anything it could not restore. */
export const withdrawnMessage = (res: EnterpriseWithdrawal): string => {
  const takenBack = res.taken_back.map((one) => one.name)
  const notTakenBack = res.not_taken_back.map((one) => `${one.artifact_id}: ${one.reason}`)
  return [
    `Branch ${res.discarded_branch} discarded`,
    ...(takenBack.length > 0 ? [`taken back into the engagement: ${takenBack.join(', ')}`] : []),
    ...(notTakenBack.length > 0 ? [`not taken back: ${notTakenBack.join('; ')}`] : []),
  ].join(' — ')
}
