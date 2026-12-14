import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * The surfaces of promotion, review and take-back hold no native button: each is an `ActionButton`, which wears
 * the shared face and the one busy state. Owner walk 3 found "Remove 3 broken references" / "Cancel", the accept
 * dialog's choices and the notice's "Dismiss" / "Take back" as the browser's unstyled buttons with no spacing:
 * written as bare `<button>`s, or given the shared class in a component that never loaded its stylesheet.
 */
const SURFACES = [
  'ChangeNotices.vue', 'NoticeTakeBack.vue', 'BrokenReferenceCleanup.vue', 'AcceptChangesDialog.vue',
  'RejectChangesDialog.vue', 'ConfirmDialog.vue',
]

const templateOf = (file: string): string => {
  const source = readFileSync(resolve(__dirname, '..', file), 'utf8')
  return source.slice(source.indexOf('<template>'), source.lastIndexOf('</template>'))
}

describe('the buttons of promotion, review and take-back', () => {
  it.each(SURFACES)('%s draws every button as an ActionButton', (file) => {
    expect(templateOf(file)).not.toMatch(/<button[\s>]/)
  })
})
