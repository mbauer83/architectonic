import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * The application has one button: the `.btn` face, painted once in `styles/buttons.css`, and `ActionButton`, which
 * wears it and adds the one busy state for an act that waits on the server.
 *
 * Owner walk 3 found the promotion, review and take-back buttons drawn as the browser's own, unstyled and unspaced;
 * after that, 38 components still wore `btn` with a face of their own or none: `btn-sm`, `btn-primary` and
 * `btn-plain` that only some stylesheets defined, eleven local copies of `.btn` in as many colours and sizes, and
 * a save with a spinner of its own beside the button that started it.
 */
const SRC = join(import.meta.dirname, '..', '..', '..')
const HOME = 'ui/styles/buttons.css'
/** The busy state's own additions to the face: where it is under way, the button lays out its ring and words. */
const BUSY_STATE = 'ui/components/ActionButton.vue'
const MODIFIERS = new Set(['btn--primary', 'btn--danger', 'btn--small', 'btn--link'])

/** The surfaces of promotion, review and take-back, which hold no native button at all. */
const PROMOTION_AND_REVIEW = [
  'ChangeNotices.vue', 'NoticeTakeBack.vue', 'BrokenReferenceCleanup.vue', 'AcceptChangesDialog.vue',
  'RejectChangesDialog.vue', 'ConfirmDialog.vue',
]

const files = (dir: string, pattern: RegExp): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
  const path = join(dir, entry.name)
  if (entry.isDirectory()) return files(path, pattern)
  return pattern.test(entry.name) ? [path] : []
})
const named = (path: string): string => relative(SRC, path).replaceAll('\\', '/')

const templateOf = (path: string): string => {
  const source = readFileSync(path, 'utf8')
  return source.slice(source.indexOf('<template>'), source.lastIndexOf('</template>'))
}

/** The style a file carries: a stylesheet whole, a component's `<style>` blocks; without comments. */
const styleOf = (path: string): string => {
  const text = readFileSync(path, 'utf8')
  const css = path.endsWith('.css') ? text : [...text.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join('\n')
  return css.replace(/\/\*[\s\S]*?\*\//g, '')
}

/** Each element's static class list, with the tag and the rest of its opening tag. */
const elements = (template: string) => [...template.matchAll(/<([\w-]+)\b((?:[^>"]|"[^"]*")*)>/g)].map((m) => ({
  tag: m[1],
  opening: m[2],
  classes: (/(?<![:\w-])class="([^"]*)"/.exec(m[2])?.[1] ?? '').split(/\s+/).filter(Boolean),
}))

/** Where a stylesheet places a button rather than paints it: its margins, its share of a row, its height in one. */
const PLACING = /^(margin(-\w+)?|flex(-\w+)?|align-self|justify-self|order|min-height|min-width|width|grid-\w+)$/

const paintedButtons = (path: string): string[] => [...styleOf(path).matchAll(/([^{}]+)\{([^{}]*)\}/g)].flatMap((rule) => {
  const selector = rule[1].trim()
  if (!/\.btn(--[\w-]+)?(?![\w-])/.test(selector)) return []
  const properties = rule[2].split(';').map((one) => one.split(':')[0].trim()).filter(Boolean)
  return properties.some((property) => !PLACING.test(property)) ? [`${named(path)}: ${selector}`] : []
})

/**
 * Native buttons with no class at all, and why each keeps a face of its own. A bare `<button>` was the browser's
 * own button wherever its component forgot to paint one — "Confirm and save" on the diagram editor was one — and
 * the face check above could not see it, having no class to read. An act wears `.btn` or is an `ActionButton`.
 */
const BARE_BY_REASON: Record<string, string> = {
  'ui/components/PermittedButton.vue': 'the permission wrapper: its face is the class its caller passes through',
  'ui/components/DiagramMemberPicker.vue': 'the picker\'s rows, pressed or dragged to add, with the picker\'s row face',
  'ui/components/DiagramViewportControls.vue': 'the viewport\'s zoom glyphs, one cluster painted over the canvas',
  'ui/components/ReadingReachControl.vue': 'a segmented reach choice, its segments painted as one control',
}

const bareButtons = (path: string): number => elements(templateOf(path))
  .filter(({ tag, opening }) => tag === 'button' && !/(?<![\w-])(?::|v-bind:)?class=/.test(opening)).length

describe('the application\'s button', () => {
  it('is never a bare <button> in a view or a dialog, unless its own face is stated with a reason', () => {
    const bare = files(join(SRC, 'ui'), /\.vue$/)
      .filter((path) => bareButtons(path) > 0 && BARE_BY_REASON[named(path)] === undefined)
      .map((path) => `${named(path)}: ${bareButtons(path)} without a class`)
    expect(bare).toEqual([])
    const stale = Object.keys(BARE_BY_REASON).filter((path) => bareButtons(join(SRC, path)) === 0)
    expect(stale).toEqual([])
  })

  it('is painted in one stylesheet, and placed, never painted, anywhere else', () => {
    const painted = files(SRC, /\.(css|vue)$/)
      .filter((path) => ![HOME, BUSY_STATE].includes(named(path)))
      .flatMap(paintedButtons)
    expect(painted).toEqual([])
    expect(paintedButtons(join(SRC, HOME))).not.toEqual([])
  })

  it('is worn with the modifiers that stylesheet defines, and no other', () => {
    const undefinedFaces = files(SRC, /\.vue$/).flatMap((path) => elements(templateOf(path))
      .filter(({ classes }) => classes.some((one) => one === 'btn' || one.startsWith('btn--')))
      .flatMap(({ classes }) => [
        ...classes.filter((one) => one.startsWith('btn') && one !== 'btn' && !MODIFIERS.has(one)),
        ...(classes.includes('btn') ? [] : ['a modifier without btn']),
      ].map((one) => `${named(path)}: ${one}`)))
    expect(undefinedFaces).toEqual([])
  })

  it('says an act is under way through ActionButton, never through a label of its own', () => {
    const ownWorkingLabels = files(SRC, /\.vue$/).flatMap((path) => [
      ...templateOf(path).matchAll(/<(button|a|RouterLink)\b((?:[^>"]|"[^"]*")*)>([\s\S]*?)<\/\1>/g),
    ].filter((m) => /(?<![:\w-])class="(?:[^"]*\s)?btn(?:\s[^"]*)?"/.test(m[2]) && /'[\w ]*ing…'/.test(m[3]))
      .map((m) => `${named(path)}: ${m[3].trim()}`))
    expect(ownWorkingLabels).toEqual([])
  })

  it('is an ActionButton given its operation where it writes, not a PermittedButton wearing the face', () => {
    const facedPermitted = files(SRC, /\.vue$/).flatMap((path) => elements(templateOf(path))
      .filter(({ tag, classes }) => tag === 'PermittedButton' && classes.includes('btn'))
      .map(() => named(path)))
    expect(facedPermitted).toEqual([])
  })

  it.each(PROMOTION_AND_REVIEW)('%s draws every button as an ActionButton', (file) => {
    expect(templateOf(join(SRC, 'ui', 'components', file))).not.toMatch(/<button[\s>]/)
  })
})
