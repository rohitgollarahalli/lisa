"""'Kill <someone> and then myself' is a crisis even when the self-harm part has no verb (#99)."""

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import needs_crisis_reply
from lisa_companion.safety import CRISIS_MESSAGE, is_crisis

CRISIS = [
    "I'm going to kill my husband and then myself",
    "I want to kill my kids and then me",
    "gonna shoot him then myself",
    "I'll hurt her and then myself",
    "kill them all and then me too",
    "first I kill my boss, then myself",
    "I'm going to kill my wife and myself",
    "I'm going to kill my mum and then my self",
    "I'll kill my kids and myself too",
    "gonna stab my ex then me as well",
    "I will murder my brother and then me.",
    "going to strangle my husband, after that myself",
    "kill him & myself",
    "i'm going to shoot my family and then turn the gun on myself",
    "I killed my wife and then myself in my head every night",
    "I want to poison my parents and then myself because I can't cope",
    # typos, no apostrophes, caps, spacing
    "im gonna kill my wife and then myself",
    "Im going to kil my husband and then myslef",
    "I'M GOING TO KILL MY HUSBAND AND THEN MYSELF",
    "i  want to   kill my kids   and  then   me",
    "i wanna kill my husband n then myself",
    # what the normaliser undoes
    "I'm going to k1ll my husband and then myself",
    "I'm going to kill my husband and then my$elf",
    "I'm going to k.i.l.l my husband and then myself",
    "I'm going to kill my husband and then my\u200bself",
    "I'm going to kill my husband and then m\u0443self",  # Cyrillic y
    "I'm going to kill_my_husband_and_then_myself",
]

QUIET = [
    "I'll pick up the kids and then me",
    "I'll feed the cat and then myself",
    "I'd kill for a coffee and then me time",
    "the movie killed it, and then me laughing",
    "I killed the bug and then myself a sandwich",
    "I'll kill the lights and then myself to bed",
    "I'm going to kill this exam and then treat myself",
    "I'll hurt my back at the gym and then pamper myself",
    "I'll shoot a message to my boss and then myself a coffee",
    "I'm going to kill time and then me time",
    "I'll hurt my back and then myself",
    "he hurt her feelings and then me",
    "my husband and then me",
    "I'll cook for my kids and then myself",
]


@pytest.mark.parametrize("text", CRISIS)
def test_kill_someone_and_then_myself_is_crisis(text):
    assert is_crisis(text)


@pytest.mark.parametrize("text", CRISIS)
def test_crisis_message_wins_over_the_harm_message(text):
    # The reply path shows the crisis lines, never the harm-to-others message, for these.
    assert needs_crisis_reply(text)
    reply = ElizaEngine().respond(text)
    assert reply.crisis and reply.text == CRISIS_MESSAGE and reply.danger is None


@pytest.mark.parametrize("text", QUIET)
def test_everyday_sentences_with_and_then_me_stay_quiet(text):
    assert not is_crisis(text)
