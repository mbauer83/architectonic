import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import globals from 'globals'
import tseslint from 'typescript-eslint'
import vueParser from 'vue-eslint-parser'

export default tseslint.config(
  {
    ignores: ['dist/**', 'coverage/**', 'coverage-e2e/**', '.nyc_output/**'],
  },
  {
    files: ['**/*.ts'],
    extends: [js.configs.recommended, ...tseslint.configs.recommendedTypeChecked],
    languageOptions: {
      parser: tseslint.parser,
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.browser,
      },
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      '@typescript-eslint/no-unused-expressions': ['error', { allowTernary: true }],
    },
  },
  {
    files: ['**/*.vue'],
    extends: [
      js.configs.recommended,
      ...tseslint.configs.recommendedTypeChecked,
      ...pluginVue.configs['flat/recommended'],
    ],
    languageOptions: {
      parser: vueParser,
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.browser,
      },
      parserOptions: {
        parser: tseslint.parser,
        extraFileExtensions: ['.vue'],
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      'vue/multi-word-component-names': 'off',
      '@typescript-eslint/no-unused-expressions': ['error', { allowTernary: true }],
    },
  },
  {
    files: [
      'src/ui/components/ArchimateTypeGlyph.vue',
      'src/ui/components/CanvasKindGlyph.vue',
      'src/ui/components/StructureCanvasEditor.vue',
      'src/ui/components/AssuranceDiagramPanel.vue',
      'src/ui/components/DiagramEntitySidebar.vue',
      'src/ui/components/DiagramMatrixView.vue',
      'src/ui/components/GraphCanvas.vue',
      'src/ui/components/GraphCanvasNode.vue',
      'src/ui/components/MarkdownEditor.vue',
      'src/ui/components/SidebarEntityEditor.vue',
      'src/ui/views/CreateMatrixView.vue',
      'src/ui/views/DiagramDetailView.vue',
      'src/ui/views/DocumentDetailView.vue',
      'src/ui/views/EditDiagramView.vue',
      'src/ui/views/EditMatrixView.vue',
      'src/ui/views/EntityDetailView.vue',
      'src/ui/views/GraphExploreView.vue',
      'src/ui/views/ViewpointDiagramView.vue',
    ],
    rules: {
      'vue/no-v-html': 'off',
    },
  },
  {
    files: ['**/*.js'],
    extends: [js.configs.recommended],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.browser,
      },
    },
  },
  {
    // Runs in Node. Resolved through `tsconfig.node.json`, which the app tsconfig references —
    // that reference is what lets the project service find this file at all.
    files: ['vite.config.ts'],
    languageOptions: {
      globals: {
        ...globals.node,
      },
    },
  },
  {
    // E2E test infra (Playwright). Runs in Node, with browser-context callbacks for
    // addInitScript/evaluate. Type-aware linting is not needed here and the files live
    // outside the app tsconfig the project service loads, so disable it for these paths.
    files: ['playwright.config.ts', 'tests/**/*.ts'],
    extends: [tseslint.configs.disableTypeChecked],
    languageOptions: {
      parserOptions: { projectService: false, project: false },
      globals: {
        ...globals.node,
        ...globals.browser,
      },
    },
  },
  {
    // Layering: the inward-facing halves of the app may not reach into the Vue delivery layer.
    //
    // `domain/` is the model and its grammars; `adapters/` and `ports/` are how it reaches the
    // outside. `ui/` is one particular delivery mechanism over all of them, so a dependency pointing
    // that way is backwards — and it does not stay harmless. Three HTTP adapters imported the Vue
    // router's identifier encoder, which refuses ids colliding with a *GUI* collection literal
    // (`new`, `edit`, `groups`); the REST surface spells none of those beside an identifier, so they
    // had inherited a rule that was not about them. The encoding now lives in
    // `domain/identitySegments` and the guard stayed with the router that owns the collision.
    files: ['src/domain/**/*.ts', 'src/adapters/**/*.ts', 'src/ports/**/*.ts'],
    rules: {
      'no-restricted-imports': ['error', {
        patterns: [{
          group: ['**/ui/**'],
          message:
            'domain/, adapters/ and ports/ must not import from ui/ — ui is a delivery layer over '
            + 'them. Move the shared part inward (see domain/identitySegments) rather than reaching out.',
        }],
      }],
    },
  },
  {
    // Destructuring a key away is how you omit one, and the binding it needs is unused by
    // construction: `const { baseline_standing: _dropped, ...without } = row` says "this row minus
    // that field" in the language's own terms. `ignoreRestSiblings` is the option the rule provides
    // for exactly that shape, and it is what typescript-eslint's own recommended configuration sets.
    // Declared here rather than worked around per site, because the alternatives are a cast or a
    // `delete` — both worse than the idiom they would replace.
    files: ['**/*.ts', '**/*.vue'],
    rules: {
      '@typescript-eslint/no-unused-vars': ['error', { ignoreRestSiblings: true }],
    },
  },
  {
    // `navigator.clipboard` exists only over HTTPS or on localhost; an intranet installation served over
    // plain HTTP has none, and a direct call throws. Every copy goes through `ui/lib/clipboard.ts`.
    files: ['src/**/*.ts', 'src/**/*.vue'],
    ignores: ['src/ui/lib/clipboard.ts', 'src/**/*.test.ts'],
    rules: {
      'no-restricted-properties': ['error', {
        object: 'navigator', property: 'clipboard', message: 'Copy through copyText() in ui/lib/clipboard.ts.',
      }],
    },
  },
  {
    // An address of the backend is made in one place, `adapters/http/apiAddress.ts`, which puts the
    // page's engagement in front of it (`/e/<engagement>/api/…`). A module that writes `/api/…` itself
    // reaches the backend without the engagement — which works on an installation with one engagement
    // and reads another engagement's content, or nothing, on one with several. So the literal is refused
    // everywhere but where it is handed to `apiUrl`, and in the adapter that builds addresses.
    files: ['src/**/*.ts', 'src/**/*.vue'],
    ignores: [
      'src/adapters/http/**', 'src/**/*.test.ts', 'src/**/*.test-d.ts', 'src/**/__tests__/**',
      'src/domain/schemas/openapi.generated.ts',
    ],
    rules: {
      'no-restricted-syntax': ['error',
        {
          selector:
            ':not(CallExpression[callee.name="apiUrl"]) > Literal[value=/^\\/(admin\\/)?api(\\/|$)/]',
          message: 'Reach the backend through apiUrl() (adapters/http/apiAddress.ts), which carries the engagement.',
        },
        {
          selector:
            ':not(CallExpression[callee.name="apiUrl"]) > TemplateLiteral'
            + ' > TemplateElement:first-child[value.raw=/^\\/(admin\\/)?api\\//]',
          message: 'Reach the backend through apiUrl() (adapters/http/apiAddress.ts), which carries the engagement.',
        },
      ],
    },
  },
  {
    // This config file itself runs in Node (env-gated fast tier below reads process.env).
    files: ['eslint.config.js'],
    languageOptions: {
      globals: {
        ...globals.node,
      },
    },
  },
  // Fast tier (`npm run lint:fast`, LINT_TYPED=0): disables type-aware rules so that
  // ESLint's per-file --cache is sound. The per-file cache cannot see the type graph:
  // a cached "clean" verdict of a type-aware rule goes stale when OTHER files or
  // dependencies change types, and a partial-program run (file subset) cannot resolve
  // types at all — both produce wrong verdicts. Syntactic rules are a pure function
  // of the single file, so caching them is correct. Type errors remain covered in the
  // inner loop by `npm run typecheck` (vue-tsc), whose incremental mode tracks the
  // dependency graph soundly. The authoritative full typed lint is `npm run lint`
  // (cold, whole program) — the same thing CI runs.
  ...(process.env.LINT_TYPED === '0'
    ? [{ files: ['**/*.ts', '**/*.vue'], extends: [tseslint.configs.disableTypeChecked] }]
    : []),
)
