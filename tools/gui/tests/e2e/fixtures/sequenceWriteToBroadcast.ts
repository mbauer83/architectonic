/**
 * The sequence diagram the canvas specs own: "From a Write to a Consistent, Broadcast State" as the self-model drew
 * it when the specs were written (SEQ@1781338373.XPtsGv), frozen here so enriching that diagram cannot move what
 * they click. Seven lifelines, nine messages. Named apart from it, since a type and a name are unique.
 */
import type { DiagramFixture } from '../ownedDiagram'

export const writeToBroadcast: DiagramFixture = {
  "diagram_type": "sequence",
  "name": "From a Write to a Consistent, Broadcast State (spec fixture)",
  "diagram_entities": {
    "lifeline": [
      {
        "id": "author",
        "label": "Author or AI Agent",
        "participant_type": "actor"
      },
      {
        "id": "mcp",
        "label": "MCP / REST Write Surface",
        "participant_type": "boundary"
      },
      {
        "id": "queue",
        "label": "Write Request Queue",
        "participant_type": "queue"
      },
      {
        "id": "verifier",
        "label": "Model Verifier",
        "participant_type": "control"
      },
      {
        "id": "publisher",
        "label": "Staged Write Transaction Manager",
        "participant_type": "control"
      },
      {
        "id": "git",
        "label": "Git Repository",
        "participant_type": "database"
      },
      {
        "id": "gui",
        "label": "GUI (SSE)",
        "participant_type": "boundary"
      }
    ],
    "message": [
      {
        "id": "m1",
        "label": "create / edit artifact",
        "arrow": "sync"
      },
      {
        "id": "m2",
        "label": "enqueue write (all surfaces, serialized)",
        "arrow": "sync"
      },
      {
        "id": "m3",
        "label": "verify: schema, references, diagram syntax",
        "arrow": "sync"
      },
      {
        "id": "m4",
        "label": "valid",
        "arrow": "reply"
      },
      {
        "id": "m5",
        "label": "publish verified change",
        "arrow": "sync"
      },
      {
        "id": "m6",
        "label": "one file: atomic replace / many files: M4 manifest",
        "arrow": "sync"
      },
      {
        "id": "m7",
        "label": "committed + index refreshed",
        "arrow": "reply"
      },
      {
        "id": "m8",
        "label": "broadcast model update",
        "arrow": "async"
      },
      {
        "id": "m9",
        "label": "artifact ids + result",
        "arrow": "reply"
      }
    ],
    "_connections": [
      {
        "id": "c1",
        "conn_type": "seq-from",
        "source": "m1",
        "target": "author"
      },
      {
        "id": "c2",
        "conn_type": "seq-to",
        "source": "m1",
        "target": "mcp"
      },
      {
        "id": "c3",
        "conn_type": "seq-from",
        "source": "m2",
        "target": "mcp"
      },
      {
        "id": "c4",
        "conn_type": "seq-to",
        "source": "m2",
        "target": "queue"
      },
      {
        "id": "c5",
        "conn_type": "seq-from",
        "source": "m3",
        "target": "queue"
      },
      {
        "id": "c6",
        "conn_type": "seq-to",
        "source": "m3",
        "target": "verifier"
      },
      {
        "id": "c7",
        "conn_type": "seq-from",
        "source": "m4",
        "target": "verifier"
      },
      {
        "id": "c8",
        "conn_type": "seq-to",
        "source": "m4",
        "target": "queue"
      },
      {
        "id": "c9",
        "conn_type": "seq-from",
        "source": "m5",
        "target": "queue"
      },
      {
        "id": "c10",
        "conn_type": "seq-to",
        "source": "m5",
        "target": "publisher"
      },
      {
        "id": "c11",
        "conn_type": "seq-from",
        "source": "m6",
        "target": "publisher"
      },
      {
        "id": "c12",
        "conn_type": "seq-to",
        "source": "m6",
        "target": "git"
      },
      {
        "id": "c13",
        "conn_type": "seq-from",
        "source": "m7",
        "target": "publisher"
      },
      {
        "id": "c14",
        "conn_type": "seq-to",
        "source": "m7",
        "target": "queue"
      },
      {
        "id": "c15",
        "conn_type": "seq-from",
        "source": "m8",
        "target": "queue"
      },
      {
        "id": "c16",
        "conn_type": "seq-to",
        "source": "m8",
        "target": "gui"
      },
      {
        "id": "c17",
        "conn_type": "seq-from",
        "source": "m9",
        "target": "mcp"
      },
      {
        "id": "c18",
        "conn_type": "seq-to",
        "source": "m9",
        "target": "author"
      }
    ]
  }
}
