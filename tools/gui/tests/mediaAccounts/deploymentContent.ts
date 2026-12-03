/**
 * What the figures of a deployment with accounts show: a few people, a group, spaces and the roles held
 * on them, made in the run's own throwaway deployment before anything is shot.
 *
 * The fixture backend starts with one system administrator and nothing else, and a roles matrix with no
 * row, or a token form with no space to narrow to, is a figure of an empty page. Everything is made
 * through the administration API the pages themselves call, as the signed-in administrator.
 */
import { expect, type Page } from '@playwright/test'

export const engagements = (): string[] => (process.env.E2E_ACCOUNTS_ENGAGEMENTS ?? '').split(',')

/** The space roles are given on, and a second one a token can be narrowed past. */
export const SPACE = 'payments'
export const SECOND_SPACE = 'storefront'

/** In the first engagement: the address its pages and its administration API are under. */
export const inTheFirst = (path: string): string => `/e/${engagements()[0]}${path}`

interface Answer { readonly status: number, readonly body: string }

/** A request the page makes as its signed-in administrator, through the application's own `fetch`. */
const asThePage = (page: Page, method: string, path: string, body?: unknown): Promise<Answer> =>
  page.evaluate(async ({ verb, asked, sent }) => {
    const response = await fetch(asked, {
      method: verb, headers: { 'Content-Type': 'application/json' },
      body: sent === undefined ? undefined : JSON.stringify(sent),
    })
    return { status: response.status, body: await response.text() }
  }, { verb: method, asked: path, sent: body })

/** The identifier of what a successful request made. */
const made = async (page: Page, path: string, body: unknown): Promise<string> => {
  const answer = await asThePage(page, 'POST', inTheFirst(path), body)
  expect(answer.status, `${path}: ${answer.body}`).toBeLessThan(300)
  return (JSON.parse(answer.body) as { id: string }).id
}

const role = (subjectKind: 'account' | 'group', subjectId: string, name: string, place: {
  on?: 'engagement' | 'deployment', space?: string,
} = {}) => ({
  kind: 'assign_role', on: place.on ?? 'engagement', space: place.space ?? null, role: name,
  subject_kind: subjectKind, subject_id: subjectId,
})

/** The administrator's own account. */
export const administratorId = async (page: Page): Promise<string> =>
  (JSON.parse((await asThePage(page, 'GET', '/api/access/me')).body) as { principal: { id: string } }).principal.id

export const changeAccess = async (page: Page, changes: readonly unknown[]): Promise<void> => {
  const answer = await asThePage(page, 'POST', inTheFirst('/admin/api/access/changes'), { changes })
  expect(answer.status, answer.body).toBe(200)
}

/** Let the store be read over this run's plain HTTP up to `level`; null is the deployment's default. */
export const serveAssuranceUpTo = async (page: Page, level: string | null): Promise<void> => {
  const answer = await asThePage(page, 'PUT', inTheFirst('/admin/api/access/assurance-transport'), { level })
  expect(answer.status, answer.body).toBe(200)
}

export const clearance = (accountId: string, level: string) => role('account', accountId, level, { on: 'deployment' })

/** A space of the first engagement holding one of its content groups; a group is in one space at most. */
export const makeSpace = async (page: Page, name: string, kind: 'entity' | 'diagram' | 'document'): Promise<void> => {
  await made(page, '/admin/api/spaces', {
    name, description: '', members: [{ engagement: engagements()[0], kind, group: 'uncategorized' }],
  })
}

/** People, a group, a space, and roles on the engagement, on the space and in every engagement. */
export const populate = async (page: Page): Promise<void> => {
  const account = (login: string, displayName: string): Promise<string> =>
    made(page, '/admin/api/access/accounts', { login, display_name: displayName })
  const [lea, jonas, mira] = [
    await account('lea.roth@example.org', 'Lea Roth'),
    await account('jonas.weber@example.org', 'Jonas Weber'),
    await account('mira.okafor@example.org', 'Mira Okafor'),
  ]
  const architects = await made(page, '/admin/api/access/groups', { name: 'Architects', scope: 'engagement' })
  await makeSpace(page, SPACE, 'entity')
  await changeAccess(page, [
    { kind: 'add_member', group_id: architects, account_id: lea },
    role('group', architects, 'writer'),
    role('account', lea, 'admin'),
    role('account', jonas, 'writer', { space: SPACE }),
    role('account', mira, 'reader', { on: 'deployment' }),
  ])
}
