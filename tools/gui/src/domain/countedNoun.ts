/**
 * A count with its noun, in the number the count calls for: "1 change", "2 changes", "0 changes".
 *
 * The one place a count is worded. It was written out beside each sentence that needed it — fourteen times —
 * and the sentences written without one read "1 changes were rejected".
 */
export const counted = (count: number, one: string, many = `${one}s`): string => `${count} ${count === 1 ? one : many}`
