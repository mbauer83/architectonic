/**
 * What recording an occurrence judgement consists of, apart from the form that collects it.
 *
 * Occurrence is the only factor nobody can derive, so it is the one place a person's judgement
 * enters the matrix. Three rules hold throughout and are the reason this is separated out where they
 * can be asserted: **nothing may pre-fill the value**; **the justification is the author's own
 * sentence**, never seeded from the facts; and the judgement rests on the evidence rows its author
 * ticks, **none by default** — a judgement resting on operating experience alone is legitimate and
 * reads that way. Each ticked row travels with the digest it was read with, so the judgement stops
 * applying when that row's statement changes, and only then.
 */
import type { PageReading } from '../../adapters/http/pageWalk'
import type { FmeaEvidenceRow } from '../../domain/schemas/assurance-fmea'
import { decodeFactorsEvidence } from '../../domain/schemas/assurance-fmea'

export interface RecorderDraft {
  value: string
  justification: string
  /** The kinds of fact the judgement rests on, as ticked. */
  ticked: string[]
}

export interface FactorRequestBody {
  factor: 'occurrence'
  value: string
  justification: string
  cited_facts: Record<string, string>
}

/** The starting state of the form: no value, no rationale, nothing ticked.
 *
 * Every empty field is the point. A selected member would read as the tool's opinion, a seeded
 * rationale as agreement with the tool, and a ticked row as a reliance nobody chose. */
export function initialDraft(): RecorderDraft {
  return { value: '', justification: '', ticked: [] }
}

/** How the page walk reads a failure mode's factor answers: each one's instances, and the cursor its
 *  evidence continues from. The answer is one failure mode whose evidence is the page, so the cursor
 *  is the evidence's and not the answer's own. The rows are whole on every page; `keepRows` is handed
 *  them from each, so one walk reads both. */
export function evidencePages(keepRows: (rows: readonly FmeaEvidenceRow[]) => void): PageReading<string, unknown> {
  return {
    itemsOf: (answer) => {
      const page = decodeFactorsEvidence(answer)
      keepRows(page.rows)
      return instanceLines(page.lines)
    },
    cursorOf: (answer) => decodeFactorsEvidence(answer).nextCursor,
  }
}

/** The instances behind the rows, one per line, without their list markers. */
export function instanceLines(lines: string): string[] {
  return lines
    .split('\n')
    .map((line) => line.replace(/^-\s*/, '').trim())
    .filter((line) => line.length > 0)
}

/** Whether the judgement can be sent: a value and a rationale. Ticking is optional.
 *
 * Both are required by the backend — a priority band with no stated reason is the one that gets
 * argued about in a review and cannot be defended. Who made the judgement is not asked: the server
 * records it. Checked here too so the button is disabled rather than the submission rejected. */
export function isSubmittable(draft: RecorderDraft): boolean {
  return draft.value !== '' && draft.justification.trim().length > 0
}

/** The judgement itself: each ticked row's kind with the digest it was read with. No `node_id`: the
 *  failure mode is the address it is posted to. */
export function factorRequestBody(rows: readonly FmeaEvidenceRow[], draft: RecorderDraft): FactorRequestBody {
  const ticked = new Set(draft.ticked)
  return {
    factor: 'occurrence',
    value: draft.value,
    justification: draft.justification,
    cited_facts: Object.fromEntries(rows.filter((row) => ticked.has(row.kind)).map((row) => [row.kind, row.digest])),
  }
}

/** What to tell the person when the judgement was not recorded.
 *
 * A locked store is named as such rather than reported as a failure, because it is a state they can
 * do something about; the backend's own field messages are preferred over any restatement here. */
export function recorderErrorMessage(
  status: number,
  body: { errors?: { message: string }[] } | null,
): string {
  if (status === 423) return 'The assurance store is locked. Unlock it and try again.'
  const stated = body?.errors?.map((e) => e.message).filter((m) => m.length > 0) ?? []
  if (stated.length) return stated.join('; ')
  return 'The judgement was not recorded.'
}
