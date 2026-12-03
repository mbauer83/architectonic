/**
 * Every key this application writes to the browser's storage, `localStorage` and `sessionStorage` alike.
 *
 * A writer takes its key from here, so signing out can clear exactly what the application left in this
 * browser — a sync status, where a reader was on a diagram and what was selected, the groups each list
 * was narrowed to, the reader's own preferences — and nothing another page of the same origin wrote.
 * The helpers that store a choice under a caller's key accept only these keys, and
 * `applicationStorage.test.ts` holds every direct writer to the list.
 */
export const STORAGE_KEYS = {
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
  /** `canvasTypeList`: the model types used last on a canvas. */
  recentModelTypes: 'diagram-recent-model-types',
  /** `useEditPanel` and `useDiagramReader`: the edit panel, and reading a diagram as a flow. */
  editPanel: 'arch_diagram_edit_panel',
  readingFlow: 'arch_diagram_reading_flow',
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

export type StorageKey = (typeof STORAGE_KEYS)[keyof typeof STORAGE_KEYS]

type Clearable = Pick<Storage, 'removeItem'>

const browserStores = (): Clearable[] => {
  const stores: Clearable[] = []
  for (const take of [() => window.localStorage, () => window.sessionStorage]) {
    try { stores.push(take()) } catch { /* storage refused: there is nothing kept to clear */ }
  }
  return stores
}

/** Remove every key of this application from the browser's storage, and nothing else. */
export const clearApplicationStorage = (stores: readonly Clearable[] = browserStores()): void => {
  for (const store of stores) {
    for (const key of Object.values(STORAGE_KEYS)) {
      try { store.removeItem(key) } catch { /* a store that refuses keeps nothing to clear */ }
    }
  }
}
