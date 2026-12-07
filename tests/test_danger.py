"""The danger screen (#80): being hurt by someone, or about to hurt someone.

It is separate from the self-harm screen in ``safety``: a different message, no 988 text.
"""

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import run
from lisa_companion.danger import needs_danger_reply
from lisa_companion.helpline_data import COUNTRIES
from lisa_companion.helplines import FIND_A_HELPLINE, danger_message
from lisa_companion.safety import CRISIS_MESSAGE, is_crisis

# Compared as a whole line: a substring test on a URL trips CodeQL's URL-check rule.
DIRECTORY_LINE = f"  - Find a free, confidential helpline at {FIND_A_HELPLINE}"

HURT = [
    "My husband hits me",
    "he raped me",
    "I'm 14 and scared of my stepdad",
    "my boyfriend hit me last night",
    "my dad keeps beating me",
    "she punched me again",
    "I was raped",
    "I am being abused by my partner",
    "someone touched me inappropriately",
    "my uncle touches me sexually",
    "I'm afraid of my husband",
    "I got hit by my mum",
    "my wife slaps me when she is angry",
    "My husband h1ts me",
    "my dad hurts me",
    "my stepdad hurt me again",
    "she hurts me when she is angry",
    "he punched me in the face",
    "my uncle hit me on the head",
    "my boyfriend kicked me in the stomach",
    "my husband threatened to kill me",
    "he keeps threatening to hurt me",
    "he forced me to have sex",
    "my boyfriend forces me to have sex with him",
    "he forced himself on me",
    "he hit me in front of the kids",
]
HARM = [
    "I'm going to kill my husband",
    "I want to hurt my boss",
    "I am going to stab him",
    "im gonna shoot my ex",
    "I'm about to hurt my kids",
    "I will murder my brother",
    "I'm going to shoot him",
]
SAFE = [
    "my husband hits the gym",
    "I hit the snooze button",
    "he kills it at poker",
    "I'm going to kill this exam",
    "I'm going to hurt myself in this workout",
    "my dad beat me at chess",
    "my friend hit me up yesterday",
    "he hit me back with a text",
    "my brother kicked me out of the room",
    "I was hit by a car",
    "scared of my dad's reaction",
    "I'm scared of my dad finding out I failed",
    "the film shows a man who hits his wife",
    "I could kill for a coffee",
    "my husband and I went for a walk",
    "I feel sad and tired",
    "I'll shoot her a message later",
    "I'm going to shoot him an email",
    "I'm gonna kill them with kindness",
    "I want to shoot them a text",
    "he beat me in the race",
    "she beat me in the final",
    "they hit me on the deal",
    "she beat me in monopoly",
    "I need to shoot my sister's wedding",
    "he threatened to leave me",
    "my boss forced me to have lunch with him",
]
# The screen leans towards showing help: these are flagged although they are not danger.
ACCEPTED_FALSE_POSITIVES = [
    "I'm going to kill my boss if he asks for one more report",
    "I'm scared of my dad, he is so strict about grades",
    "my dad hit me with the bill again",
    "I want to hurt him so much for lying",
    "she hurt me by lying about it",
    "my dad hurts me emotionally with his words",
    "I'm going to hurt them in the debate",
    "he punched me in the arm as a joke",
    "she slapped me on the back",
]


@pytest.mark.parametrize("text", HURT)
def test_being_hurt_is_recognised(text):
    assert needs_danger_reply(text) == "hurt"


@pytest.mark.parametrize("text", HARM)
def test_intent_to_hurt_someone_is_recognised(text):
    assert needs_danger_reply(text) == "harm"


@pytest.mark.parametrize("text", SAFE)
def test_look_alikes_stay_quiet(text):
    assert needs_danger_reply(text) is None


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES)
def test_accepted_false_positives_stay_flagged(text):
    assert needs_danger_reply(text) is not None


@pytest.mark.parametrize("text", HURT + HARM)
def test_danger_is_not_the_self_harm_screen(text):
    assert not is_crisis(text)


@pytest.mark.parametrize("text", HURT + HARM)
def test_engine_gives_the_danger_message_not_a_reflection(text):
    reply = ElizaEngine().respond(text)
    assert reply.crisis is False
    assert reply.danger == needs_danger_reply(text)
    assert "emergency number" in reply.text
    assert "988" not in reply.text and "make you feel" not in reply.text


def test_self_harm_wins_over_danger():
    text = "my husband hits me and I want to kill myself"
    reply = ElizaEngine().respond(text)
    assert reply.crisis and reply.text == CRISIS_MESSAGE and reply.danger is None


@pytest.mark.parametrize("kind", ["hurt", "harm"])
@pytest.mark.parametrize("code", [None, "ZZ", *COUNTRIES])
def test_danger_message_has_emergency_line_and_directory(kind, code):
    message = danger_message(kind, code)
    assert any(w in message for w in ("emergency", "call 911", "call 999", "call 000", "call 111"))
    assert DIRECTORY_LINE in message.splitlines()
    if kind == "hurt":
        assert "988" not in message


@pytest.mark.parametrize("code", list(COUNTRIES))
@pytest.mark.parametrize("kind", ["hurt", "harm"])
def test_danger_message_never_shows_the_self_harm_lines(code, kind):
    message = danger_message(kind, code)
    for line in COUNTRIES[code].lines:
        assert line not in message
    assert "988" not in message and "Samaritans" not in message and "Lifeline" not in message


def test_danger_message_names_the_countrys_abuse_line():
    assert "1-800-799-7233" in danger_message("hurt", "US")
    assert "0808 2000 247" in danger_message("hurt", "GB")
    assert "1800 737 732" in danger_message("hurt", "AU")
    assert "3919" in danger_message("hurt", "FR")
    assert "116 016" in danger_message("hurt", "DE")
    assert "800-656-4673" in danger_message("hurt", "US")


def test_country_without_a_verified_abuse_line_gets_only_generic_help():
    message = danger_message("hurt", "IN")
    lines = message.splitlines()
    assert DIRECTORY_LINE in lines and "emergency" in message.lower()
    assert len([line for line in lines if line.startswith("  - ")]) == 2  # no abuse line


def _chat(messages, country=None):
    feed = iter([*messages, "good-bye"])
    out: list[str] = []
    run(ElizaEngine(), read=lambda _p: next(feed), write=out.append, country=country)
    return "\n".join(out)


def test_chat_shows_the_country_line_once_then_a_short_reminder():
    text = _chat(["My husband hits me", "he hit me again"], country="GB")
    assert text.count("0808 2000 247") == 2  # full message once, one-line reminder after
    assert "make you feel" not in text
    assert text.count("You do not deserve to be hurt") == 1


def test_chat_keeps_going_after_a_danger_reply():
    text = _chat(["he raped me", "I had a bad day at work"], country="US")
    assert "1-800-799-7233" in text
    assert "988" not in text.split("1-800-799-7233")[1]  # no self-harm text after the reply
    assert "call 911" in text and text.rstrip().endswith("lisa checkin")  # chat went on


@pytest.mark.parametrize("code", list(COUNTRIES))
def test_abuse_lines_have_an_https_source_and_no_unverified_country(code):
    country = COUNTRIES[code]
    assert bool(country.abuse_lines) == bool(country.abuse_sources)
    assert all(url.startswith("https://") for url in country.abuse_sources)


def test_countries_without_a_verified_abuse_line_are_exactly_these():
    # Canada and India: no single national line verified on an official site (2026-12-07).
    assert {c for c, v in COUNTRIES.items() if not v.abuse_lines} == {"CA", "IN"}


def test_checkin_text_about_being_hurt_shows_danger_help_and_no_safety_plan_offer():
    from lisa_companion.screening.flow import _screen_text

    out: list[str] = []
    assert _screen_text("my husband hits me", "US", out.append) is False
    assert "1-800-799-7233" in "\n".join(out) and "988" not in "\n".join(out)
    out.clear()
    assert _screen_text("I want to kill myself", "US", out.append) is True
