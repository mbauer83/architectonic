"""Policy actions for the access surface: logging in and out, one's own state and one's own tokens.

Each acts on the deployment. What a caller may do to *their own* session and tokens is decided by the
operation itself (it only ever touches the caller's); these rows say only that the operation exists, which
action group it is, and — for the administration of other people's access — that it is `administer`.
"""

from src.application.operations import resolvers as r
from src.application.operations.entry import Operation

OPERATIONS = (
    Operation("access_read_state", "read", r.deployment),
    Operation("access_open_session", "write", r.deployment),
    Operation("access_close_session", "write", r.deployment),
)
