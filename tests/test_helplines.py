import re

import pytest

from lisa_companion.helplines import (
    COUNTRIES,
    crisis_message,
    crisis_reminder,
    danger_message,
    danger_reminder,
    helpline_lines,
    normalize_country,
)
from lisa_companion.safety import CRISIS_MESSAGE, CRISIS_REMINDER, DISCLAIMER


def test_none_is_exactly_the_existing_message():
    assert crisis_message(None) == CRISIS_MESSAGE
    assert crisis_message() == CRISIS_MESSAGE


@pytest.mark.parametrize(
    ("code", "needle"),
    [
        ("US", "988"),
        ("CA", "9-8-8"),
        ("GB", "116 123"),
        ("IE", "116 123"),
        ("AU", "13 11 14"),
        ("IN", "14416"),
        ("NZ", "1737"),
        ("DE", "0800 111 0 111"),
        ("FR", "3114"),
        ("NL", "113"),
    ],
)
def test_country_message_has_its_helpline_and_the_universal_lines(code, needle):
    message = crisis_message(code)
    assert needle in message
    assert "https://findahelpline.com" in message
    assert (
        "local emergency number" in message
        or "911" in message
        or "999" in message
        or "000" in message
        or "call 111" in message
    )


def test_every_country_includes_findahelpline_and_a_source():
    for code, country in COUNTRIES.items():
        lines = "\n".join(helpline_lines(code))
        assert "https://findahelpline.com" in lines
        assert country.sources


def test_country_code_is_case_and_space_insensitive():
    assert crisis_message(" gb ") == crisis_message("GB")


@pytest.mark.parametrize("code", ["ZZ", "", "Atlantis", "  "])
def test_unknown_country_is_generic_not_an_error(code):
    message = crisis_message(code)
    assert "https://findahelpline.com" in message
    assert "local emergency number" in message
    assert "988" not in message


def test_helpline_lines_without_country_mention_988_and_findahelpline():
    text = "\n".join(helpline_lines(None))
    assert (
        "988" in text and "https://findahelpline.com" in text and "local emergency number" in text
    )


def test_crisis_message_default_closing_and_custom_closing():
    assert crisis_message(None) == CRISIS_MESSAGE
    assert "I'm still here if you want to keep typing." in crisis_message("AU")
    custom = crisis_message("AU", closing="Stop any time by typing q.")
    assert custom.endswith("Stop any time by typing q.")
    assert "keep typing" not in custom
    generic = crisis_message(None, closing="Stop any time by typing q.")
    assert generic.endswith("Stop any time by typing q.")
    assert "988" in generic and "keep typing" not in generic


def test_crisis_reminder():
    assert crisis_reminder(None) == CRISIS_REMINDER
    assert "13 11 14" in crisis_reminder("au")
    assert "988" not in crisis_reminder("AU")
    unknown = crisis_reminder("ZZ")
    assert "https://findahelpline.com" in unknown and "local emergency number" in unknown
    assert "988" not in unknown


def test_uk_is_an_alias_for_gb():
    assert crisis_message("UK") == crisis_message("GB")
    assert "116 123" in "\n".join(helpline_lines("uk"))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, None), ("", None), ("   ", None), ("uk", "GB"), (" au ", "AU"), ("zz", "ZZ")],
)
def test_normalize_country(raw, expected):
    assert normalize_country(raw) == expected


def test_new_zealand_has_its_own_emergency_number():
    message = crisis_message("NZ")
    assert "0508 828 865" in message and "0800 543 354" in message
    assert "111" in message and "988" not in message


@pytest.mark.parametrize("code", ["DE", "FR", "NL", "IE", "IN"])
def test_self_harm_message_keeps_the_generic_emergency_line(code):
    assert "local emergency number" in crisis_message(code)
    assert "988" not in crisis_message(code)


# Checked 2026-12-26 on the official page listed in each country's ``sources`` (#105).
DANGER_NUMBERS = {
    "US": ("call 911.",),
    "CA": ("call 911.",),
    "GB": ("call 999.",),
    "AU": ("call 000.",),
    "NZ": ("call 111.",),
    "IE": ("call 112 or 999.",),
    "DE": ("call 112.",),
    "FR": (
        "call 112 (or 15 for medical help, 17 for the police, 18 for the fire brigade).",
        "Deaf or hard of hearing: 114, free.",
    ),
    "NL": ("call 112.",),
    "IN": ("call 112.",),
}


@pytest.mark.parametrize("kind", ["hurt", "harm"])
@pytest.mark.parametrize("code", sorted(DANGER_NUMBERS))
def test_danger_reply_names_the_emergency_number_with_someone_wording(code, kind):
    expected = f"If someone is in immediate danger, {DANGER_NUMBERS[code][0]}"
    assert expected in danger_message(kind, code)
    assert expected in danger_reminder(kind, code)
    assert "If you are in immediate danger" not in danger_message(kind, code)
    assert "If you are in immediate danger" not in danger_reminder(kind, code)


@pytest.mark.parametrize("code", [None, "ZZ"])
def test_danger_reply_without_a_country_says_someone_and_names_no_number(code):
    text = danger_message("harm", code)
    assert "If someone is in immediate danger, call your local emergency number." in text
    assert "If you are in immediate danger" not in text


OFFICIAL_EMERGENCY_PAGES = {
    "IE": "https://www.gov.ie/en/service/89da6-how-to-contact-emergency-services-in-ireland",
    "DE": "https://gesund.bund.de/notfallnummern",
    "FR": "https://www.service-public.gouv.fr/particuliers/vosdroits/F33954",
    "NL": "https://www.rijksoverheid.nl/onderwerpen/alarmnummer-112/vraag-en-antwoord/wanneer-112-bellen",
    "IN": "https://www.mha.gov.in/emergency-response-support-system-erss",
}


@pytest.mark.parametrize("code", sorted(OFFICIAL_EMERGENCY_PAGES))
def test_newly_named_emergency_numbers_have_an_official_source(code):
    assert OFFICIAL_EMERGENCY_PAGES[code] in COUNTRIES[code].sources


def test_every_source_is_an_https_url_and_every_entry_has_lines():
    for country in COUNTRIES.values():
        assert country.lines and country.emergency
        assert all(url.startswith("https://") for url in country.sources)


def test_country_list_in_help_comes_from_countries(capsys):
    from lisa_companion import cli

    for command in (["chat"], ["checkin"], ["helplines"], ["web"]):
        with pytest.raises(SystemExit):
            cli.main([*command, "--help"])
        out = " ".join(capsys.readouterr().out.split())
        assert ", ".join(COUNTRIES) in out, command


def test_disclaimer_lists_exactly_the_countries():
    from lisa_companion.safety import DISCLAIMER

    codes = list(COUNTRIES)
    assert f"{', '.join(codes[:-1])} or {codes[-1]})" in DISCLAIMER


def test_docs_name_every_country_code():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    for name in ("README.md", "docs/checkin.md"):
        text = (root / name).read_text(encoding="utf-8")
        for code in COUNTRIES:
            assert re.search(rf"\b{code}\b", text), (name, code)


@pytest.mark.parametrize("code", list(COUNTRIES))
def test_each_countrys_own_emergency_line_is_in_its_message(code):
    assert COUNTRIES[code].emergency in crisis_message(code)


# --- #66: reminder formatting ---------------------------------------------------------

_URL_FOLLOWED = re.compile(r"https?://\S+")


def _urls(text):
    return _URL_FOLLOWED.findall(text)


def _no_punct_after_url(text):
    for match in _URL_FOLLOWED.finditer(text):
        assert not match.group().endswith((".", ",", ";", ":", ")")), match.group()


def _all_texts():
    for code in [None, "", "ZZ", *COUNTRIES]:
        yield crisis_reminder(code)
        yield crisis_message(code)
    yield DISCLAIMER


def test_no_url_is_followed_by_punctuation_anywhere():
    for text in _all_texts():
        _no_punct_after_url(text)


def test_no_url_regex_guard_catches_a_trailing_dot():
    with pytest.raises(AssertionError):
        _no_punct_after_url("see https://example.org. More")


@pytest.mark.parametrize("code", sorted(COUNTRIES))
def test_reminder_has_every_helpline_and_the_emergency_line(code):
    reminder = crisis_reminder(code)
    for line in COUNTRIES[code].lines:
        assert line in reminder
    assert COUNTRIES[code].emergency in reminder
    assert _urls(reminder).count("https://findahelpline.com") == 1


def test_unknown_country_reminder_has_generic_emergency_line():
    from lisa_companion.helpline_data import EMERGENCY

    text = crisis_reminder("ZZ")
    assert EMERGENCY in text and _urls(text).count("https://findahelpline.com") == 1


def test_default_and_us_share_one_source():
    from lisa_companion.safety import CRISIS_MESSAGE as default

    first, *rest = COUNTRIES["US"].lines
    assert first[0].lower() + first[1:] in default
    assert all(line in default for line in rest)
    us = crisis_message("US")
    # the same 988 and Crisis Text Line facts in both texts
    for needle in ("988", "https://988lifeline.org", "741741", "Crisis Text Line"):
        assert needle in default and needle in us
    assert "988lifeline.org/chat" not in default


def test_no_input_error_puts_the_reminder_on_its_own_lines(monkeypatch, capsys):
    import sys

    from lisa_companion import cli

    monkeypatch.setattr(sys, "stdin", None)
    code = cli.main(["chat", "--country", "GB"])
    err = capsys.readouterr().err
    assert code == 2
    assert "there is no input to read from.\nPlease remember, help is available:\n" in err
    assert "Shout" in err and "999" in err
