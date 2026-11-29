/**
 * A POSIX second — what the access surface answers every time in — as a reader sees it. In UTC, as the
 * application shows every other stamp (`ui/lib/lastModified.ts`): two administrators comparing when
 * something happened should read the same words.
 */

const DAY_SECONDS = 24 * 60 * 60

/** "2026-11-29 14:05", or "never". */
export const shownWhen = (seconds: number | null): string =>
  seconds === null ? 'never' : new Date(seconds * 1000).toISOString().slice(0, 16).replace('T', ' ')

/** "4 Dec 2026", or "none". */
export const shownDay = (seconds: number | null): string =>
  seconds === null
    ? 'none'
    : new Date(seconds * 1000).toLocaleDateString('en-GB', {
      day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
    })

/** The POSIX second a date field's value ("2026-12-04") names, at its start in UTC; null for none. */
export const dayToSeconds = (day: string): number | null => {
  const at = Date.parse(`${day}T00:00:00Z`)
  return Number.isNaN(at) ? null : at / 1000
}

/** A date field's value for a POSIX second; empty for none. */
export const secondsToDay = (seconds: number | null): string =>
  seconds === null ? '' : new Date(seconds * 1000).toISOString().slice(0, 10)

/** Whether `seconds` falls within the next `days` days after `now`. */
export const endsWithin = (seconds: number | null, now: number, days: number): boolean =>
  seconds !== null && seconds > now && seconds - now <= days * DAY_SECONDS

export const nowInSeconds = (): number => Math.floor(Date.now() / 1000)
