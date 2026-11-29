import { ref } from 'vue'
import { listAccountNames, listGroups } from '../../adapters/http/adminAccessClient'
import type { AccountName } from '../../domain/schemas/access'
import type { Group } from '../../domain/schemas/accessAdministration'
import type { NameOf } from '../../domain/identityChangeRecords'

/**
 * Names for the ids the administration surface answers in: accounts by their name or login, groups by
 * their name. Read once per page; an id the caller cannot name is shown as it is.
 */
export const useAdministrationNames = () => {
  const accounts = ref<readonly AccountName[]>([])
  const groups = ref<readonly Group[]>([])

  const load = async (): Promise<void> => {
    const [names, everyGroup] = await Promise.allSettled([listAccountNames(), listGroups()])
    if (names.status === 'fulfilled') accounts.value = names.value
    if (everyGroup.status === 'fulfilled') groups.value = everyGroup.value
  }

  const nameOf: NameOf = (id) => {
    const account = accounts.value.find((candidate) => candidate.id === id)
    if (account) return account.display_name ?? account.login
    return groups.value.find((group) => group.id === id)?.name ?? id
  }

  return { accounts, groups, load, nameOf }
}
