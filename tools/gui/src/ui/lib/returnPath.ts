/**
 * Where a reader goes after logging in: the in-app address they were sent to the login page from.
 *
 * Only a path of this application is accepted. The value comes from the query string, which anyone can
 * write into a link, so an absolute URL, a scheme-relative `//host` or a backslash variant of one is
 * answered with the home page instead of being followed.
 */
export const returnPathAfterLogin = (next: unknown): string => {
  if (typeof next !== 'string' || !next.startsWith('/') || next.startsWith('//') || next.includes('\\')) return '/'
  return next.startsWith('/login') ? '/' : next
}
