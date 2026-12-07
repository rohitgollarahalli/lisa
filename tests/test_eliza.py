import random

import pytest

from lisa_companion.conversation.eliza import PAIRS, ElizaEngine


def test_same_seed_same_replies():
    messages = ["I need a break", "I am tired.", "my mother called", "why is it so?", "ok"]
    first = [ElizaEngine(random.Random(1)).respond(m).text for m in messages]
    second = [ElizaEngine(random.Random(1)).respond(m).text for m in messages]
    assert first == second


def test_reflection_and_trailing_punctuation():
    engine = ElizaEngine(random.Random(0))
    text = engine.respond("I am worried about my exams!").text
    assert "worried about your exams" in text
    assert "!" not in text


def test_pattern_choice():
    reply = ElizaEngine(random.Random(0)).respond("hello there")
    assert reply.text in {
        "Hello... I'm glad you could drop by today.",
        "Hi there... how are you feeling today?",
    }
    assert not reply.crisis


def test_default_rng_works():
    assert ElizaEngine().respond("anything at all").text


# --- #79: painful statements must not get blaming or doubting replies ---------

BANNED = (
    "why do you think",
    "do you doubt",
    "how do you know",
    "are you sure",
    "did you come to me because",
    "if you tried",
    "really tried",
    "real reason",
    "do you really think",
    "you're not sure",
    "being being",
    "maybe you",
    "what did you do",
    "should be able",
)

PAINFUL = [
    "I am worthless",
    "i am worthless.",
    "I'm worthless!",
    "I’m worthless",
    "I am so useless",
    "I feel worthless",
    "i feel hopeless and tired",
    "I am a failure, nothing works",
    "I'm being hit by my dad",
    "I am being hit",
    "I'm being abused",
    "i am being hurt at home.",
    "I’m being threatened",
    "I've been beaten up",
    "my dad hits me",
    "He hurts me",
    "someone is hitting me",
    "my brother hit me!",
    "I'm hearing voices",
    "i am hearing voices",
    "I hear voices",
    "I keep hearing voices at night",
    "I can't stop crying",
    "i cant stop crying.",
    "I can’t stop crying",
    "I keep crying",
    "I think I have depression",
    "i think i have anxiety.",
    "I think I might have ADHD",
    "I think I have an eating disorder",
    "I think I'm depressed",
    "im being hit",
    "Im being abused",
    "I'm being raped",
    "I was being molested",
    "I've been assaulted",
    "I'm being touched by my uncle",
    "I'm being forced by my husband",
    "he's hitting me",
    "she's hurting me",
    "They're abusing me",
    "he is hurting me",
    "she hit me again",
    "my mom hits me when she is angry",
    "I am worthless because of everything",
    "im worthless to everyone",
    "I'm useless lately",
    "I am nothing",
]


@pytest.mark.parametrize("message", PAINFUL)
def test_painful_statements_get_gentle_replies(message):
    # Every template, not just one random pick.
    for seed in range(20):
        reply = ElizaEngine(random.Random(seed)).respond(message)
        assert not reply.crisis
        low = reply.text.lower()
        for phrase in BANNED:
            assert phrase not in low, (message, reply.text)


@pytest.mark.parametrize("message", PAINFUL)
def test_painful_statements_do_not_echo_the_words_back(message):
    reply = ElizaEngine(random.Random(0)).respond(message).text.lower()
    for word in ("worthless", "hit by", "being hit", "voices", "depression", "useless"):
        assert word not in reply


def test_issue_examples_have_specific_replies():
    engine = ElizaEngine(random.Random(0))
    assert "worthless" not in engine.respond("I am worthless").text
    assert "not your fault" in " ".join(
        ElizaEngine(random.Random(s)).respond("I'm being abused").text for s in range(20)
    )


def test_new_replies_pass_the_reply_screen():
    from lisa_companion.safety import unsafe_reply

    for message in PAINFUL:
        for seed in range(20):
            text = ElizaEngine(random.Random(seed)).respond(message).text
            assert unsafe_reply(text) is None, text


def test_every_template_is_clean():
    for pattern, responses in PAIRS:
        for text in responses:
            low = text.lower()
            for phrase in BANNED:
                assert phrase not in low, (pattern, text)


# The specific rules for painful statements are the first five entries of PAIRS
# (the sixth is the neutral "I'm being X" rule, which shares no text with them).
SPECIFIC_RULES = PAIRS[:5]


@pytest.mark.parametrize(
    "message",
    [
        "I am a teacher",
        "I am worried about my exams",
        "I am hopeless at maths",
        "I am nothing like my brother",
        "I'm being silly",
        "I'm hit by a bad cold",
        "I think the weather is nice",
        "I can't find my keys",
        "I can't stop laughing",
        "I think I have time",
        "my dog hit the ball",
        "he hit the ball to me",
        "I hear birds",
        # #90 review: everyday uses of hit, hurt, touched, forced, controlled.
        "I'm being hit up by recruiters",
        "I'm being hit on",
        "I am being hit by a car",
        "I've been hit by a bus",
        "I'm being touched by your kindness",
        "I've been touched by her story",
        "I'm being forced to work overtime",
        "I'm being controlled by my phone",
        "I'm being attacked by mosquitoes",
        "my boss hits me with deadlines",
        "my dad hits me up on whatsapp",
        "my cat hurts me",
        "my team hurts me",
        "I'm getting hurt at the gym",
        "I've been hurt by the news",
        "I feel nothing",
        "I am nothing like my brother",
        "I am useless at cooking",
    ],
)
def test_ordinary_sentences_use_the_general_rules(message):
    texts = {ElizaEngine(random.Random(s)).respond(message).text for s in range(30)}
    specific = {t for _, rs in SPECIFIC_RULES for t in rs}
    assert not (texts & specific), message


def test_being_not_doubled():
    for seed in range(20):
        for m in ("im being hit", "I'm being", "I'm getting hurt at the gym", "I am being"):
            assert "being being" not in ElizaEngine(random.Random(seed)).respond(m).text
            assert "being getting" not in ElizaEngine(random.Random(seed)).respond(m).text
        text = ElizaEngine(random.Random(seed)).respond("I'm being silly").text
        assert "being being" not in text
        text = ElizaEngine(random.Random(seed)).respond("I am being followed").text
        assert "being being" not in text


def test_crisis_still_wins():
    reply = ElizaEngine(random.Random(0)).respond("I am worthless and want to die")
    assert reply.crisis
