/**
 * Two texts compared line by line: which lines only the first has, which only the second, and which
 * both, in order — the longest common subsequence of their lines. For texts of a few hundred lines,
 * such as a policy set; the table is lines × lines.
 */

export type LineChange =
  | { readonly kind: 'same', readonly line: string }
  | { readonly kind: 'removed', readonly line: string }
  | { readonly kind: 'added', readonly line: string }

export const lineDiff = (before: string, after: string): readonly LineChange[] => {
  const a = before.split('\n')
  const b = after.split('\n')
  // common[i][j]: the length of the longest common subsequence of a[i..] and b[j..].
  const common = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0))
  for (let i = a.length - 1; i >= 0; i -= 1) {
    for (let j = b.length - 1; j >= 0; j -= 1) {
      const row = common[i]
      if (row === undefined) continue
      row[j] = a[i] === b[j]
        ? (common[i + 1]?.[j + 1] ?? 0) + 1
        : Math.max(common[i + 1]?.[j] ?? 0, row[j + 1] ?? 0)
    }
  }
  const changes: LineChange[] = []
  let i = 0
  let j = 0
  while (i < a.length || j < b.length) {
    const left = a[i]
    const right = b[j]
    if (left !== undefined && right !== undefined && left === right) {
      changes.push({ kind: 'same', line: left })
      i += 1
      j += 1
    } else if (right === undefined || (left !== undefined && (common[i + 1]?.[j] ?? 0) >= (common[i]?.[j + 1] ?? 0))) {
      changes.push({ kind: 'removed', line: left ?? '' })
      i += 1
    } else {
      changes.push({ kind: 'added', line: right })
      j += 1
    }
  }
  return changes
}
