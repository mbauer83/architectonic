import { Cause, Either, Runtime, Schema } from 'effect'
import { type ErrorBody, ErrorBodySchema } from '../../domain/schemas/errors'
import { drawnByHandDetails } from '../../domain/schemas/errorDetails'
import { type RefusedAttempt, drawnByHandSentence } from '../../domain/handDrawnRefusal'
import type { VerificationSeverity, WriteVerification } from '../../domain/schemas/write-results'
import { isRecord } from '../../domain/records'
import { NetworkError } from '../../domain'

/** What a rejected `Effect.runPromise` failed with: the error itself, not the fiber's wrapper round it. */
export const failureOf = (rejected: unknown): unknown =>
  Runtime.isFiberFailure(rejected) ? Cause.squash(rejected[Runtime.FiberFailureCauseId]) : rejected

/** Whether *rejected* is the server refusing a write that was based on an outdated read (409). */
export const isConflict = (rejected: unknown): boolean => {
  const failure = failureOf(rejected)
  return failure instanceof NetworkError && failure.status === 409
}


/** The raw JSON text a failed `fetch` call's body carries, whichever adapter shape wraps
 * it — an `Error`-like value's `.message` (the network adapter's convention: the response
 * body text, not a human sentence) or a bare string. `null` for anything else (a real
 * thrown `Error` with prose, a plain object, ...). */
const rawResponseText = (error: unknown): string | null => {
  if (typeof error === 'string') return error
  if (error instanceof Error && error.message) return error.message
  return null
}

/**
 * The typed error envelope a failed request carried, decoded — or null when it carried none.
 *
 * The transport throws the raw response body as an `Error`'s `.message`, so the envelope is already
 * in hand; this decodes it with the same schema the contract assertions hold against the generated
 * OpenAPI types. Callers use it to branch on `code` and read `details`, which is the whole reason
 * the server sends a code instead of a sentence.
 */
export const readApiErrorBody = (error: unknown): ErrorBody | null => {
  const raw = rawResponseText(error)
  if (raw === null) return null
  try {
    const parsed = JSON.parse(raw) as unknown
    if (!isRecord(parsed)) return null
    const decoded = Schema.decodeUnknownEither(ErrorBodySchema)(parsed.detail)
    return Either.isRight(decoded) ? decoded.right : null
  } catch {
    return null
  }
}

/** A typed failure's sentence: the server's, except where the editor has words of its own for the code — a
 * refusal over a picture drawn by hand is written for a caller that states the request (B200 5.7). */
const worded = (body: ErrorBody, attempt: RefusedAttempt = 'save'): string => {
  const byHand = drawnByHandDetails(body)
  return byHand === null ? body.message : drawnByHandSentence(byHand, attempt)
}

/** The sentence for a failed step of an editing session that was tried and not made, as `formatEffectError`
 * gives a failed save's. */
export const formatRefusedChange = (e: unknown): string => {
  const body = readApiErrorBody(e)
  return body !== null && body.code === 'drawn_by_hand' ? worded(body, 'change') : formatEffectError(e)
}

export const readErrorMessage = (error: unknown): string => {
  // The envelope first: `detail` is an *object* on every typed error this surface sends, so the
  // string-`detail` unwrap below never matched and the raw JSON body was returned verbatim — which
  // is what a user saw under "Execution failed" for a malformed viewpoint query.
  const body = readApiErrorBody(error)
  if (body !== null) return worded(body)
  const raw = rawResponseText(error)
  if (raw !== null) {
    // The network adapters throw the raw HTTP response body text as an Error's `.message`
    // (not prose) — try to unwrap a FastAPI `{"detail": "..."}` envelope before falling
    // back to the raw text verbatim, so a real error still reads like an error.
    try {
      const parsed = JSON.parse(raw) as unknown
      if (isRecord(parsed)) {
        const detail = parsed.detail
        if (typeof detail === 'string' && detail) return detail
        // An object `detail` that is not the envelope — a surface not yet on it, or an envelope from a
        // newer server this client cannot decode. Its `message` is still prose a person can read, and
        // the alternative is putting a JSON blob on the screen.
        if (isRecord(detail) && typeof detail.message === 'string' && detail.message) return detail.message
      }
    } catch {
      /* not JSON (a real thrown Error's own prose message) — use it as-is below */
    }
    return raw
  }
  if (isRecord(error)) {
    const detail = error.detail
    if (typeof detail === 'string' && detail) {
      return detail
    }
  }
  return String(error)
}

/**
 * The verification report's issues as display lines.
 *
 * Took `unknown` and re-derived the shape a field at a time, because the server's `verification` was
 * an undeclared object — the decoder could promise nothing, so every reader checked everything. It is
 * `WriteVerificationSchema` now, and the only case left to handle is a mutation that carries no report.
 */
export const collectVerificationIssues = (
  verification: WriteVerification | null | undefined,
): string[] =>
  (verification?.issues ?? []).flatMap((issue) =>
    issue.code || issue.message
      ? [issue.code ? `${issue.code}: ${issue.message}` : issue.message]
      : [],
  )

export const hasVerificationErrors = (
  verification: WriteVerification | null | undefined,
): boolean => {
  if (verification === null || verification === undefined) {
    return false
  }
  // `valid` is the verifier's own verdict; a warning-only report is invalid to a preview that must
  // decide whether to offer the write, so a warning counts either way. Advice never does.
  return !verification.valid || verification.issues.some((issue) => holdsBackAPreview(issue.severity))
}

/** Whether a finding of *severity* stops a preview from offering the write. Exhaustive by type. */
export const holdsBackAPreview = (severity: VerificationSeverity): boolean => {
  switch (severity) {
    case 'error':
    case 'warning':
      return true
    case 'advice':
      return false
    default:
      return unreachableSeverity(severity)
  }
}

const unreachableSeverity = (severity: never): never => {
  throw new Error(`unknown verification severity: ${String(severity)}`)
}

export const formatEffectError = (e: unknown): string => {
  if (isRecord(e) && e._tag === 'NotFoundError' && typeof e.id === 'string') {
    return `Not found: ${e.id}`
  }
  return readErrorMessage(e)
}

/**
 * A failed response's message, read from the shared error envelope.
 *
 * Every REST failure answers `{"detail": {code, message, details, request_id}}`, and a rejected
 * write carries its field errors in `details.field_errors`. Joining them beats showing "HTTP 422":
 * the point of the typed envelope is that a form can point at the field that failed.
 *
 * Takes an already-parsed body rather than a thrown error, for the components that call `fetch`
 * directly — `readApiErrorBody` is the Effect-adapter path to the same envelope.
 */
export const describeEnvelope = (body: Record<string, unknown>, status: number): string => {
  const detail = body.detail
  if (typeof detail !== 'object' || detail === null) return `HTTP ${status}`
  const { message, details } = detail as { message?: unknown; details?: unknown }
  const fieldErrors =
    typeof details === 'object' && details !== null && 'field_errors' in details
      ? (details as { field_errors: { field: string; message: string }[] }).field_errors
      : null
  if (fieldErrors && fieldErrors.length > 0) {
    return fieldErrors.map((e) => `${e.field}: ${e.message}`).join('; ')
  }
  return typeof message === 'string' && message ? message : `HTTP ${status}`
}
