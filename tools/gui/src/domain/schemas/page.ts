import { Schema } from 'effect'

/**
 * The fields every page of a collection carries: its `items`, `next_cursor` (null on the last page)
 * and `total` (the size of the whole collection, not of the page). A page schema spreads these and
 * adds its own envelope fields, so the three mean one thing in every decoder, as on the server
 * (`src/infrastructure/rest/contracts/paging.py`).
 */
export const pageFields = <Item extends Schema.Schema.Any>(item: Item) => ({
  items: Schema.Array(item),
  next_cursor: Schema.NullOr(Schema.String),
  total: Schema.Number,
})
