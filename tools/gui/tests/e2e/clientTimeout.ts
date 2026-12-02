import { readFileSync } from 'node:fs'

/**
 * How long the application's own HTTP client lets an operation take, for a spec waiting on its answer.
 *
 * A spec that waits on a server operation with Playwright's default five seconds is asserting a budget
 * nobody decided: the client gives that operation its timeout class's budget, and an operation that
 * legitimately takes a few seconds (a dry run stages and verifies what it would write) then fails the
 * spec on a busy machine while the product would still be waiting for it.
 *
 * Read from the generated timeout-policy document, as the Vite config reads it: the specs are a
 * different TypeScript program from the application, and the document is the data both share. A route
 * template is in the class that lists it, and in `default` when none does — the client's own reading.
 */
type TimeoutPolicy = {
  budgetMs: Record<string, number | null>
  templates: Record<string, readonly string[]>
}

const policy = JSON.parse(
  readFileSync(new URL('../../src/adapters/http/routeTimeoutPolicy.json', import.meta.url), 'utf8'),
) as TimeoutPolicy

/** The client's abort budget for an operation addressed by its route template (`{param}` spelling). */
export const clientBudgetMs = (template: string): number => {
  const timeoutClass =
    Object.entries(policy.templates).find(([, templates]) => templates.includes(template))?.[0] ?? 'default'
  const budget = policy.budgetMs[timeoutClass]
  if (budget == null) throw new Error(`${template} is a stream: no answer to wait for`)
  return budget
}
