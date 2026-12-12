/**
 * The server's event stream (`GET /api/events`), opened once for everything on the page that follows it.
 *
 * A list refetching after a write, the diagram page asking whether its diagram changed elsewhere and the
 * sync coordination each opened a stream of their own, so a page held as many connections as it had
 * followers — against the handful a browser allows one origin. Each now names the event it follows here.
 * The stream is opened with the first follower and closed with the last.
 */
import { apiUrl } from '../../adapters/http/apiAddress'

export type ServerEventListener = (event: MessageEvent<string>) => void

/** A repository write was completed: by this page, another tab, an agent or a pull. */
export const ARTIFACT_WRITTEN = 'artifact_write_completed'

let stream: EventSource | null = null
const followers = new Map<string, Set<ServerEventListener>>()

const tell = (name: string) => (event: Event): void => {
  for (const listener of [...followers.get(name) ?? []]) listener(event as MessageEvent<string>)
}

/** Follow the server's events named *name*; the answer stops following. */
export const onServerEvent = (name: string, listener: ServerEventListener): (() => void) => {
  stream ??= new EventSource(apiUrl('/api/events'))
  if (!followers.has(name)) {
    followers.set(name, new Set())
    stream.addEventListener(name, tell(name))
  }
  followers.get(name)?.add(listener)
  return () => {
    followers.get(name)?.delete(listener)
    if ([...followers.values()].some((following) => following.size > 0)) return
    stream?.close()
    stream = null
    followers.clear()
  }
}
