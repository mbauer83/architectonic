/**
 * What a form that sets a password says before it asks the server: the two entries must be the same.
 * Everything about what makes a password acceptable is the server's to say, in its own words.
 */
export const repeatedPasswordProblem = (password: string, repeated: string): string | null =>
  password === repeated ? null : 'The two entries are not the same.'
