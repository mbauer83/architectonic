"""`arch-identity` — act on the identity store from the machine it is on. No network, no session.

    arch-identity status
    arch-identity init-administrator --login NAME [--password-file PATH]
    arch-identity recover-administrator --login NAME [--password-file PATH]
    arch-identity restore
    arch-identity purge

Run it where the backend runs, as the user the backend runs as (in a container:
`docker compose exec app arch-identity …`). It reads the same settings document, the same pepper file
and the same store and journal as the backend.

`restore` is the only supported way to bring an identity store back from a backup: put the backup's file
in place, then run it. It replays the revocation journal and ends every session and token, so everyone
logs in again and makes new tokens. A backend does not start over a store that was put back without it.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from src.application.identity.accounts import purge_deactivated
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.recovery import create_first_owner, recover_administrator
from src.application.identity.restoration import high_water, restore, store_behind_journal
from src.application.identity.system_administrators import system_administrators
from src.config.auth_settings import AuthSettingsInvalid, auth_settings
from src.config.secret_files import SecretFileUnreadable
from src.domain.clock import epoch_seconds
from src.infrastructure.identity.backup import BackupRefused, back_up_databases
from src.infrastructure.identity.deployment import RESTORE_COMMAND, identity_paths, open_decision_log, open_identity
from src.infrastructure.identity.jsonl_journal import JournalUnreadable
from src.infrastructure.identity.runtime import AccessUnavailable

_DAY = 86400


def _password(args: argparse.Namespace) -> str:
    if args.password_file:
        return Path(args.password_file).read_text(encoding="utf-8").rstrip("\r\n")
    first = getpass.getpass("Password: ")
    if getpass.getpass("Again: ") != first:
        raise SystemExit("The two entries differ; nothing was changed.")
    return first


def _behind(identity: Identity) -> str | None:
    with identity.store.reading() as view:
        behind = store_behind_journal(view.meta(), identity.journal.entries())
    return behind.reason if behind else None


def _refuse_if_behind(identity: Identity) -> None:
    if reason := _behind(identity):
        raise SystemExit(f"Not done: {reason}. Run `{RESTORE_COMMAND}` first.")


def _status(identity: Identity, _args: argparse.Namespace) -> None:
    now = epoch_seconds()
    with identity.store.reading() as view:
        meta, administrators, accounts = view.meta(), system_administrators(view, now), view.accounts()
    mark = high_water(identity.journal.entries())
    print(f"store      : epoch {meta.epoch[:8]}…, generation {meta.generation}")
    print(f"journal    : {'empty' if mark is None else f'epoch {mark[0][:8]}…, generation {mark[1]}'}")
    print(f"accounts   : {len(accounts)}, of which system administrators able to log in: {len(administrators)}")
    print(f"in step    : {'no — ' + reason if (reason := _behind(identity)) else 'yes'}")


def _init_administrator(identity: Identity, args: argparse.Namespace) -> None:
    _refuse_if_behind(identity)
    account = create_first_owner(
        identity, login=args.login, password=_password(args), by=getpass.getuser(), now=epoch_seconds(),
    )
    print(f"Created system administrator {args.login} ({account.id}).")


def _recover_administrator(identity: Identity, args: argparse.Namespace) -> None:
    _refuse_if_behind(identity)
    account = recover_administrator(
        identity, login=args.login, password=_password(args), by=getpass.getuser(), now=epoch_seconds(),
    )
    print(f"{args.login} ({account.id}) is a system administrator and can log in with the new password.")
    print("Every system administrator is shown this recovery at their next login.")


def _restore(identity: Identity, _args: argparse.Namespace) -> None:
    meta = restore(identity, by=getpass.getuser(), now=epoch_seconds())
    print(f"Replayed the revocation journal. The store is now epoch {meta.epoch[:8]}…, generation {meta.generation}.")
    print("Every session and every personal access token has ended: users log in again and make new tokens.")


def _purge(identity: Identity, _args: argparse.Namespace) -> None:
    now = epoch_seconds()
    purged = purge_deactivated(identity, now=now)
    dropped = 0
    if (kept_days := auth_settings().journal_retention_days) is not None:
        dropped = identity.journal.drop_before(now - kept_days * _DAY)
    settings = auth_settings()
    forgotten = open_decision_log(settings, Path.cwd()).drop_before(now - settings.decision_log_retention_days * _DAY)
    print(
        f"Purged the identity records of {len(purged)} deactivated account(s); dropped {dropped} journal entries "
        f"and {forgotten} decision-log entries."
    )


def _backup(_identity: Identity, args: argparse.Namespace) -> None:
    directory = identity_paths(auth_settings(), Path.cwd())[0].parent
    written = back_up_databases(directory, Path(args.to))
    for path in written:
        print(f"wrote {path}")
    print("Not included: the revocation journal (keep it on its own volume) and the pepper file.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="arch-identity", description=(__doc__ or "").split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "status", help="Whether the store and the journal are in step, and how many system administrators there are",
    )
    for name, text in (
        ("init-administrator", "Create the deployment's first system administrator"),
        ("recover-administrator", "Create or reset a system administrator when none can log in"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--login", required=True)
        command.add_argument("--password-file", metavar="PATH", help="Read the password from this file")
    commands.add_parser("restore", help="After putting a backup of the store in place: replay and end all credentials")
    commands.add_parser("purge", help="Purge deactivated accounts past their retention, and old journal entries")
    backup = commands.add_parser(
        "backup", help="Copy the identity store, the decision log and the policy store, consistently, while running",
    )
    backup.add_argument("--to", required=True, metavar="DIRECTORY", help="An empty or new directory for the copies")
    return parser


_COMMANDS = {
    "status": _status, "init-administrator": _init_administrator,
    "recover-administrator": _recover_administrator, "restore": _restore,
    "purge": _purge, "backup": _backup,
}


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    try:
        settings = auth_settings()
        if not settings.required:
            raise SystemExit("auth.mode is not `required` in the settings document: there is no identity store.")
        identity = open_identity(settings, Path.cwd())
        print(f"identity store: {identity_paths(settings, Path.cwd())[0]}", file=sys.stderr)
        _COMMANDS[args.command](identity, args)
    except (
        AccessUnavailable, AuthSettingsInvalid, SecretFileUnreadable, JournalUnreadable, IdentityRefused, BackupRefused,
    ) as exc:
        raise SystemExit(f"arch-identity: {exc}") from exc


if __name__ == "__main__":
    main()
