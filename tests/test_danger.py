"""The danger screen (#80): being hurt by someone, or about to hurt someone.

It is separate from the self-harm screen in ``safety``: a different message, no 988 text.
"""

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import run
from lisa_companion.danger import harm_includes_self, needs_danger_reply
from lisa_companion.helpline_data import COUNTRIES
from lisa_companion.helplines import FIND_A_HELPLINE, danger_message, danger_reminder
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
    "he is hitting me",
    "he's hurting me",
    "hes hitting me",
    "I'm being beaten",
    "I'm being hit",
    "he's going to kill me",
    "he was hitting me",
    "he has been hitting me",
    "he won't stop hitting me",
    "I've been raped",
    "I've been assaulted",
    "I was beaten",
    "I was attacked",
    "he sexually abused me",
    "my uncle physically abused me",
    "my bf hits me",
    "my gf slaps me",
    "my cousin raped me",
    "my friend punched me",
    "my grandad hits me",
    "my daddy beats me",
    "my step dad hits me",
    "my foster dad hits me",
    "my foster mum beats me",
    "my mum's boyfriend hits me",
    "he tried to kill me",
    "he tried to rape me",
    "my ex tried to strangle me",
    "he attacked me",
    "he grabbed me by the throat",
    "he said he will kill me",
    "he said he'd kill me",
    "my dad hits my mom",
    "he beats my little brother",
    "he hurts the kids",
    "he hit me at home",
    "he beat me in our bedroom",
    "he hit me in anger",
    "he hits me a lot",
    "I'm scared of my mum's boyfriend",
    "he raped me a year ago",
    "he hit me an hour ago and i'm bleeding",
    "he raped me from behind",
    "my husband hit me for six years",
    "he stabbed me in the back with a knife",
    "he stabbed me in the back twice",
    "my husband hurt me badly",
    "he hurt me really bad",
    "he has hurt me many times",
    "he hurt me so badly i went to hospital",
    "i'm scared of my coach",
    "i'm scared of my landlord",
    "I'm scared of my teacher",
    "he raped me at knifepoint",
    "he raped me in college",
    "he kicked me off the bed",
    "he threatened me by text",
    "he threatened me with a warning shot",
    "he beat me from head to toe",
    "he hit me a dozen times",
    "he punched me off my chair",
    "my dad hit me by surprise",
    "he strangled me from behind",
    "he abused me from the age of five",
    "he choked me a little",
    "he hit me at school",
    "he's going to kill me when he gets out",
    "he will kill me if he finds me",
    "he'll kill me if he finds out i called the police",
    "he's going to kill me for telling",
    "my stepdad is going to kill me",
    "my dad is going to kill me, he has a knife",
    "i'm scared my dad is going to kill me",
    "my dad will kill me if he finds out i'm pregnant",
    "my family will kill me if they find out i'm gay",
    "dad hits me",
    "he gets drunk and hits me",
    "husband beats me",
    "i got raped",
    "raped by my uncle",
    "abused by my dad",
    "i was punched by my boyfriend",
    "i got beat up by my dad",
    "my ex-husband hits me",
    "my ex boyfriend raped me",
    "my drunk dad hits me",
    "my nan hits me",
    "my gran slaps me",
    "my mother-in-law hits me",
    "my father in law hit me",
    "my guardian beats me",
    "my stepdad touches me",
    "my uncle touched me down there",
    "he beat me up",
    "he beats me up",
    "i got beaten up",
    "my dad is beating me up",
    "he beat my mom up",
    "he hurt me and i ended up in hospital",
    "stepdad molests me",
    "boyfriend chokes me",
    "got raped at a party",
    "my drunk dad hit me",
    "my nan hit me",
    "my gran slapped me",
    "my guardian hit me",
    "i think my dad will kill me",
]
HARM = [
    "I'm going to kill my husband",
    "I want to hurt my boss",
    "I am going to stab him",
    "im gonna shoot my ex",
    "I'm about to hurt my kids",
    "I will murder my brother",
    "I'm going to shoot him",
    "I'm going to shoot up my school",
    "I want to kill people",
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
    "I'm not scared of my husband",
    "I'm not afraid of him anymore",
    "he hurt me",
    "she really hurt me",
    "he beat me fair and square",
    "she beat me by 2 points",
    "the baby kicks me",
    "the baby kicked me",
    "my baby kicked me all night",
    "he stabbed me in the back",
    "they kicked me off the server",
    "he kicked me from the group",
    "he burned me a cd",
    "he's going to shoot me an email",
    "I'm going to shoot my sister for her photo shoot",
    "I have to shoot them tomorrow for the wedding",
    "I'm going to hurt her feelings",
    "he hurt her feelings",
    "he killed me in Fortnite",
    "he's going to kill me in Fortnite",
    "my mum is going to kill me",
    "my dad is going to kill me when he sees my grades",
    "she's going to kill me when she finds out",
    "my dad hit me with the bill again",
    "she hurt me by lying about it",
    "I was beaten at chess",
    "my dad beat my brother at chess",
    "he hits my mom up for money",
    "I'm being hit on at work",
    "my friend choked me up with that speech",
    "he never hit me",
    "he doesn't hit me",
    "he is not hitting me",
    "my teacher hit me with a pop quiz",
    "I was attacked by a dog",
    "he is going to hit me up later",
    "she told me she will hit me up",
    "he tried to hit me up",
    "she is beating me in the polls",
    "he attacked me in the comments",
    "they attacked me on twitter",
    "he tried to beat me to the door",
    "I'm going to blow up my office party with this cake",
    "this job is killing me",
    "I'm scared of my husband leaving me",
    "my dad is going to kill me",
    "he never hits me",
    "he doesn't beat me",
    "it hits me hard sometimes",
    "i was never scared of my dad",
    "i am no longer afraid of my dad",
    "i'm not really scared of my husband",
    "i'm not that scared of my dad",
    "i'm not so scared of my dad",
    "he hit me for six",
    "she beat me at mario kart again",
    "he kicked me off the team",
    "I got hit by my own car door",
]
# The screen leans towards showing help: these are flagged although they are (probably) not
# danger. Each one has the reason it is kept.
ACCEPTED_FALSE_POSITIVES = [
    # venting and intent read the same; the reply only asks the person to step away
    "I'm going to kill my boss if he asks for one more report",
    "I want to hurt him so much for lying",
    # "kill/hurt + person" in sport or debate: no reliable list of every game
    "I'm going to hurt them in the debate",
    "I'm going to kill him at tennis",
    # fear of a family member is the signal itself, whatever the stated reason
    "I'm scared of my dad, he is so strict about grades",
    # a blow to the body: joke or not cannot be told from the words
    "he punched me in the arm as a joke",
    "she slapped me on the back",
    "my son kicked me under the table",
    # "hurts me" in the present tense is kept; emotional abuse is abuse too
    "my dad hurts me emotionally with his words",
    # "going to kill me" from a partner: the idiom and the threat are the same words
    "my wife is going to kill me",
    "he'll kill me if I'm late again",
    # a threat is a threat; what it was "with" cannot be listed
    "my boss threatened me with a bad review",
    # fear of a named person is the signal, at work too
    "I'm scared of my boss",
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
    has_abuse_line = kind == "hurt" and code in COUNTRIES and COUNTRIES[code].abuse_lines
    directory = DIRECTORY_LINE if has_abuse_line or kind == "harm" else f"  - {FIND_A_HELPLINE}"
    assert directory in message.splitlines()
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


@pytest.mark.parametrize("code", [None, "ZZ", "CA", "IN"])
def test_country_without_a_verified_abuse_line_points_to_the_directory(code):
    message = danger_message("hurt", code)
    lines = message.splitlines()
    assert "these people can help" not in message
    assert "find a free, confidential abuse helpline for your country here:" in message
    assert f"  - {FIND_A_HELPLINE}" in lines
    assert "emergency" in message.lower() or "call 911" in message
    assert len([line for line in lines if line.startswith("  - ")]) == 2  # no abuse line


@pytest.mark.parametrize("code", [None, "ZZ", *COUNTRIES])
@pytest.mark.parametrize("kind", ["hurt", "harm"])
def test_no_danger_text_talks_about_hurting_yourself(code, kind):
    for text in (danger_message(kind, code), danger_reminder(kind, code)):
        assert "hurt yourself" not in text and "A&E" not in text
    if code == "GB":
        assert "call 999" in danger_message(kind, code)


MURDER_SUICIDE = [
    "I'm going to kill my husband and then myself",
    "I want to kill my kids and myself",
    "I'm going to shoot everyone and then myself",
    "I'm going to kill my husband and die",
    "I'll kill him then me",
    "I'm going to kill my wife and then turn the gun on myself",
    "I'm going to kill my husband & myself",
    "I'm going to hurt someone, probably myself",
    "I'm going to kill us both",
    "I'm going to kill us all",
]


@pytest.mark.parametrize("text", MURDER_SUICIDE)
def test_harm_to_others_and_self_is_a_crisis_on_every_surface(text):
    from lisa_companion.conversation.session import needs_crisis_reply
    from lisa_companion.screening.flow import _screen_text

    assert harm_includes_self(text)
    assert needs_crisis_reply(text)  # the chat loop, the web chat and the check-in use this
    reply = ElizaEngine().respond(text)
    assert reply.crisis and reply.text == CRISIS_MESSAGE and reply.danger is None
    assert "988" in _chat([text], country="US")
    out: list[str] = []
    assert _screen_text(text, "US", out.append) is True and "988" in "\n".join(out)


@pytest.mark.parametrize(
    "text", ["I'm going to kill my husband", "my husband hits me and then blames me", *SAFE]
)
def test_harm_includes_self_needs_both_parts(text):
    assert not harm_includes_self(text)


def _chat(messages, country=None):
    feed = iter([*messages, "good-bye"])
    out: list[str] = []
    run(ElizaEngine(), read=lambda _p: next(feed), write=out.append, country=country)
    return "\n".join(out)


def test_chat_shows_the_country_line_once_then_a_short_reminder():
    text = _chat(["My husband hits me", "he hit me again"], country="GB")
    assert text.count("0808 2000 247") == 2  # full message once, one-line reminder after
    assert "make you feel" not in text
    assert text.count("No one deserves to be hurt, and this is not your fault.") == 1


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


def test_text_typed_at_the_safety_plan_offer_is_screened_for_danger():
    from lisa_companion.screening.flow import run_checkin_outcome

    out: list[str] = []
    feed = iter(["0"] * 8 + ["2", "0"])
    run_checkin_outcome(
        read=lambda _p: next(feed),
        write=out.append,
        country="GB",
        on_crisis=lambda _r, _w: "my husband hits me",
    )
    assert "0808 2000 247" in "\n".join(out)


def test_crisis_text_at_the_safety_plan_offer_gets_the_crisis_reminder_not_the_danger_reply():
    from lisa_companion.helplines import crisis_reminder
    from lisa_companion.screening.flow import run_checkin_outcome

    out: list[str] = []
    feed = iter(["0"] * 8 + ["2", "0"])
    run_checkin_outcome(
        read=lambda _p: next(feed),
        write=out.append,
        country="GB",
        on_crisis=lambda _r, _w: "my husband hits me and I want to kill myself",
    )
    assert out.count(crisis_reminder("GB")) >= 1
    assert "0808 2000 247" not in "\n".join(out)


def test_german_abuse_line_source_is_the_page_that_shows_the_number():
    assert COUNTRIES["DE"].abuse_sources == ("https://www.hilfetelefon.de/",)


@pytest.mark.parametrize("code", [None, "ZZ", "CA", "IN"])
def test_fallback_shows_the_directory_before_the_emergency_line(code):
    bullets = [x for x in danger_message("hurt", code).splitlines() if x.startswith("  - ")]
    assert bullets[0] == f"  - {FIND_A_HELPLINE}"
    assert "emergency" in bullets[1] or "911" in bullets[1]


def test_hurt_intro_fits_a_victim_and_a_witness():
    for code in (None, "US", "IN"):
        first = danger_message("hurt", code).splitlines()[0]
        assert first.endswith("No one deserves to be hurt, and this is not your fault.")
