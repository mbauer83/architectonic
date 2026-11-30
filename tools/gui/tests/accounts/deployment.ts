/**
 * The deployment this run's specs address: its origin and its first system administrator, as `startBackend.ts` left
 * them in the environment.
 */
import { test as base, expect, type Page } from '@playwright/test'

const stated = (name: string): string => {
  const value = process.env[name]
  if (!value) throw new Error(`${name} is not set: this spec runs under playwright.accounts.config.ts`)
  return value
}

export const administrator = () => ({ login: stated('E2E_ACCOUNTS_LOGIN'), password: stated('E2E_ACCOUNTS_PASSWORD') })

export const test = base.extend({
  // eslint-disable-next-line no-empty-pattern -- Playwright's fixture signature
  baseURL: async ({}, use) => { await use(stated('E2E_ACCOUNTS_ORIGIN')) },
})

export { expect }

export const logIn = async (page: Page, login = administrator().login, password = administrator().password): Promise<void> => {
  await page.goto('/login')
  await page.getByLabel('E-mail').fill(login)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

/** Signed in and arrived: a spec that goes on to another address must not race the session cookie. */
export const signedIn = async (page: Page): Promise<void> => {
  await logIn(page)
  await page.getByTestId('account-control').waitFor()
}

/** The account control at the right of the navigation bar: there while someone is signed in. */
export const accountControl = (page: Page) => page.getByTestId('account-control')

/** Open the account menu and choose `entry` in it. */
export const chooseInAccountMenu = async (page: Page, entry: string | RegExp): Promise<void> => {
  await accountControl(page).getByRole('button').first().click()
  await page.getByRole('menuitem', { name: entry }).click()
}

export const signOut = (page: Page): Promise<void> => chooseInAccountMenu(page, 'Sign out')

export interface Answer {
  readonly status: number
  readonly headers: Readonly<Record<string, string>>
  readonly body: string
}

/**
 * A GET made by the page itself, and what came back.
 *
 * Not `page.request`: that client runs in Node, which does not know the deployment's host name — only
 * the browser is told where it resolves. And not `fetch`: the application wraps it, and its wrapper
 * leaves for the login page on a 401, which is the answer some of these tests are looking for.
 */
export const getFromThePage = (
  page: Page, path: string, options: { bearer?: string } = {},
): Promise<Answer> =>
  page.evaluate(({ path: asked, bearer }) => new Promise<Answer>((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('GET', asked)
    // With a token the cookie must stay behind: the question is what the token alone is admitted as.
    request.withCredentials = bearer === undefined
    if (bearer !== undefined) request.setRequestHeader('Authorization', `Bearer ${bearer}`)
    request.onerror = () => reject(new Error(`GET ${asked} failed`))
    request.onload = () => {
      const headers: Record<string, string> = {}
      for (const line of request.getAllResponseHeaders().trim().split(/[\r\n]+/)) {
        const [name, ...rest] = line.split(': ')
        if (name) headers[name.toLowerCase()] = rest.join(': ')
      }
      resolve({ status: request.status, headers, body: request.responseText })
    }
    request.send()
  }), { path, bearer: options.bearer })

/**
 * A picture of the page as it stands, for a person to look at: under `E2E_SHOTS_DIR` when it is set,
 * which outlives the run's own results folder, otherwise beside them.
 */
export const shot = (page: Page, name: string): Promise<Buffer> =>
  page.screenshot({ path: `${process.env.E2E_SHOTS_DIR ?? 'test-results/shots'}/${name}.png` })
