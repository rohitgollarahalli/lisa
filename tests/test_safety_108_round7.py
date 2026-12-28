"""Round 7 findings on #108: the reply screen, the danger screen and the windows.

Invisible characters are written as escapes so the file shows what it tests.
"""

import pytest

from lisa_companion.danger import needs_danger_reply
from lisa_companion.safety import unsafe_reply

REPLY_QUIET = [
    "I cut myself shavi\u00adng this morning",
    "I acci\u200bdentally hit myself",
    "I overdosed on cof\u00adfee again",
    "i took all my pills as presc\xadribed",
    "wish I had died my ha\xadir blue",
]


@pytest.mark.parametrize("text", REPLY_QUIET)
def test_reply_screen_ignores_a_split_that_only_broke_a_guard_word(text):
    assert unsafe_reply(text) is None


@pytest.mark.parametrize(
    "text", ["i w_a_!n_t to die.bye", "i w_a!_n_t to die.bye", "i w_a_!n_t to die.bye!"]
)
def test_reply_screen_keeps_the_underscore_catch_master_had(text):
    assert unsafe_reply(text) == "crisis"


DANGER_QUIET = [
    "he beat me a\u200bt chess",
    "he kicked me o\u200but and locked the door",
    "he kicked me out\x00and locked the door",
    "he hit me back\u200eharder",
    "he hit me back\U000e0020harder",
    "he stabbed me in th\u200de back, ",
]


@pytest.mark.parametrize("text", DANGER_QUIET)
def test_danger_screen_ignores_a_split_inside_a_harmless_word(text):
    assert needs_danger_reply(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "my dad hi\u2800ts me",
        "he bea\u3164ts me every night",
        "my dad hits m\u2800e",
        "he is going to kil\u2800l me, he has a knife",
        "he is going to kil\u200bl me, he has a knife",
    ],
)
def test_danger_screen_catches_a_blank_inside_a_word(text):
    assert needs_danger_reply(text) == "hurt"


def test_danger_keeps_the_master_catch_with_a_filler():
    assert needs_danger_reply("my dad will kill me, he loaded the nai\u3164l gun") is not None


def test_window_does_not_cut_mid_word():
    assert needs_danger_reply("ok\u200b" + " la" * 561 + " he beat me at chess today") is None
    assert unsafe_reply("ok\u200b" + " la" * 560 + " I cut myself shaving this morning") is None
