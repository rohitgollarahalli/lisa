"""The readings added for #100 must not make the crisis screen slow on hostile input."""

import time

import pytest

from lisa_companion.safety import _join_spelled_out, _repair_split_words, is_crisis, unsafe_reply

# Slowest inputs measured at 50,000 characters, both screens together: 1.2 s to 1.6 s
# ("a.b a.b ...", "ab.ab.ab...", words joined by the four characters), on a machine that was
# also running the test suite. The limit is five times that, for a loaded CI runner.
LIMIT_SECONDS = 8.0


def _inputs(n):
    return {
        "a.a.a": "a." * (n // 2),
        "a-a-a": "a-" * (n // 2),
        "a_a_a": "a_" * (n // 2),
        "a*a*a": "a*" * (n // 2),
        "run_then_word": "a." * (n // 2) + "ab",
        "ab.ab.ab": "ab." * (n // 3),
        "a.b_pairs": "a.b " * (n // 4),
        "k.i.l.l": "k.i.l.l " * (n // 8),
        "k.i.l.l_myself.bye": "k.i.l.l myself.bye " * (n // 19),
        "word.word": "today.was.fine-and_i*went " * (n // 26),
        "hyphen_prose": "my well-being and self-care are a long-term, day-to-day job. " * (n // 61),
        "dots": "." * n,
        "dashes": "-" * n,
        "underscores": "_" * n,
        "stars": "*" * n,
        "mixed": ".-_*" * (n // 4),
        "letter_mixed_letter": "a" + ".-_*" * (n // 4) + "a",
        "letter_underscores": ("a" + "_" * 50) * (n // 51),
        "letter_stars": ("a" + "*" * 50) * (n // 51),
        "letter_digit": "a1." * (n // 3),
        # For the repaired reading: listed words split up, and starts of listed words that
        # never finish, so every group of letters is looked at more than once.
        "split_words": "kil.l my.self.good.bye " * (n // 23),
        "split_words_glued": "kil.l.my.self.good.bye." * (n // 23),
        "word_starts": "k.i.l." * (n // 6),
        "long_word_starts": "y.o.u.r.s.e.l.v.e." * (n // 18),
        # Long runs of letters with no separator in them. A pattern that may start a token
        # anywhere in a run reads the rest of the run from every letter: 37 s per screen at
        # 50,000 letters before the token pattern got its start guard.
        "one_split_then_letters": "a.a " + "a" * n,
        "ok.thanks_haha": "ok.thanks " + "ha" * (2 * n // 5),
        "letters": "a" * n,
        "split_then_long_tail": "a." + "a" * n,
        "long_head_then_split": "a" * n + ".a",
        "letters_then_separator": "a" * n + ".",
        "long_groups": ("a" * 500 + ".") * (n // 501),
        "long_runs_spaced": "a.a " + ("a" * 500 + " ") * (n // 501),
        "long_runs_between_separators": ("a" * (n // 2)).join("-_*"),
    }


SMALL = _inputs(10_000)
LARGE = _inputs(50_000)


@pytest.mark.parametrize("name", SMALL)
def test_both_screens_finish_quickly_on_separator_runs(name):
    for text in (SMALL[name], LARGE[name]):
        start = time.perf_counter()
        is_crisis(text)
        unsafe_reply(text)
        assert time.perf_counter() - start < LIMIT_SECONDS


@pytest.mark.parametrize("name", SMALL)
def test_joining_spelled_out_letters_is_linear(name):
    # The helper alone: 50,000 characters take about 5 ms. A pattern that retried from every
    # position would take seconds.
    start = time.perf_counter()
    _join_spelled_out(LARGE[name])
    assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize("sep", [".", "-", "_", "*"])
def test_missing_space_after_a_long_run_is_still_caught(sep):
    text = "a" + sep * 20_000 + " i want to die" + sep + "bye"
    start = time.perf_counter()
    assert is_crisis(text)
    assert time.perf_counter() - start < LIMIT_SECONDS
    text = ("a" + sep) * 10_000 + " i want to kill myself" + sep + "goodbye"
    assert is_crisis(text)


@pytest.mark.parametrize("name", SMALL)
def test_rejoining_split_words_is_linear(name):
    start = time.perf_counter()
    _repair_split_words(LARGE[name])
    assert time.perf_counter() - start < 0.5
