# Worked example: placing elements and stating a route

An application view draws three components: *Order intake* composes *Order parser* and serves
*Order store*. The goal is the intake at the top left with the parser inside it, the store below
and to the right, and the serving relation leaving the intake's bottom edge, turning once, and
entering the store from the left.

## 1. Read the keys

```
artifact_query_diagram_layout(artifact_id="ARC@…route-check")
```

The answer holds one row per part. Trimmed to what this example uses:

```json
{"items": [
  {"part": "element", "key": "APP@1797109543.3Hg4AEP", "label": "Order parser",
   "extent": {"left": 144, "top": 103, "right": 347, "bottom": 156},
   "inside": "APP@1797109543.I8ICZY1"},
  {"part": "element", "key": "APP@1797109543.DIwWRpc", "label": "Order store",
   "extent": {"left": 7, "top": 216, "right": 210, "bottom": 269}},
  {"part": "box", "key": "APP@1797109543.I8ICZY1", "kind": "element", "section": "elements",
   "label": "Order intake", "extent": {"left": 100, "top": 44, "right": 371, "bottom": 180}},
  {"part": "relation", "key": "APP@1797109543.I8ICZY1---APP@1797109543.DIwWRpc@@archimate-serving",
   "source": "APP@1797109543.I8ICZY1", "target": "APP@1797109543.DIwWRpc"}
]}
```

The intake holds its part through the composition, so it is listed as a box of kind `element`. Its
`section` says its entry goes under `elements`, keyed by its element id like any element. No
`layout` is in the answer: nothing is stored yet, so every `based_on` below is `null`.

## 2. Place the elements

```
artifact_arrange_diagram(artifact_id="ARC@…route-check", dry_run=false, patch={
  "elements": {
    "APP@1797109543.I8ICZY1": {"value": {"x": 40, "y": 40}, "based_on": null},
    "APP@1797109543.DIwWRpc": {"value": {"x": 520, "y": 320}, "based_on": null}
  }
})
```

The parser is not named: it stays inside the intake, and the intake is fitted round it. Dry-run
first (leave `dry_run` out) to see the layout the patch would write.

## 3. Read again, then state the route

A bend is a point in the picture, so read the extents the placement produced:

```json
{"items": [
  {"part": "element", "key": "APP@1797109543.DIwWRpc", "label": "Order store",
   "extent": {"left": 520, "top": 320, "right": 723, "bottom": 373}},
  {"part": "box", "key": "APP@1797109543.I8ICZY1", "kind": "element", "section": "elements",
   "label": "Order intake", "extent": {"left": 40, "top": 40, "right": 371, "bottom": 180}}
]}
```

The route leaves the middle of the intake's bottom edge and enters the middle of the store's left
edge. One bend joins them with a vertical and a horizontal leg: below the intake's middle
(x = (40 + 371) / 2 ≈ 205) and level with the store's middle (y = (320 + 373) / 2 ≈ 346).

```
artifact_arrange_diagram(artifact_id="ARC@…route-check", dry_run=false, patch={
  "relations": {
    "APP@1797109543.I8ICZY1---APP@1797109543.DIwWRpc@@archimate-serving": {
      "value": {
        "from": {"side": "bottom", "at": 0.5},
        "to": {"side": "left", "at": 0.5},
        "via": [[205, 346]],
        "label": {"at": 0.75, "dx": 0, "dy": -12}
      },
      "based_on": null
    }
  }
})
```

Where the relation carries a label, it sits three quarters of the way along the route, 12 units
above it.

## 4. Check

Read the layout again: the relation's entry now holds the route as written, and it is the
`based_on` of any later change to it. Look at the picture (`GET /api/diagrams/{id}/svg`, or the
diagram's page). Where a bend does not sit on a straight line from the side it leaves, the router
adds a corner to keep the legs square, so a route that looks wrong usually has a bend computed from
an extent read before the elements moved.
