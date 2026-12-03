import { computed, ref } from 'vue'
import type { AccessNotice, AccessState, MaskCell } from '../../domain/schemas/access'
import { logIn, logOut, readAccessState } from '../../adapters/http/accessClient'
import { engagementBase } from '../../adapters/http/apiAddress'
import { ACCOUNT_ADDRESSES } from '../router/accountAddresses'
import { forgetTheReadersWork } from '../lib/applicationStorage'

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

/**
 * Read the access state again, as after a refusal: the roles it reports may have changed while the page
 * was open. A failure leaves the last answer standing.
 */
export const rereadAccess = async (): Promise<void> => {
  const read = await readAccessState().catch(() => null)
  if (read === null) return
  state.value = read
  reading = Promise.resolve(read)
}

/** Take `read` as the access state: what a change to the caller's own account answered with. */
export const adoptAccessState = (read: AccessState): void => {
  state.value = read
  reading = Promise.resolve(read)
}

/** How many actions the server has refused since the page loaded: the shell says so once per refusal. */
const refusals = ref(0)

/**
 * The server refused a state-changing request to `path` (403). The page re-reads what the caller may do
 * and redraws from it. A refusal of an administrative request is the administration page's own to
 * explain on the spot; any other is counted, and the shell shows it as one line.
 */
export const noteRefusal = (path: string): void => {
  void rereadAccess()
  if (!/\/admin\/api\//.test(path)) refusals.value += 1
}

export const LOGIN_PATH = '/login'
/** Where a link that sets a password leads; its secret is the address's fragment. */
export const SET_PASSWORD_PATH = '/access/set-password'
/** Where a reader replaces their own password. */
export const CHANGE_PASSWORD_PATH = ACCOUNT_ADDRESSES.password

/** Whether a reader in this state must log in before seeing anything but the login page. */
export const mustLogIn = (access: AccessState): boolean => access.mode === 'required' && !access.authenticated

/** Whether the reader's password was chosen by someone else, so that replacing it comes before anything. */
export const mustReplacePassword = (access: AccessState): boolean =>
  access.authenticated && access.principal?.password_change_required === true

/** Where an artifact lives, as the server's scope mask names it. */
export interface MaskPlace {
  readonly repository: string
  readonly space?: string | null
  readonly kind: string
}

const cellOf = (cells: readonly MaskCell[], place: MaskPlace): MaskCell | undefined =>
  cells.find((cell) =>
    cell.repository === place.repository && cell.space === (place.space ?? null) && cell.kind === place.kind
    && cell.type === '')

/**
 * Whether the server's mask permits `action` at `place`. False until the access state has been read,
 * and false for a place the mask does not name: a control is offered only on an answer, never on the
 * absence of one. The server decides every request again; this only keeps the page from offering what
 * would be refused.
 */
export const can = (action: 'read' | 'write', place: MaskPlace): boolean => {
  const cell = cellOf(state.value?.mask?.cells ?? [], place)
  return cell !== undefined && cell[action]
}

/** `can`, as a value a template follows when the access state is read again. */
export const useCan = (action: 'read' | 'write', place: () => MaskPlace) => computed(() => can(action, place()))

export const useAccess = () => {
  const signIn = async (login: string, password: string): Promise<void> => {
    const read = await logIn(login, password)
    state.value = read
    notices.value = read.notices
    reading = Promise.resolve(read)
  }

  /**
   * End the session, forget what the reader worked on in this browser (not their preferences), and reload at the
   * login page.
   */
  const signOut = async (): Promise<void> => {
    await logOut().catch(() => undefined)
    forgetTheReadersWork()
    window.location.assign(`${engagementBase()}${LOGIN_PATH}?reason=signed-out`)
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
    refusals,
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
  refusals.value = 0
  reading = null
}
