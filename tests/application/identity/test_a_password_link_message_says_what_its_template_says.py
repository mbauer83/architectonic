"""The messages that carry a password link: the built-in wording, a deployment's own, and what makes a
template unusable. A template is checked when it is read, so a mistake stops the start and is not found
by the first person who needs a password.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.application.identity.password_link_mail import (
    PLACEHOLDERS,
    TEMPLATE_NAMES,
    LinkTemplates,
    MailTemplateInvalid,
    link_message,
    parse_template,
)
from src.config import mail_settings

PAGE = Path(__file__).resolve().parents[3] / "docs" / "reference" / "access-configuration.md"
_ORIGIN = "https://architecture.example.org"
_SECRET = "arch_pwl_" + "s" * 43
_LINK = f"{_ORIGIN}/access/set-password#{_SECRET}"


def _message(kind, templates: LinkTemplates = LinkTemplates(), **over):  # type: ignore[no-untyped-def]
    given = {"public_origin": _ORIGIN, "secret": _SECRET, "login": "ada", "lasts_seconds": 72 * 3600, **over}
    return link_message(kind, templates=templates, **given)


def _own(text: str) -> LinkTemplates:
    return LinkTemplates({"invite": parse_template(text, source="mail/invitation.txt")})


class TestTheBuiltInWording:
    @pytest.mark.parametrize(("kind", "lasts", "said"), [("invite", 72 * 3600, "72 hours"), ("reset", 3600, "1 hour")])
    def test_names_the_account_the_deployment_the_link_and_how_long_it_lasts(
        self, kind: str, lasts: int, said: str,
    ) -> None:
        message = _message(kind, lasts_seconds=lasts)

        assert _LINK in message.body and "ada" in message.body and _ORIGIN in message.body
        assert f"for {said}" in message.body and "works once" in message.body
        assert _SECRET not in message.subject and "\n" not in message.subject

    def test_a_period_that_is_not_whole_hours_is_said_in_minutes(self) -> None:
        assert "for 90 minutes" in _message("reset", lasts_seconds=90 * 60).body


class TestADeploymentsOwnWording:
    def test_is_what_the_message_says(self) -> None:
        own = _own("Subject: Willkommen bei {deployment}\n\nHallo {name},\n{link}\ngilt {expires} ({login}).\n")

        message = _message("invite", own, display_name="Ada Lovelace")

        assert message.subject == f"Willkommen bei {_ORIGIN}"
        assert message.body == f"Hallo Ada Lovelace,\n{_LINK}\ngilt 72 hours (ada).\n"

    def test_leaves_the_other_message_as_built_in(self) -> None:
        own = _own("Subject: Willkommen\n\n{link}\n")

        assert "password reset was asked" in _message("reset", own).body

    def test_the_name_is_the_login_name_where_the_account_has_none(self) -> None:
        own = _own("Subject: Hello\n\n{name}: {link}\n")

        assert _message("invite", own).body.startswith("ada: ")

    def test_a_doubled_brace_is_a_brace(self) -> None:
        own = _own("Subject: Hello\n\n{{not a placeholder}} {link}\n")

        assert _message("invite", own).body.startswith("{not a placeholder} ")

    def test_a_value_is_put_in_as_it_is_and_never_read_as_a_template(self) -> None:
        own = _own("Subject: Hello {name}\n\n{name} {link}\n")

        message = _message("invite", own, display_name="{link} {login}\nBcc: eve@example.org")

        assert message.subject == "Hello {link} {login} Bcc: eve@example.org"
        assert message.body.startswith("{link} {login}\nBcc: eve@example.org ")
        assert message.body.count(_LINK) == 1


class TestATemplateThatCannotBeUsed:
    @pytest.mark.parametrize(
        ("text", "named"),
        [
            ("Subject: Hello\n\n{link} {password}\n", "{password}"),
            ("Subject: Hello {user}\n\n{link}\n", "{user}"),
            ("Subject: Hello\n\n{link} {login.__class__}\n", "{login.__class__}"),
            ("Subject: Hello\n\n{link} {login!r}\n", "{login!r}"),
            ("Subject: Hello\n\n{link} {expires:>20}\n", "{expires:>20}"),
            ("Subject: Hello\n\n{link} {0}\n", "{0}"),
            ("Subject: Hello\n\n{link} {}\n", "{}"),
        ],
    )
    def test_names_the_file_and_the_placeholder_it_does_not_know(self, text: str, named: str) -> None:
        with pytest.raises(MailTemplateInvalid) as refused:
            parse_template(text, source="mail/invitation.txt")

        assert "mail/invitation.txt" in str(refused.value) and named in str(refused.value)
        assert "{link}" in str(refused.value), "the refusal lists the placeholders there are"

    def test_is_one_whose_body_carries_no_link(self) -> None:
        with pytest.raises(MailTemplateInvalid, match=r"mail/invitation.txt, body: \{link\} is missing"):
            parse_template("Subject: Hello\n\nWelcome, {name}.\n", source="mail/invitation.txt")

    def test_is_one_that_puts_the_link_in_the_subject(self) -> None:
        with pytest.raises(MailTemplateInvalid, match="subject"):
            parse_template("Subject: Open {link}\n\n{link}\n", source="mail/invitation.txt")

    @pytest.mark.parametrize(
        "text",
        ["Hello\n\n{link}\n", "Subject:\n\n{link}\n", "Subject: Hello\n{link}\n", "", "Subject: Hello\n\n{link\n"],
    )
    def test_is_one_without_a_subject_line_an_empty_line_and_whole_braces(self, text: str) -> None:
        with pytest.raises(MailTemplateInvalid, match="mail/invitation.txt"):
            parse_template(text, source="mail/invitation.txt")

    def test_a_file_written_on_windows_reads_the_same(self) -> None:
        template = parse_template("Subject: Hello\r\n\r\n{link}\r\n", source="x")

        assert template.subject == "Hello" and template.body == "{link}\n"


class TestWhatIsDocumented:
    def test_the_page_lists_exactly_the_placeholders_there_are(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        rows = set(re.findall(r"^\| `\{([a-z]+)\}` \|", page, flags=re.MULTILINE))

        assert rows == set(PLACEHOLDERS)

    def test_the_example_on_the_page_is_a_template_that_can_be_used(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        example = re.search(r"```text\n(Subject: .*?)```", page, flags=re.DOTALL)

        assert example is not None
        parse_template(example[1], source="the documented example")

    def test_the_settings_name_the_messages_there_are(self) -> None:
        assert set(mail_settings.TEMPLATE_NAMES) == set(TEMPLATE_NAMES)
