#!/usr/bin/env node
/**
 * Generate or verify the committed OpenAPI-derived TypeScript: the types, and the summary of each
 * operation, which a page shows where it names an operation (the decision log).
 *
 *   node scripts/contracts.mjs check      # non-mutating: fails if the committed file is stale
 *   node scripts/contracts.mjs generate   # writes the committed file
 *
 * `check` is deliberately self-contained. It obtains the document **in-process** from the backend
 * application object, generates into a temporary directory, and compares — so it needs no running
 * server, and it writes nothing into the working tree. A pre-commit gate that required a server
 * started by a later gate could not run at the moment it exists to protect, and one that wrote
 * into the tree would make its own subject stale.
 */

import { execFileSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync, existsSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'

const GUI_ROOT = resolve(import.meta.dirname, '..')
const REPO_ROOT = resolve(GUI_ROOT, '..', '..')
const COMMITTED = join(GUI_ROOT, 'src', 'domain', 'schemas', 'openapi.generated.ts')
const SUMMARIES = join(GUI_ROOT, 'src', 'domain', 'schemas', 'operationSummaries.generated.ts')

const HEADER = `/**
 * Generated from the backend's OpenAPI document. Do not edit.
 *
 * Regenerate with \`npm run contracts:generate\`; \`npm run contracts:check\` fails when this file
 * and the backend disagree. This file is the *oracle* the hand-written effect schemas are verified
 * against — it is not a decoder, because it carries no runtime semantics.
 */
`

/** Room for the generated types, which passed the 1 MiB `execFileSync` holds by default (ENOBUFS). */
const MAX_OUTPUT = 64 * 1024 * 1024

const run = (command, args, options = {}) => execFileSync(
  command, args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'], maxBuffer: MAX_OUTPUT, ...options },
)

/** The OpenAPI document, straight from the application object. */
const dumpDocument = (destination) => {
  run('uv', ['run', 'tools/openapi/dump_openapi.py', destination], { cwd: REPO_ROOT })
}

const generateTypes = (documentPath) => {
  const output = run(
    'npx',
    // No `--enum`: a TypeScript enum is nominal, so a generated enum member is not
    // type-equal to the string literal a hand-written decoder produces, and the type-level
    // contract assertions could never hold. String literal unions compare structurally.
    ['--no-install', 'openapi-typescript', documentPath, '--alphabetize'],
    { cwd: GUI_ROOT },
  )
  return HEADER + output
}

const SUMMARIES_HEADER = `/**
 * Generated from the backend's OpenAPI document. Do not edit.
 *
 * Each operation's \`summary\`, by operation id: the words a page uses for an operation it names, such as
 * a decision of the log. Regenerated and checked with the types, by the same commands.
 */
`

const METHODS = ['get', 'put', 'post', 'delete', 'patch', 'options', 'head', 'trace']

/** Every operation's summary, by id, in id order; an operation without one is left out. */
const generateSummaries = (documentPath) => {
  const document = JSON.parse(readFileSync(documentPath, 'utf8'))
  const summaries = Object.values(document.paths ?? {})
    .flatMap((item) => METHODS.map((method) => item[method]).filter((operation) => operation !== undefined))
    .filter((operation) => typeof operation.operationId === 'string' && typeof operation.summary === 'string')
    .map((operation) => [operation.operationId, operation.summary])
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
  const rows = summaries.map(([id, summary]) => `  ${JSON.stringify(id)}: ${JSON.stringify(summary)},`)
  return `${SUMMARIES_HEADER}export const OPERATION_SUMMARIES: Readonly<Record<string, string>> = {\n${rows.join('\n')}\n}\n`
}

const withTempDirectory = (body) => {
  const directory = mkdtempSync(join(tmpdir(), 'arch-contracts-'))
  try {
    return body(directory)
  } finally {
    rmSync(directory, { recursive: true, force: true })
  }
}

const firstDifferenceLine = (expected, actual) => {
  const a = expected.split('\n')
  const b = actual.split('\n')
  for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
    if (a[i] !== b[i]) return { line: i + 1, committed: a[i] ?? '<end of file>', current: b[i] ?? '<end of file>' }
  }
  return null
}

const mode = process.argv[2]

if (mode !== 'check' && mode !== 'generate') {
  console.error('usage: contracts.mjs <check|generate>')
  process.exit(2)
}

/** Whether the committed `file` is `generated`; says what differs where it is not. */
const matches = (file, what, generated) => {
  if (!existsSync(file)) {
    console.error(`contracts: ${file} does not exist.\nRun \`npm run contracts:generate\` and commit the result.`)
    return false
  }
  const committed = readFileSync(file, 'utf8')
  if (committed === generated) {
    console.log(`contracts: committed ${what} match the backend`)
    return true
  }
  const difference = firstDifferenceLine(committed, generated)
  console.error(
    `contracts: the committed ${what} are stale.\n` +
      (difference
        ? `  first difference at line ${difference.line}\n` +
          `    committed: ${difference.committed}\n` +
          `    current:   ${difference.current}\n`
        : '') +
      'Run `npm run contracts:generate` and commit the result.',
  )
  return false
}

withTempDirectory((directory) => {
  const documentPath = join(directory, 'openapi.json')
  dumpDocument(documentPath)
  const outputs = [
    { file: COMMITTED, what: 'OpenAPI types', text: generateTypes(documentPath) },
    { file: SUMMARIES, what: 'operation summaries', text: generateSummaries(documentPath) },
  ]

  if (mode === 'generate') {
    for (const { file, text } of outputs) {
      mkdirSync(dirname(file), { recursive: true })
      writeFileSync(file, text, 'utf8')
      console.log(`contracts: wrote ${file}`)
    }
    return
  }

  const stale = outputs.filter(({ file, what, text }) => !matches(file, what, text))
  if (stale.length > 0) process.exit(1)
})
