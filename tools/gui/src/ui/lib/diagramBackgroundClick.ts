// The click that means "nothing": where it lands, and how a picture's window listens for it.

/** What a click lands on when it selects something: an element, a relation, or a part of an element. */
const SELECTABLE = '[data-entity-id], [data-conn-id], [data-subpart]'

/**
 * Whether a click landed on the picture's background: on nothing selectable, and on the picture or on what
 * holds it. A viewport also holds what is laid over the picture — its controls, a docked sidebar in
 * fullscreen — and a click on one of those is addressed to it, so it holds no part of the picture.
 */
export const landsOnTheBackground = (target: EventTarget | null, picture: Element | null): boolean =>
  target instanceof Element
  && target.closest(SELECTABLE) === null
  && (picture === null || target.contains(picture) || picture.contains(target))

/**
 * Clears the selection on a click away from every selectable thing. Asked of the event's own ancestry
 * rather than of whether some handler called `stopPropagation` first: `closest` states the rule directly
 * and stays true if a future handler forgets to stop the event. A *drag* never arrives here —
 * `usePanGesture` swallows the click that follows a pan in the capture phase, which is the same reason an
 * entity's own handler is not fired by panning across it.
 *
 * The surface is the viewport, not the picture: a picture fitted to its window leaves the window's own
 * surface on either side of it, and that is where a reader clicks to mean "nothing". Heard on the `<svg>`
 * alone, only the boxes drawn behind the elements were away from everything.
 */
export const clearOnBackgroundClick = (
  surface: Element,
  picture: { readonly value: Element | null },
  clear: () => void,
  signal: AbortSignal,
): void => {
  surface.addEventListener('click', (ev) => { if (landsOnTheBackground(ev.target, picture.value)) clear() }, { signal })
}
