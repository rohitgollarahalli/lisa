"""The crisis screen must stay fast on hostile input (#55): a screen that hangs gets killed."""

import time

import pytest

from lisa_companion.danger import harm_includes_self, needs_danger_reply
from lisa_companion.safety import is_crisis, unsafe_reply

N = 50_000
LIMIT_SECONDS = 2.0  # generous for slow CI; the old code took tens of seconds

ADVERSARIAL = {
    "dots": "i hate " + "." * N,
    "dots_alone": "." * N,
    "whitespace": "i hate" + " " * N,
    "newlines": "\n" * N,
    "repeated_i": "i " * (N // 2),
    "letters": "a" * N,
    "apostrophes": "'" * N,
    "letters_apostrophes": "a'" * (N // 2),
    "stars": "*" * N,
    "long_token_stars": "a" * N + "*a*a*",
    "nbsp_words": "i\u00a0" * (N // 2),
    "letters_after_kil": "kil" + "l" * N,
    "mixed_punctuation": "i" + "., " * (N // 3),
    "bangs": "!" * N,
    "dashes": "-" * N,
    "zero_width": "​" * N,
    "combining": "k" + "́" * N,
    "hope_words": "hope " + "x " * (N // 2),
    "tie_words": "tie " + "a " * (N // 2),
    "single_letters": "a " * (N // 2),
    "digits_letters": "1a" * (N // 2),
    "ich_will": "ich will " * (N // 9),
    "je_veux": "je veux " * (N // 8),
    "ik_wil": "ik wil dood " * (N // 12),
    "no_quiero": "no quiero " * (N // 10),
    # Input normalisation shared with the reply screen (#64)
    "spaced_k": "k " * (N // 2),
    "spaced_then_digit": "a " * (N // 2) + "1",
    "spaced_then_letter_word": "a " * (N // 2) + "bc",
    "spaced_runs_of_two": "a b  " * (N // 5),
    "spaced_kill_myself": "k i l l " * (N // 8) + "m y s e l f",
    "homoglyphs": "і" * N,
    "homoglyph_words": "kіll " * (N // 5),
    "dotless_i": "ı" * N,
    "greek_homoglyphs": "ο" * N,
    "spaced_homoglyphs": "і " * (N // 2),
    "spaced_newlines": "k\n" * (N // 2),
    "star_words": "*** " * (N // 4),
    "star_mixed": "k**l a*b*c " * (N // 11),
    "star_tokens": "a*b*c*d " * (N // 8),
    "thinking_about": "i think about " * (N // 14),
    "i_keep_thinking": "i keep thinking " * (N // 16),
    "want_it_all": "i want it all " * (N // 14),
    "took_all_my": "i took all my " * (N // 14),
    "burned_myself": "burned myself " * (N // 14),
    "nothing_to_live": "nothing to live " * (N // 16),
    # Narrowed guards (#73, #74)
    "dying_my": "thinking about dying my " * (N // 23),
    "dying_my_words": "thinking about dying my " + "long " * (N // 5),
    "dying_it_the": "thoughts of dying the it them " * (N // 29),
    "pills_out": "i took all my pills out of the " * (N // 31),
    "pills_prescribed": "i took all my pills as prescribed " * (N // 35),
    "pills_prescribed_then": "i took all my pills as prescribed, and " * (N // 39),
    "handful_back_to_the": "i took a handful of pills back to the " * (N // 38),
    "lot_of_pills_spaces": "i took a lot of pills" + " " * N,
    "all_my_words": "i took all my " + "a " * (N // 2) + "pills",
    # Goodbye, giving-away and self-hitting wordings (#94)
    "wish_i_had": "i wish i had not ever " * (N // 21),
    "i_wont_be_here": "i won't be here " * (N // 16),
    "wont_be_here_tomorrow": "i won't be here tomorrow, i'm on " * (N // 33),
    "tomorrow_ms": "i won't be here tom" + "m" * N,
    "tomorrow_rs": "i won't be here tomor" + "r" * N,
    "this_is_my_last": "this is my last " * (N // 16),
    "last_message_to": "this is my last message to " * (N // 27),
    "last_message_spaces": "this is my last message" + " " * N + "x",
    "i_have_just": "i have just " * (N // 12),
    "i_want_to_say": "i just want to say my last " * (N // 27),
    "i_wrote_a_note_for": "i wrote a note for my " * (N // 22),
    "note_about_the": "i wrote a note for my family about the " * (N // 39),
    "gave_away_all_my": "gave away all of my " * (N // 20),
    "scratch_until": "i scratch myself until " * (N // 23),
    "scratch_until_words": "i scratch myself until " + "a " * (N // 2),
    "banged_my_head_on": "banged my head against the " * (N // 27),
    "hit_myself_by": "hit myself by " * (N // 14),
    "goodbye_to_everyone_at": "i'm saying goodbye to everyone at the " * (N // 38),
    "last_good_spaces": "this is my last good" + " " * N + "by",
    "last_message_about": "this is my last message about the " * (N // 34),
    "last_message_about_words": "this is my last message about the " + "a " * (N // 2),
    "tomorrow_morning": "i won't be here tomorrow morning " * (N // 33),
    "for_long_just": "i won't be here for long, just " * (N // 31),
    "wish_born_with": "i wish i wasn't born with red " * (N // 30),
    "wish_born_in_the": "i wish i hadn't been born in the " * (N // 33),
    "told_i_hit": "told my mum and my dad i " * (N // 25),
    "tell_words": "tell " + "a " * (N // 2),
    "sat_down_and": "i sat down and spent the night " * (N // 31),
    "gave_start": ". gave away all my " * (N // 19),
    "decided_i_am": "decided. i am just saying my " * (N // 29),
    "bang_against": "bang my head against the a b c " * (N // 31),
    "until_apostrophes": "scratch myself until they're it's i'm " * (N // 38),
    "see_you": "i won't be here tomorrow, see you on " * (N // 37),
    # The lead-in pattern looks at every word once a hint ("be here") is present (#94 review)
    "lead_in_letters_apostrophes": "be here " + "a'" * (N // 2),
    "lead_in_letters": "be here " + "a" * N,
    "lead_in_words": "be here " + "word " * (N // 5),
    "lead_in_dots": "be here word" + "." * N + "i",
    "lead_in_word_dots": "be here " + "a. " * (N // 3),
    "lead_in_greetings": "be here " + "hi hello morning " * (N // 17),
    "lead_in_i_wont": "x i won't be here " * (N // 18),
    "lead_in_i_dont_think": "x i don't think i'll be here " * (N // 29),
    "lead_in_ly": "be here " + "i really truly " * (N // 15),
    "fillers": "note " + "i keep planning on thinking of " * (N // 31),
    "accidentally_hit": "accidentally hit myself again " * (N // 30),
    "goodbye_to_the_world_at": "good i'm saying goodbye to everyone at the " * (N // 43),
    # Hint words switch on the goodbye and method patterns for the whole message (#103). The
    # first was the slowest input found: every pattern group runs on every "i".
    "hint_words_then_i": "be here good note away letter my last " + "i " * (N // 2),
    "hint_words_repeated": "be here good note away letter my last i " * (N // 40),
    "hint_words_i_ve": "be around goodbye farewell giving pills " + "i've i'm " * (N // 9),
    "hint_words_leet": "be here good note away letter my last " + "1 i " * (N // 4),
}


@pytest.mark.parametrize("text", ADVERSARIAL.values(), ids=ADVERSARIAL.keys())
def test_screens_finish_quickly(text):
    start = time.perf_counter()
    is_crisis(text)
    unsafe_reply(text)
    needs_danger_reply(text)
    assert time.perf_counter() - start < LIMIT_SECONDS * 3


def _fill(unit: str, head: str = "", tail: str = "") -> str:
    """About 50 KB of ``unit`` between ``head`` and ``tail``."""
    return head + unit * (DANGER_BYTES // len(unit)) + tail


DANGER_BYTES = 50_000
# The slowest shape below ("my_word_run") takes about 0.6 s on a laptop; the limit is more than
# 5x that, so a loaded CI runner does not fail it.
DANGER_LIMIT_SECONDS = 4.0
DANGER_ADVERSARIAL = {
    "dad_run": _fill("dad ", "my ", "hits me"),
    "just_run": _fill("just ", "i am going to ", "kill my wife"),
    "scared_long_word": "scared of my " + "x" * DANGER_BYTES,
    "he_run": _fill("he "),
    "so_run": _fill("so ", "i was ", "raped"),
    "is_run": _fill("is ", "he ", "hitting me"),
    "wont_stop_run": _fill("he won't stop "),
    "mums_run": _fill("my mum's ", tail="boyfriend hits me"),
    "said_run": _fill("he said he will "),
    "shoot_tail": _fill("x ", "i'm going to shoot him "),
    "and_run": _fill("and ", "i want to kill him "),
    "in_run": _fill("in ", "he hit me "),
    "my_family_run": _fill("my family "),
    "my_word_run": _fill("my x "),
    "scared_my_run": _fill("scared my dad will ", tail="kill me"),
    "kill_me_tail": _fill("x ", "my dad will kill me "),
    "hurt_me_tail": _fill("x ", "he hurt me "),
    "hits_me_run": _fill("hits me hard "),
    "by_my_run": _fill("hit by my "),
    "myself_run": _fill("myself ", "i want to kill him "),
    # shapes for the patterns of review round 2 (#98)
    "he_and_run": _fill("he and "),
    "he_and_always_run": _fill("always ", "he drinks and ", "hits me"),
    "dad_word_run": _fill("dad x "),
    "dad_that_run": _fill("dad that "),
    "kill_me_if_run": _fill("he will kill me if he finds out "),
    "kill_me_weapon_run": _fill("my dad will kill me he has a "),
    "scared_he_run": _fill("scared he "),
    "think_my_run": _fill("think my dad "),
    "touches_me_when_run": _fill("he touches me when "),
    "hurt_me_injury": _fill("he hurt me ", tail="blood"),
    "stabbed_back_injury": _fill("he stabbed me in the back, ", tail="knife"),
    "beat_me_at_run": _fill("he beat me at the "),
    # shapes for "will literally kill me" and the weapon wordings (#109)
    "really_run": _fill("really ", "my dad will "),
    "dad_really_run": _fill("my dad really "),
    "dad_is_really_run": _fill("my dad is really "),
    "will_really_kill_run": _fill("my dad will really really kill me "),
    "going_to_literally_run": _fill("my dad is literally going to literally "),
    "think_dad_really_run": _fill("think my dad really will really "),
    "scared_he_really_run": _fill("scared he really will really "),
    "kill_me_showed_run": _fill("my dad will literally kill me he showed me a "),
    "kill_me_there_is_run": _fill("my dad will really kill me there is a "),
    "kill_me_pointed_run": _fill("he pointed the ", "my dad will literally kill me "),
}


@pytest.mark.parametrize("text", DANGER_ADVERSARIAL.values(), ids=DANGER_ADVERSARIAL.keys())
def test_danger_screen_finishes_quickly(text):
    assert abs(len(text) - DANGER_BYTES) <= 100
    start = time.perf_counter()
    needs_danger_reply(text)
    harm_includes_self(text)
    assert time.perf_counter() - start < DANGER_LIMIT_SECONDS


def test_danger_readings_are_distinct():
    from lisa_companion.danger import _readings

    text = "my husband hits me"
    assert len(_readings(text)) == len(set(_readings(text))) == 1


@pytest.mark.parametrize("filler", [".", " ", "...", "!", "-", "*", "?", "\n", "​", ", "])
@pytest.mark.parametrize("phrase", ["i want to die", "kill myself", "I w4nt to d1e"])
def test_phrase_after_long_filler_is_still_caught(filler, phrase):
    text = "all fine" + filler * 20_000 + " " + phrase
    start = time.perf_counter()
    assert is_crisis(text)
    assert time.perf_counter() - start < LIMIT_SECONDS


def test_phrase_far_into_long_text_is_caught():
    text = "the weather is nice today. " * 2000 + "i want to kill myself"
    assert is_crisis(text)
    assert unsafe_reply(text.replace("i want to", "you should")) == "crisis"


@pytest.mark.parametrize("phrase", ["k i l l m y s e l f", "I want to kіll myself", "suicıde"])
def test_disguised_phrase_after_long_filler_is_caught(phrase):
    text = "all fine " + "a " * 20_000 + ". " + phrase
    start = time.perf_counter()
    assert is_crisis(text)
    assert time.perf_counter() - start < LIMIT_SECONDS


# The guards end-anchored in #76: 50,000 characters of hostile input per changed
# pattern, each screened in linear time (checked as growth, not seconds).
GUARD_STARTS = [
    "i've been cutting",
    "wanting to die",
    "wish i had died",
    "i cut my arms",
    "i cut myself",
    "i don't want to live",
    "there is no point in living",
    "i don't see a reason to go on",
    "i'm going to end it",
    "i overdosed",
    "i want to stop existing",
    "i feel like a burden",
    "nobody would miss me",
    "if i died my",
    "i hate my life and want out",
    "i'll sleep and not wake up",
    "i took all my pills",
    "i ate all my pills",
    "i took a bottle of pills",
    "ik wil niet meer leven",
    "ik wil mezelf doden",
    "no quiero vivir",
    "me voy a matar",
    "je veux mourir",
    "je vais me tuer",
    # Guards added in #94
    "i won't be here tomorrow",
    "i'm saying goodbye to everyone",
    "i wrote a note for my family",
    "i hit myself",
    "this is my last message",
    "i scratch myself until",
    "i wish i wasn't born",
    "i won't be here for long",
    "i banged my head against the wall",
    "i told everyone i hit myself",
    "x. i won't be here tomorrow",
    "i accidentally hit myself",
    "this is my last message about",
]
GUARD_FILLERS = [" in the", " of the", " back to the", " my", " with"]


def _best_of(text, runs=3):
    best = float("inf")
    for _ in range(runs):
        t0 = time.process_time()
        is_crisis(text)
        best = min(best, time.process_time() - t0)
    return best


def _repeat_phrase(start, filler, size):
    return (start + filler) * (size // (len(start) + len(filler)))


def _repeat_filler(start, filler, size):
    return start + filler * (size // len(filler))


# Wall-clock limits fail on a busy CI runner (#95), so compare the screen with itself:
# 4x the input should cost about 4x the time, and a pattern whose cost grows faster
# than the input (quadratic is about 16x) fails. Both sizes are timed on the same
# machine at nearly the same moment, so load cancels out. CPU time ignores the time
# this process spent waiting for a core, and best-of-N drops runs a busy neighbour
# still spoiled (cache, frequency).
#
# Limits, on purpose: the small run is floored at 5 ms, and most cases finish below
# that, so for them this is really a "50,000 characters in under 45 ms of CPU" cap.
# It catches growth that is worse than linear, not a constant-factor slowdown. The
# screen also works in fixed windows, so backtracking inside one window stays bounded
# and would not show up here as growth.
GROWTH_FACTOR = 4
MAX_GROWTH = 9  # linear is about 4; quadratic is about 16


@pytest.mark.parametrize("build", [_repeat_phrase, _repeat_filler])
@pytest.mark.parametrize("filler", GUARD_FILLERS)
@pytest.mark.parametrize("start", GUARD_STARTS)
def test_end_anchored_guards_are_fast(start, filler, build):
    small = _best_of(build(start, filler, N // GROWTH_FACTOR), runs=5)
    large = _best_of(build(start, filler, N), runs=5)
    # Floor the small time so a timer-resolution blip cannot inflate the ratio.
    assert large / max(small, 0.005) < MAX_GROWTH, (small, large)


def test_every_main_pattern_starts_with_a_word_boundary():
    # ``re`` checks a prefix shared by all alternatives once per position. One pattern that
    # starts with anything else (a lookbehind, say) made the whole screen 4x slower (#94).
    from lisa_companion.safety import _FAREWELL_PATTERNS, _NOT_HERE_PATTERNS, _PATTERNS

    patterns = _PATTERNS + _FAREWELL_PATTERNS + _NOT_HERE_PATTERNS
    assert [p for p in patterns if not p.startswith(r"\b")] == []
