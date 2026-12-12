/**
 * Every key this application writes to the browser's storage, `localStorage` and `sessionStorage` alike,
 * in two kinds.
 *
 * What a reader worked on (a sync status, where they were on a diagram and what was selected, the groups each
 * list was narrowed to, a wizard's unfinished answers) tells the next person at this browser something about
 * the model, so signing out clears it. A preference (the theme, editing choices, which panels are open) tells
 * nobody anything about the model, so it outlasts signing out and the reader keeps their settings.
 *
 * A writer takes its key from here, so signing out clears exactly the first kind and nothing another page of
 * the same origin wrote. The helpers that store a choice under a caller's key accept only these keys, and
 * `applicationStorage.test.ts` holds every direct writer to the list.
 */
export const WORK_KEYS = {
  /** `useSyncCoordination`: the last sync status, shared between tabs, and which tab asks for it. */
  syncStatusCache: 'arch.gui.sync-status.cache.v1',
  syncStatusLease: 'arch.gui.sync-status.lease.v1',
  /** `diagramReturn` (this tab only): the diagram a link left, with its selection and view. */
  diagramReturn: 'arch.diagram-return',
  /** `GroupManagementView` and the lists it serves: the group each list was last narrowed to. */
  groupModelProject: 'arch_group_model-project',
  groupDiagramCollection: 'arch_group_diagram-collection',
  groupDocumentCollection: 'arch_group_document-collection',
  groupAnalysisCollection: 'arch_group_analysis-collection',
  /** `useWizardSession` (this tab only): a model wizard's unfinished answers. */
  wizardSession: 'arch.model-wizard.session.v2',
  /** `iconFiles` (this tab only): the attribution typed for the last icon. */
  iconAttribution: 'arch.icons.lastAttribution',
} as const

/** The reader's settings, which say nothing about the model. */
export const PREFERENCE_KEYS = {
  /** `canvasTypeList`: the model types used last on a canvas (types of the ontology, not the model's content). */
  recentModelTypes: 'diagram-recent-model-types',
  /** `useEditPanel` and `useReading`: the edit panel, reading a diagram or a graph as a flow, and a diagram's
   * flow shown on every relation while nothing is selected. */
  editPanel: 'arch_diagram_edit_panel',
  readingFlow: 'arch_diagram_reading_flow',
  readingWholeFlow: 'arch_diagram_reading_whole_flow',
  /** `useShapesPanel` and `CanvasPropertiesPanel`: whether each canvas panel is open. */
  shapesPanel: 'arch.canvas.shapes-panel',
  propertiesPanel: 'arch.canvas.properties-panel',
  /** `useEditingPreferences` and `themePreference`: the reader's preferences. */
  rectanglePreference: 'arch.preferences.rectangle',
  snappingPreference: 'arch.preferences.snapping',
  keysPreference: 'arch.preferences.keys',
  saveListPreference: 'arch.preferences.save-list',
  themePreference: 'arch.preferences.theme',
} as const

export const STORAGE_KEYS = { ...WORK_KEYS, ...PREFERENCE_KEYS } as const

export type StorageKey = (typeof STORAGE_KEYS)[keyof typeof STORAGE_KEYS]

type Clearable = Pick<Storage, 'removeItem'>

const browserStores = (): Clearable[] => {
  const stores: Clearable[] = []
  for (const take of [() => window.localStorage, () => window.sessionStorage]) {
    try { stores.push(take()) } catch { /* storage refused: there is nothing kept to clear */ }
  }
  return stores
}

/** Remove what the reader worked on from the browser's storage: no preference, and nothing another page wrote. */
export const forgetTheReadersWork = (stores: readonly Clearable[] = browserStores()): void => {
  for (const store of stores) {
    for (const key of Object.values(WORK_KEYS)) {
      try { store.removeItem(key) } catch { /* a store that refuses keeps nothing to clear */ }
    }
  }
}
