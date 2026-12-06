/**
 * Where a reader goes after logging in: the in-app address they were sent to the login page from.
 *
 * Only a path of this application is accepted. The value comes from the query string, which anyone can
 * write into a link, so it is held to one rule, the same the backend holds a single sign-on's return to
 * (`oidc_client.safe_next`, over the cases in `tests/fixtures/return_paths.json`): it begins with one `/`,
 * and holds no backslash, no whitespace and no control character. A browser drops a tab or a line break
 * from an address before following it, so `/\t/host` would become `//host`, another site; whatever fails
 * the rule is answered with the home page instead of being followed.
 */
const FOREIGN = /[\\\s\p{Cc}]/u

export const isOwnPath = (path: string): boolean =>
  path.startsWith('/') && !path.startsWith('//') && !FOREIGN.test(path)

export const returnPathAfterLogin = (next: unknown): string => {
  if (typeof next !== 'string' || !isOwnPath(next)) return '/'
  return next.startsWith('/login') ? '/' : next
}
