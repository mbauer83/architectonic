/**
 * How a candidate's items outside its reader's reach are said: as a count, never by name (`outside_reach` on
 * the candidate record and list). Their edits keep those items; naming one is refused by the server.
 */
export function outsideReachNote(count: number): string {
  if (count <= 0) return ''
  return `${count} ${count === 1 ? 'item' : 'items'} outside your reach`
}
