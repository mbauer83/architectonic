/**
 * The latest-only rule for reads that can overlap: each read started takes a turn, and only the turn taken last may
 * apply its outcome. An earlier read that answers after a later one began is superseded — its answer, or its
 * failure, is discarded — so it cannot bring back what the later one replaced.
 */
export interface LatestOnly {
  /** Take a turn. The answer says, whenever it is asked, whether that turn is still the latest. */
  readonly begin: () => () => boolean
  /** Supersede every turn taken so far, as clearing what a read showed does. */
  readonly supersede: () => void
}

export const latestOnly = (): LatestOnly => {
  let latest = 0
  return {
    begin: () => {
      const turn = ++latest
      return () => turn === latest
    },
    supersede: () => { latest += 1 },
  }
}
