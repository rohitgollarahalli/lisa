"""The crisis message built from the checked helplines in ``helpline_data``."""

from __future__ import annotations

from lisa_companion.helpline_data import COUNTRIES, DANGER_EMERGENCY, EMERGENCY, Country
from lisa_companion.safety import CRISIS_MESSAGE, CRISIS_REMINDER, US_DEFAULT_LINES

FIND_A_HELPLINE = "https://findahelpline.com"  # free directory run by ThroughLine
_CLOSING = "Please reach out to one of them first. I'm still here if you want to keep typing."


_ALIASES = {"UK": "GB"}


def normalize_country(code: str | None) -> str | None:
    """Upper-case, trimmed code with aliases resolved (UK is GB); empty input is ``None``."""
    if code is None:
        return None
    cleaned = code.strip().upper()
    if not cleaned:
        return None
    return _ALIASES.get(cleaned, cleaned)


def _country(code: str | None) -> Country | None:
    normalized = normalize_country(code)
    return COUNTRIES.get(normalized) if normalized else None


def helpline_lines(code: str | None) -> list[str]:
    """Bullet lines for ``code``; always ends with findahelpline.com and an emergency line.

    Without a (known) country the lines are the generic ones.
    """
    country = _country(code)
    lines: list[str] = []
    if country is None:
        if code is None:
            lines.extend(US_DEFAULT_LINES)  # same source as safety.CRISIS_MESSAGE
        lines.append(f"Find a free, confidential helpline at {FIND_A_HELPLINE}")
        lines.append(EMERGENCY)
    else:
        lines.extend(country.lines)
        lines.append(f"Other places: find a free, confidential helpline at {FIND_A_HELPLINE}")
        lines.append(country.emergency)
    return [f"  - {line}" for line in lines]


def crisis_message(country: str | None = None, closing: str | None = None) -> str:
    """The crisis message for ``country`` (a two-letter code).

    ``None`` with no ``closing`` returns ``safety.CRISIS_MESSAGE`` unchanged. An unknown code
    gives a generic message that points to findahelpline.com; it is never an error.
    ``closing`` replaces the last line ("I'm still here if you want to keep typing."), for
    places where that line would be wrong, such as the check-in.
    """
    if country is None and closing is None:
        return CRISIS_MESSAGE
    intro = (
        "It sounds like you might be going through something really painful, and "
        "I'm only a simple program, so I can't give you the support you deserve.\n"
        "Please talk to someone who can help right now:\n"
    )
    last = _CLOSING if closing is None else closing
    return intro + "\n".join(helpline_lines(country)) + "\n" + last


def crisis_reminder(country: str | None = None) -> str:
    """A compact reminder for ``country``; ``None`` gives ``safety.CRISIS_REMINDER`` exactly.

    For a country (or an unknown code) it lists every helpline, the findahelpline.com
    directory and the emergency line, one per line, with no punctuation after any URL.
    """
    if country is None:
        return CRISIS_REMINDER
    return "Please remember, help is available:\n" + "\n".join(helpline_lines(country))


_HURT_INTRO = (
    "I'm really sorry that is happening. No one deserves to be hurt, and this is not your fault.\n"
    "I'm only a simple program, so I can't keep you safe, "
)
_HURT_WITH_LINES = "but these people can help, for free and in confidence:\n"
# No verified abuse line for the country (or no country): point to the directory only.
_HURT_NO_LINES = "but you can find a free, confidential abuse helpline for your country here:\n"
_HARM_INTRO = (
    "It sounds like you are very angry or upset right now. I'm only a simple program, so I "
    "can't help with this the way a person can.\n"
    "Please step away from the situation and talk to someone now:\n"
)
_DANGER_CLOSING = "I'm still here if you want to keep typing."


def _danger_emergency(country: Country | None) -> str:
    """The emergency line for a danger reply: never the self-harm wording ("hurt yourself")."""
    if country is None:
        return DANGER_EMERGENCY
    return country.danger_emergency or country.emergency


def danger_lines(kind: str, code: str | None) -> list[str]:
    """Bullet lines for a danger message (#80). ``"hurt"``: the country's abuse line if one was
    verified, then findahelpline.com and the emergency line. ``"harm"``: the emergency line and the
    directory. Never contains the self-harm lines (988, Samaritans, ...) or wording."""
    country = _country(code)
    emergency = _danger_emergency(country)
    directory = f"Find a free, confidential helpline at {FIND_A_HELPLINE}"
    if kind != "hurt":
        lines = [emergency, directory]
    elif country is not None and country.abuse_lines:
        lines = [*country.abuse_lines, directory, emergency]
    else:
        lines = [FIND_A_HELPLINE, emergency]  # the intro already says what the link is
    return [f"  - {line}" for line in lines]


def danger_message(kind: str, country: str | None = None) -> str:
    """The reply to someone who is being hurt (``kind="hurt"``) or about to hurt someone
    (``"harm"``). ``None`` or an unknown country gives the generic help only."""
    if kind == "hurt":
        c = _country(country)
        has_lines = c is not None and bool(c.abuse_lines)
        intro = _HURT_INTRO + (_HURT_WITH_LINES if has_lines else _HURT_NO_LINES)
    else:
        intro = _HARM_INTRO
    return intro + "\n".join(danger_lines(kind, country)) + "\n" + _DANGER_CLOSING


def danger_reminder(kind: str, country: str | None = None) -> str:
    """A one-line reminder after the full message has been shown once."""
    c = _country(country)
    emergency = _danger_emergency(c)
    extra = ""
    if kind == "hurt" and c is not None and c.abuse_lines:
        extra = f" {c.abuse_lines[0]}."
    return f"Please remember, help is available. {emergency}{extra}"
