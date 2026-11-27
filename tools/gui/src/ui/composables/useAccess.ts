import { computed, ref } from 'vue'
import type { AccessNotice, AccessState } from '../../domain/schemas/access'
import { logIn, logOut, readAccessState } from '../../adapters/http/accessClient'

/**
 * Who is using this page and how the deployment is reached — one state for the whole application.
 *
 * Read once at start-up from `GET /api/access/me`, which answers without a login, and again after a
 * login. Until it has answered the state is unknown, and the router waits for it before deciding where
 * a reader may go.
 *
 * Logging out reloads the application at the login page: whatever model content the page held in
 * memory goes with the document, instead of being cleared store by store.
 */

const state = ref<AccessState | null>(null)
/** The access state could not be read at all: the backend is unreachable, or answers something else. */
const unreadable = ref(false)
const notices = ref<readonly AccessNotice[]>([])
let reading: Promise<AccessState> | null = null

export const loadAccess = (): Promise<AccessState> => {
  reading ??= readAccessState().then(
    (read) => {
      state.value = read
      return read
    },
    (failure: unknown) => {
      unreadable.value = true
      throw failure
    },
  )
  return reading
}

export const LOGIN_PATH = '/login'

/** Whether a reader in this state must log in before seeing anything but the login page. */
export const mustLogIn = (access: AccessState): boolean => access.mode === 'required' && !access.authenticated

export const useAccess = () => {
  const signIn = async (login: string, password: string): Promise<void> => {
    const read = await logIn(login, password)
    state.value = read
    notices.value = read.notices
    reading = Promise.resolve(read)
  }

  const signOut = async (): Promise<void> => {
    await logOut().catch(() => undefined)
    window.location.assign(LOGIN_PATH)
  }

  return {
    state,
    unreadable,
    notices,
    /** Accounts are served: there is a login, a logout and tokens. */
    servesAccounts: computed(() => state.value?.mode === 'required'),
    /** The connection is not encrypted, and the reader is told so wherever they are. */
    unencrypted: computed(() => state.value?.mode === 'required' && state.value.transport === 'http'),
    principal: computed(() => state.value?.principal ?? null),
    signIn,
    signOut,
    dismissNotices: () => { notices.value = [] },
  }
}

/** For tests: forget what was read. */
export const resetAccessForTest = (): void => {
  state.value = null
  unreadable.value = false
  notices.value = []
  reading = null
}
