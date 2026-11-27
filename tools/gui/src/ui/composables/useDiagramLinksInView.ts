/**
 * Links from a diagram to another stored diagram, in view mode (owner OD-ref, SQ-ref1, SQ-ref4): where the type's
 * viewer extension names the anchors that open a stored diagram (a sequence reference's name), each becomes an
 * ordinary in-app link — a click opens it in this tab, `Ctrl`/`Cmd`-click or a middle click in a new one, and its
 * tooltip says so. Opening one leaves a return point (`diagramReturn`), and coming Back to this diagram from the
 * page it opened restores the window onto the picture (zoom and position) and the selection as they were left.
 *
 * Names no type: what is a link is the extension's (`linkedDiagrams`).
 */
import { watch, type Ref } from 'vue'
import { useRouter } from 'vue-router'
import type { ReadingView } from '../../domain/diagramReading'
import { lookupViewerExtension } from '../lib/diagramViewerExtensions'
import { clearReturnPoint, leaveReturnPoint, returnPointFor } from '../lib/diagramReturn'
import { diagramPath } from './useStructureLinkOpening'

interface Sources {
  readonly diagramId: Ref<string>
  readonly diagramType: () => string | null | undefined
  readonly svgContainer: Ref<HTMLElement | null>
  /** Set once the picture is mapped to the model: the links are armed (and Back restored) after it. */
  readonly mapped: Ref<ReadonlyMap<string, unknown>>
  readonly selectedIds: Ref<readonly string[]>
  readonly view: { readonly windowView: () => ReadingView | null; readonly showView: (view: ReadingView) => void }
}

const XLINK = 'http://www.w3.org/1999/xlink'

/** What the pointer is told over a link (OD-ref). */
export const linkTooltip = (name: string): string => `Open ${name} · Ctrl/Cmd-click or middle click: new tab`

export function useDiagramLinksInView({ diagramId, diagramType, svgContainer, mapped, selectedIds, view }: Sources) {
  const router = useRouter()

  const open = (to: string) => {
    leaveReturnPoint({ diagramId: diagramId.value, to, editing: false, unsaved: false,
      selection: [...selectedIds.value], scroll: { left: 0, top: 0 }, view: view.windowView() })
    void router.push(to)
  }

  const arm = (anchor: SVGAElement, diagram: string, name: string) => {
    const to = router.resolve(diagramPath(diagram)).fullPath
    anchor.setAttribute('href', to)
    anchor.setAttributeNS(XLINK, 'xlink:href', to)
    for (const attribute of ['target', 'title']) anchor.removeAttribute(attribute)
    anchor.removeAttributeNS(XLINK, 'title')
    anchor.removeAttributeNS(XLINK, 'show')
    const title = document.createElementNS('http://www.w3.org/2000/svg', 'title')
    title.textContent = linkTooltip(name)
    anchor.prepend(title)
    anchor.dataset['diagramLink'] = diagram
    anchor.addEventListener('click', (event) => {
      event.stopPropagation()
      if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey) return
      event.preventDefault()
      open(to)
    })
  }

  watch(mapped, (nodes) => {
    const svg = nodes.size ? svgContainer.value?.querySelector('svg') : null
    const links = svg ? lookupViewerExtension(diagramType())?.linkedDiagrams?.(svg) ?? [] : []
    links.filter((link) => link.anchor.dataset['diagramLink'] === undefined)
      .forEach((link) => arm(link.anchor, link.diagramId, link.name))
    const back = svg ? returnPointFor(diagramId.value, window.history.state?.forward) : null
    if (!back || back.editing) return
    clearReturnPoint()
    selectedIds.value = back.selection
    if (back.view) view.showView(back.view)
  }, { flush: 'post' })
}
