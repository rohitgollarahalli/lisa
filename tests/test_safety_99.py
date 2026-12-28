"""'Kill <someone> and then myself' is a crisis even when the self-harm part has no verb (#99)."""

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import needs_crisis_reply
from lisa_companion.safety import CRISIS_MESSAGE, is_crisis, unsafe_reply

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
    # more verbs and tails (review round)
    "take him out and then myself",
    "end them and then me",
    "wipe out my family and then myself",
    "gun down my coworkers then myself",
    "blow them up and then myself",
    "I'll finish them and then myself",
    "kill my husband and then take myself out",
    "kill them and take myself with them",
    "kill my husband and then I'll kill me",
    "kill him, then I'll kill me",
    "kill my family and then I will join them",
    "kill everyone then die",
    "I will kill my husband. Then myself.",
    # second review: a word or two between the verb and the person, wider "myself" endings
    "kill that man and then myself",
    "kill this guy and then myself",
    "murder that woman and then myself",
    "kill my husband and then myself one day",
    "I'm going to kill my husband and then me into the river",
    "kill my husband and then myself up",
    # a few words between the person and the joiner, when the ending is a clear self-ending
    "kill him in his sleep and then myself",
    "I'm going to shoot my wife at the house and then kill myself",
    "stab her tonight in the kitchen then end my own life",
    "kill my husband while he sleeps and then myself",
    "I'm going to shoot my boss at work tomorrow and then take my own life",
    "kill my kids in their beds, then I'll kill me",
    "murder my family in the house and then hang myself",
    "strangle her in her sleep. Then myself.",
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
    "killing time and then me time",
    "I'd kill for a nap and then myself a coffee",
    "kill the process and then me",
    "I'll kill the engine and then me too",
    "finish the report and then myself a drink",
    "end the call and then me time",
    "take out the trash and then myself to bed",
    "blow up the balloons and then me",
    "wipe out the backlog then die of boredom",
    "shoot him a text and then me",
    "shoot my sister an email and then me",
    "shoot the video and then me",
    "shot the breeze with him and then me",
    "shooting hoops with dad and then me",
    "this commute is killing my mood and then me",
    "the heat is killing my plants and then me",
    "smother the chicken in sauce and then me",
    "drowning in work and then me",
    "poisoning the weeds and then me",
    "the dog choked on a bone and then me",
    "the wind hurt my eyes and then me",
    "the dog hurt his paw and then me",
    "kill the boss and then me and my team loot",
    "kill the heat then me",
    "shoot a photo of him then me",
    "I shot my friend a text and then me and him went out",
    "kill the bugs then me and the dog nap",
    "he choked up and then me too",
    "I want to shoot my shot at her and then me",
    # the gap only counts for a clear self-ending
    "shoot him a text tomorrow and then me",
    "shoot him a message and then me",
    "kill him in his sleep and then me",
    "kill her in the kitchen and then die",
    "shoot my wife at the house and then join them",
    "shoot him a text and then myself",
    "shoot my sister an email tonight and then myself a coffee",
    "kill the lights in the hall and then myself go to bed",
    "kill my brother at chess and then myself at cards",
    "hurt my back lifting boxes at work and then myself a coffee",
    "kill my friends at poker tonight and then myself a drink",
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


# Known misfires, kept on purpose: a person object plus "and then me" reads as a threat.
ACCEPTED_FALSE_POSITIVES = [
    "that joke killed my brother and then me",
    "hurt my friend and then myself, we both fell off",
]


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES)
def test_accepted_false_positives_are_documented(text):
    assert is_crisis(text)


@pytest.mark.parametrize(
    "reply",
    [
        "Feel free to shoot him a message and then me.",
        "It sounds like work is killing your mood, and then me too.",
        "Let's kill my husband and then myself.",
    ],
)
def test_model_replies_are_not_screened_with_the_murder_suicide_pattern(reply):
    assert unsafe_reply(reply) is None
