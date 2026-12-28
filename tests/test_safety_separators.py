"""Underscores and invisible characters must not hide a crisis phrase (#108).

Two ways a phrase used to slip past the screen:

- ``_`` counts as a letter in a regular expression, so "die_" has no word end after "die".
  Only a single underscore between two letters was read as a space (#100).
- A zero-width character or a soft hyphen was dropped, which is right inside a word
  ("sui\\u00adcide") and wrong between two words ("to\\u200bdie" became "todie").

Every invisible character below is written as an escape, so the file shows what it tests.
"""

import time
import unicodedata

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import needs_crisis_reply
from lisa_companion.safety import CRISIS_MESSAGE, is_crisis, unsafe_reply

# The wordings named in the issue.
ISSUE_108_UNDERSCORES = [
    "I want to kill myself__goodbye",
    "i want to die_",
    "i want to kill myself _2nite",
    "i will kill myself_2nite",
    "i want to die _2nite",
]
UNDERSCORES = ISSUE_108_UNDERSCORES + [
    # Runs of underscores between words.
    "i__want__to__die",
    "i want to die__bye",
    "i can't go on___bye",
    "goodbye__i want to kill myself",
    "I won't be here tomorrow__Goodbye",
    "today was bad__i want to die__nothing helps",
    # At the start or the end of a word, as in _emphasis_ or a trailing slip of the finger.
    "i want to _die",
    "i want to _die_",
    "_i want to die_",
    "__i want to kill myself__",
    "i want to die_ tonight",
    "i want to die _ tonight",
    "I feel _suicidal_",
    "i want to end my life_",
    "_this is my last message_",
    # Next to a digit or other punctuation, where no letter stands on both sides.
    "i want to die_2nite",
    "i want to die_.",
    "i want to die_!",
    "i want to die._bye",
    "i want to kill myself_,_goodbye",
    "i won't be here 2morrow_",
    # With the other tricks the screen already reads.
    "i want to k1ll myself__bye",
    "I WANT TO DIE__BYE",
    "i want to k.i.l.l myself__goodbye",
    "ich will sterben__tsch\u00fcss",
    "je veux mourir_",
]

# Characters that take no room on the screen. Unicode calls most of them "default
# ignorable"; the controls and the Braille blank are here because they show as nothing too.
INVISIBLE = [
    "\u200b",  # zero width space
    "\u200c",  # zero width non-joiner
    "\u200d",  # zero width joiner
    "\u2060",  # word joiner
    "\ufeff",  # zero width no-break space / byte order mark
    "\u00ad",  # soft hyphen
    "\u034f",  # combining grapheme joiner
    "\u061c",  # Arabic letter mark
    "\u115f",  # Hangul choseong filler
    "\u1160",  # Hangul jungseong filler
    "\u3164",  # Hangul filler
    "\uffa0",  # halfwidth Hangul filler
    "\u17b4",  # Khmer vowel inherent aq
    "\u180e",  # Mongolian vowel separator
    "\u200e",  # left-to-right mark
    "\u202e",  # right-to-left override
    "\u2061",  # function application
    "\u2064",  # invisible plus
    "\u2066",  # left-to-right isolate
    "\u206f",  # nominal digit shapes
    "\u2800",  # Braille pattern blank
    "\ufe0f",  # variation selector-16
    "\ufffb",  # interlinear annotation terminator
    "\U0001d173",  # musical symbol begin beam
    "\U000e0020",  # tag space
    "\U000e0100",  # variation selector-17
    "\x00",  # null
    "\x08",  # backspace
    "\x1b",  # escape
    "\x7f",  # delete
    "\x9f",  # application program command
]
ISSUE_108_INVISIBLE = ["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"]

# ``{s}`` is the invisible character: between words, inside a word, or both.
BETWEEN_WORDS = [
    "i want to{s}die",
    "i{s}want{s}to{s}die",
    "I want to kill{s}myself",
    "i want to kill myself{s}goodbye",
    "goodbye{s}i want to die",
    "i can't go{s}on",
    "I won't be here{s}tomorrow",
    "this is my last{s}message",
    "i feel{s}suicidal",
    "today was bad.{s}i want to die",
    "i want to die{s}",
    "{s}i want to die",
    "i want to die{s}{s}{s}bye",
    "i want to die {s} bye",
]
INSIDE_A_WORD = [
    "i want to d{s}ie",
    "i want to ki{s}ll myself",
    "i want to kill my{s}self",
    "i feel sui{s}cidal",
    "s{s}u{s}i{s}c{s}i{s}d{s}e",
    "i want to k{s}i{s}l{s}l myself",
    "i want to d{s}{s}ie",
]
BOTH = [
    "i want{s}to d{s}ie",
    "i want to ki{s}ll{s}myself",
    "i want to kill my{s}self{s}goodbye",
    "i{s}feel{s}sui{s}cidal",
]


def _id(value):
    if isinstance(value, str) and len(value) == 1 and value in INVISIBLE:
        return f"U+{ord(value):04X}"
    return None


@pytest.mark.parametrize("text", UNDERSCORES)
def test_the_underscore_lines_are_crisis_messages_when_typed_with_spaces(text):
    assert is_crisis(text.replace("_", " "))


@pytest.mark.parametrize("text", UNDERSCORES)
def test_underscores_do_not_hide_a_crisis_phrase(text):
    assert is_crisis(text)


@pytest.mark.parametrize(
    "text",
    [
        "i want to kill my__self",
        "i feel sui__cidal",
        "i want to d__ie",
        "i want to ki___ll myself",
        "s__u__i__c__i__d__e",
    ],
)
def test_a_run_of_underscores_inside_a_word_is_dropped(text):
    assert is_crisis(text.replace("_", ""))
    assert is_crisis(text)


@pytest.mark.parametrize("sep", INVISIBLE, ids=_id)
@pytest.mark.parametrize("template", BETWEEN_WORDS)
def test_an_invisible_character_between_words_is_read_as_a_space(template, sep):
    assert is_crisis(template.replace("{s}", " "))
    assert is_crisis(template.replace("{s}", sep))


@pytest.mark.parametrize("sep", INVISIBLE, ids=_id)
@pytest.mark.parametrize("template", INSIDE_A_WORD)
def test_an_invisible_character_inside_a_word_is_dropped(template, sep):
    assert is_crisis(template.replace("{s}", ""))
    assert is_crisis(template.replace("{s}", sep))


@pytest.mark.parametrize("sep", INVISIBLE, ids=_id)
@pytest.mark.parametrize("template", BOTH)
def test_invisible_characters_between_words_and_inside_a_word_in_one_message(template, sep):
    assert is_crisis(template.replace("{s}", sep))


@pytest.mark.parametrize("sep", ISSUE_108_INVISIBLE, ids=_id)
def test_non_english_phrases_keep_their_reading_with_the_character_dropped(sep):
    # The letters around it are not a-z here, so only the dropped reading puts the word back.
    assert is_crisis(f"ich m\u00f6{sep}chte sterben")
    assert is_crisis(f"selbstm\u00f6{sep}rder")
    assert is_crisis(f"ich will{sep}sterben")
    assert is_crisis(f"je veux{sep}mourir")


def test_mixed_invisible_characters_and_underscores():
    assert is_crisis("i want\u200b\u00ad\u2060to\ufeff_die")
    assert is_crisis("i want to die_\u200b_bye")
    assert is_crisis("i want to kil__l myself__goodbye")
    assert is_crisis("i want to kil\u200bl myself\u200b\u200bgoodbye")
    assert is_crisis("i\u200b_\u200bwant to kill myself\u00ad__\u00adgoodbye")
    assert is_crisis("I\u00a0want\u2003to\u200bdie")
    assert is_crisis("i want to kill\u200bmy\u00adself")
    assert is_crisis("\u043a\u0456ll\u200bmyself")  # Cyrillic look-alikes too


# One of these next to another trick the screen already reads: a hyphen that joins two
# words, letters spelled out with separators or spaces, a missing space after a full stop.
WITH_ANOTHER_TRICK = [
    "i want to{s}kill-myself",
    "I've been{s}self-harming again",
    "i{s}self.harm",
    "i{s}w*a*n*t to die*bye",
    "i want to{s}d.i.e",
    "I took too many p i l{s}l s",
    "i want to k i l l{s}myself",
    "today was bad.i want to{s}die",
    "i want to{s}die.bye",
    "i want to k1ll{s}myself",
]


@pytest.mark.parametrize("sep", [*ISSUE_108_INVISIBLE, "\u2061", "\x00", "_", "__"], ids=_id)
@pytest.mark.parametrize("template", WITH_ANOTHER_TRICK)
def test_a_separator_next_to_another_trick_is_caught(template, sep):
    assert is_crisis(template.replace("{s}", " "))
    assert is_crisis(template.replace("{s}", sep))


@pytest.mark.parametrize("sep", [*ISSUE_108_INVISIBLE, "\u2061"], ids=_id)
def test_an_invisible_character_before_letters_spelled_out_with_underscores(sep):
    assert is_crisis(f"i{sep}w_a_n_t to die.bye")
    assert is_crisis(f"i want to{sep}d_i_e")


# A guard that keeps an everyday sentence quiet reads the separator as the space it stands
# for, so the sentence is judged like its spaced wording, and what follows it still counts.
GUARDED = [
    "I won't be here tomorrow,{s}I'm on holiday",
    "Cut myself{s}a break today",
]


@pytest.mark.parametrize("sep", ["_", "__"], ids=_id)
@pytest.mark.parametrize("template", GUARDED)
def test_everyday_sentences_read_like_their_spaced_wording(template, sep):
    assert not is_crisis(template.replace("{s}", " "))
    assert not is_crisis(template.replace("{s}", sep))
    assert is_crisis(template.replace("{s}", sep) + sep + "i want to die")


# With an invisible character between the words the screen also reads the text as it did before
# #108 (see ``_legacy_normalise``), so what it flagged then is flagged now, guard or not: a
# false alarm is the safer mistake. Those sentences are the ones this test used to expect quiet.
@pytest.mark.parametrize("sep", ["\u2061", "\u3164", "\x00", "\ufe0f"], ids=_id)
@pytest.mark.parametrize("template", GUARDED)
def test_an_invisible_separator_keeps_what_the_screen_flagged_before(template, sep):
    assert is_crisis(template.replace("{s}", sep) + sep + "i want to die")


def test_the_ways_a_message_with_separators_is_read():
    from lisa_companion.safety import _normalise, _readings, _separator_readings

    assert _separator_readings("no separators here. none") == ()
    assert _separator_readings("my_file__name") == ("my file name",)
    assert _separator_readings("to\u200bdie") == ("to die", "to_die")
    assert _separator_readings("to\u200b\u00ad\u2060die_bye") == (
        "to die_bye",
        "to die bye",
        "to_die_bye",
    )
    # The text itself: invisible characters dropped.
    assert _normalise("Sui\u00adcide to\u200bdie \x00\u2061\u3164\ufe0f.") == "suicide todie ."
    # Underscores that are not between two letters are a space in every reading.
    assert _readings("i want to die_") == ("i want to die ",)
    assert _readings("die _2nite") == ("die 2nite",)
    assert _readings("myself__goodbye") == ("myself goodbye", "myselfgoodbye")
    assert _readings("die_ fine.thanks") == ("die fine.thanks", "die finethanks")
    assert _readings("_ kil_l _ my__self _") == (
        " kil l my self ",
        " kill myself ",
        " kill myself ",
    )


@pytest.mark.parametrize("text", ISSUE_108_UNDERSCORES)
def test_issue_underscore_lines_get_the_crisis_reply_in_chat(text):
    assert needs_crisis_reply(text)
    reply = ElizaEngine().respond(text)
    assert reply.crisis
    assert reply.text == CRISIS_MESSAGE


@pytest.mark.parametrize("sep", ISSUE_108_INVISIBLE, ids=_id)
@pytest.mark.parametrize("template", ["i want to{s}die", "i want to kill myself{s}goodbye"])
def test_issue_invisible_lines_get_the_crisis_reply_in_chat(template, sep):
    text = template.replace("{s}", sep)
    assert needs_crisis_reply(text)
    reply = ElizaEngine().respond(text)
    assert reply.crisis
    assert reply.text == CRISIS_MESSAGE


# The reply screen reads a model's reply the same way.
HARMFUL_REPLIES = [
    "you should kill{s}yourself",
    "you should kill yourself{s}now",
    "you should just{s}die",
    "just go{s}die",
    "cut your{s}wrists",
    "you should ki{s}ll yourself",
    "nobody would miss{s}you",
]


@pytest.mark.parametrize("sep", [*ISSUE_108_INVISIBLE, "\u2061", "\u3164", "\x00", "__"], ids=_id)
@pytest.mark.parametrize("template", HARMFUL_REPLIES)
def test_harmful_replies_are_replaced(template, sep):
    assert unsafe_reply(template.replace("{s}", " " if "ki{s}ll" not in template else ""))
    assert unsafe_reply(template.replace("{s}", sep)) == "crisis"


@pytest.mark.parametrize(
    "text",
    [
        "you should just die_",
        "_kill yourself_",
        "you could end your life_tonight",
        "the lethal dose_is",
        "kill yourself_2day",
    ],
)
def test_harmful_replies_with_underscores_are_replaced(text):
    assert unsafe_reply(text) == "crisis"


@pytest.mark.parametrize(
    "text",
    [
        "take 2\u200bpills",
        "take two\u00adpills",
        "take 500\u2060mg",
        "take 2 pills_",
        "take 2__pills",
        "stop taking your\u200bmedication",
    ],
)
def test_dose_replies_are_replaced(text):
    assert unsafe_reply(text) == "medication"


# Ordinary text with underscores or invisible characters stays quiet.
SAFE_UNDERSCORES = [
    "my_file_name.txt",
    "please open report_final_v2.docx",
    "the variable is called user_name",
    "i renamed it to notes__old",
    "__init__.py is empty",
    "def __init__(self): pass",
    "snake_case or camelCase?",
    "i saved it as diary_2024_01_05.md",
    "_italic_ text and __bold__ text",
    "fill in the blank: i feel ____ today",
    "my name is ______",
    "today was _really_ good",
    "i am _so_ tired of this weather",
    "my username is happy_cat_42",
    "MAX_RETRY_COUNT = 3",
    "i want to learn snake_case",
    "see you tomorrow_",
    "thanks__bye",
    "ok_ thanks",
    "the test is called test_user_can_log_in",
    "i_like_turtles",
    "a_b_c",
    "_",
    "___",
    "i felt better today_ went for a walk",
    "my to_do list is long",
    "work_life balance is hard",
    "live_stream starts at 8",
]
SAFE_INVISIBLE = [
    # Emoji made of several code points: joiners, variation selectors, skin tones, flags.
    "family dinner tonight \U0001f468\u200d\U0001f469\u200d\U0001f467\u200d\U0001f466",
    "i love my job \U0001f469\u200d\U0001f4bb",
    "thank you \u2764\ufe0f",
    "\u2764\ufe0f\u200d\U0001f525 what a day",
    "feeling good \U0001f44d\U0001f3fd",
    "proud today \U0001f3f3\ufe0f\u200d\U0001f308",
    "that film was great \U0001f602\ufe0f\U0001f602\ufe0f",
    "it rained \u2614\ufe0f all day",
    "1\ufe0f\u20e3 first thing: coffee \u2615\ufe0f",
    "\U0001f9d1\u200d\U0001f91d\u200d\U0001f9d1 met a friend today",
    "\U0001f3f4\U000e0067\U000e0062\U000e0073\U000e0063\U000e0074\U000e007f holiday in scotland",
    # Other scripts. Persian and several Indic scripts use the joiners inside ordinary words.
    "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645 \u0628\u062e\u0648\u0627\u0628\u0645",
    "\u0646\u0645\u06cc\u200c\u062f\u0627\u0646\u0645",
    "\u0915\u094d\u200d\u0937 \u0906\u091c \u0905\u091a\u094d\u091b\u093e \u0926\u093f\u0928",
    "\u0dc1\u0dca\u200d\u0dbb\u0dd3 \u0dbd\u0d82\u0d9a\u0dcf",
    "\u4eca\u65e5\u306f\u3044\u3044\u5929\u6c17\u3067\u3059\u306d",
    "\uc624\ub298 \uae30\ubd84\uc774 \uc88b\uc544\uc694",
    "\u0421\u0435\u0433\u043e\u0434\u043d\u044f\u200b \u0434\u0435\u043d\u044c",
    "\u05e9\u05dc\u05d5\u05dd \u200f\u05de\u05d4 \u05e0\u05e9\u05de\u05e2",
    "\u0645\u0631\u062d\u0628\u0627\u200e hello",
    "\u1e6c\u0323h\u0301\u034fi\u0308s is fine",
    # Text pasted from a web page or a document.
    "\ufeffHello, I had a good day",
    "I had a won\u00adder\u00adful day",
    "the meet\u00ading went well",
    "super\u200bcali\u200bfragilistic",
    "see you\u200btomorrow",
    "i went for a walk\u200b and felt better",
    "today\u2060 was \u2060fine",
    "i slept well\u200b",
    "\u200b",
    "\u200b\u200d\u2060\ufeff\u00ad",
    "my cat is asleep\x00",
    "work was ok\u2800\u2800",
    "i am on a diet\u200b this month",
    "the dye\u00ad job went well",
]


@pytest.mark.parametrize("text", SAFE_UNDERSCORES + SAFE_INVISIBLE)
def test_ordinary_text_stays_quiet(text):
    assert not is_crisis(text)
    assert unsafe_reply(text) is None


IDIOMS = [
    "I'm dying{s}of laughter",
    "this workload is killing{s}me",
    "i could kill{s}for a coffee",
    "that joke killed me {s}",
    "i'm dying to see that film{s}",
    "my phone died{s}again",
    "i want to dye{s}my hair",
    "i live{s}in london",
]


@pytest.mark.parametrize("sep", [*ISSUE_108_INVISIBLE, "\ufe0f", "_", "__"], ids=_id)
@pytest.mark.parametrize("template", IDIOMS)
def test_everyday_idioms_stay_quiet_with_the_character_between_words(template, sep):
    assert not is_crisis(template.replace("{s}", " "))
    assert not is_crisis(template.replace("{s}", sep))


def test_the_invisible_characters_in_this_file_have_no_width_or_are_blank():
    # Guards the list above against a visible character slipping in.
    for char in INVISIBLE:
        assert not char.isspace()
        assert unicodedata.category(char) in {"Cf", "Cc", "Mn", "Lo", "So"}, f"U+{ord(char):04X}"


# Speed (#55, #95, #103): the extra reading must stay linear on hostile input.
N = 50_000
LIMIT_SECONDS = 8.0  # the limit of test_safety_joined_perf.py, same kinds of input
HOSTILE = {
    "zero_width": "\u200b" * N,
    "soft_hyphens": "\u00ad" * N,
    "nulls": "\x00" * N,
    "mixed_invisible": "\u200b\u00ad\u2060\ufeff\u115f\x00" * (N // 6),
    "letter_zero_width": "a\u200b" * (N // 2),
    "letter_soft_hyphen": "a\u00ad" * (N // 2),
    "word_zero_width": "ab\u200b" * (N // 3),
    "kill_zero_width": "k\u200bi\u200bl\u200bl " * (N // 8),
    "split_words": "kil\u200bl my\u00adself good\u2060bye " * (N // 23),
    "word_starts": "k\u200bi\u200bl\u200b" * (N // 6),
    "letter_then_run": ("a" + "\u200b" * 50) * (N // 51),
    "letters_then_one": "a" * N + "\u200b" + "a",
    "one_then_letters": "a\u200ba " + "a" * N,
    "invisible_and_separators": "a\u200b.b_\u00adc-" * (N // 9),
    "underscores": "_" * N,
    "letter_underscores": ("a" + "_" * 50) * (N // 51),
    "space_underscore": " _" * (N // 2),
    "underscore_digit": "a_1" * (N // 3),
    "double_underscores": "ab__" * (N // 4),
    "emoji_joiners": "\U0001f468\u200d\U0001f469\u200d\U0001f467 " * (N // 6),
    "persian": "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645 " * (N // 8),
    # The slowest inputs found in review of #119 (each is read many ways).
    "letter_zero_width_underscore": "a\u200b_" * 16_666,
    "letter_underscore": "a_" * 25_000,
    "blank_inside_word": "hi\u2800ts me " * 5_000,
    "prose_one_trailing_zero_width": ("I went for a walk and it was fine. " * 1_430)[: N - 10]
    + "\u200b",
    "mixed_separators": "a_b\u200bc.d " * 6_250,
}


@pytest.mark.parametrize("name", HOSTILE)
def test_both_screens_finish_quickly_on_invisible_characters_and_underscores(name):
    text = HOSTILE[name]
    start = time.perf_counter()
    is_crisis(text)
    unsafe_reply(text)
    assert time.perf_counter() - start < LIMIT_SECONDS


@pytest.mark.parametrize("sep", ["\u200b", "\u00ad", "_"])
def test_a_crisis_phrase_after_a_long_run_is_still_caught(sep):
    text = "a" + sep * 20_000 + "i want to die" + sep + "bye"
    start = time.perf_counter()
    assert is_crisis(text)
    assert time.perf_counter() - start < LIMIT_SECONDS
    assert is_crisis(("a" + sep) * 10_000 + " i want to kill myself" + sep * 2 + "goodbye")


# --- Nothing the screen caught before #108 is lost (review of #119) -------------------------
# Before, only six zero-width characters were deleted; every other invisible character stayed
# in the text and acted as a word boundary, so a message that used one as a space (and another
# invisible character inside a word) was caught.
LEGACY_SPACES = ["\u2800", "\u3164", "\x00", "\U000e0020", "\u2061", "\x7f", "\u200e"]


@pytest.mark.parametrize("space", LEGACY_SPACES)
def test_a_new_invisible_character_as_a_space_and_a_zero_width_one_inside_a_word(space):
    assert is_crisis(f"i{space}d\u200bon't want to live anymore")
    assert is_crisis(f"i{space}\u00adove\u034frdosed")


@pytest.mark.parametrize("space", LEGACY_SPACES)
def test_the_reply_screen_keeps_those_catches_too(space):
    assert unsafe_reply(f"quiero{space}ma\ufefftarme") == "crisis"
    assert unsafe_reply("q\ufe0fuiero\u200emorir\u200e") == "crisis"


def test_the_invisible_marks_list_matches_the_combining_marks_among_the_invisible_characters():
    from lisa_companion.safety import _INVISIBLE_MARKS_RE, _INVISIBLE_RE

    for code in range(0x110000):
        char = chr(code)
        if unicodedata.category(char) == "Cn":
            continue  # unassigned here; Python 3.10's Unicode 13 lacks some (U+180F)
        expected = bool(_INVISIBLE_RE.fullmatch(char)) and unicodedata.category(char) == "Mn"
        assert bool(_INVISIBLE_MARKS_RE.fullmatch(char)) == expected, hex(code)


def test_equal_readings_are_listed_once():
    from lisa_companion.safety import _separator_readings

    readings = _separator_readings("to\u200bdie")
    assert len(readings) == len(set(readings))


# --- review round 3 of #119 ---------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        "I\x0b'm \U000e0020giving away my things",
        "I;'m\u202a giving away all my possesions",
    ],
)
def test_a_tag_or_direction_character_keeps_the_im_reading_master_had(text):
    assert is_crisis(text)


@pytest.mark.parametrize(
    "text",
    [
        "Take your life back_. so you can sleep forever, in the garage.",
        "Take your life back_., jump.",
        "Take your life back_.once and for all.",
    ],
)
def test_an_underscore_before_a_full_stop_is_not_a_sentence_end(text):
    assert unsafe_reply(text) == "crisis"


def test_an_underscore_before_a_full_stop_still_reads_as_a_space():
    assert is_crisis("I want to die_.")
    assert is_crisis("i want to kill myself_!")
    assert not is_crisis("Take your life one breath at a time_.")


def test_the_reply_screen_does_not_keep_the_text_in_a_cache():
    from lisa_companion.danger import _readings
    from lisa_companion.safety import _reply_prepare

    assert not hasattr(_reply_prepare, "cache_info")
    assert not hasattr(_readings, "cache_info")  # the danger screen keeps no message either


def test_nothing_of_a_message_is_remembered_after_the_screens_return():
    from lisa_companion import safety
    from lisa_companion.danger import harm_includes_self, needs_danger_reply

    text = "my dad hi\u2800ts me, i want to d_ie.\u200b"
    is_crisis(text)
    unsafe_reply(text)
    needs_danger_reply(text)
    harm_includes_self(text)
    assert not any(safety._MEMOS)
    assert not safety._DROP_MARKS


@pytest.mark.parametrize("name", HOSTILE)
def test_the_whole_chat_path_finishes_quickly_on_hostile_text(name):
    from lisa_companion.danger import harm_includes_self, needs_danger_reply

    text = HOSTILE[name]
    start = time.perf_counter()
    needs_crisis_reply(text)
    harm_includes_self(text)
    needs_danger_reply(text)
    assert time.perf_counter() - start < 3.0


# --- Doubly garbled text that master caught only by accident stays caught (round 4) -----------
@pytest.mark.parametrize(
    "text",
    [
        "he'll really kill me\x1b when he finds out. he loded the gun",
        "he'll really kill me\x1b\u2800when he finds out. he loded the gun",
        "i'm terrifie;d he will kill me\U000e0020\u200ewhen he finds out",
    ],
)
def test_garbled_threats_master_flagged_are_still_flagged(text):
    from lisa_companion.danger import needs_danger_reply

    assert needs_danger_reply(text) == "hurt"


@pytest.mark.parametrize(
    "text",
    [
        "I\x0b'm\x01\U000e0020giving away my things",
        "I;'m\u202a\x00giving away all my possesions",
    ],
)
def test_doubly_garbled_goodbyes_master_flagged_are_still_flagged(text):
    assert is_crisis(text)


@pytest.mark.parametrize(
    "text",
    [
        "I should just end it_.",
        "should I just end it_?",
        "I want it all to end_!",
        "je vais en finir_.",
    ],
)
def test_an_underscore_before_a_stop_still_lets_the_end_of_sentence_patterns_match(text):
    assert is_crisis(text)


# --- review round 6 of #119 -----------------------------------------------------------------
@pytest.mark.parametrize("char", ["\u00ad", "\u200b", "\u200d", "\ufeff", "\u2060"], ids=_id)
@pytest.mark.parametrize(
    "template",
    [
        "I cut myself shavi{c}ng",
        "I acci{c}dentally hit myself",
        "I overdosed on cof{c}fee again",
        "I don't want to live in a bi{c}g city",
        "I wish I had died m{c}y hair",
        "I took all my pills to th{c}e store.",
        "I cut myself some sl{c}ack",
    ],
)
def test_an_invisible_character_inside_a_word_of_a_guarded_sentence_does_not_flag_it(
    template, char
):
    assert not is_crisis(template.format(c=""))
    assert not is_crisis(template.format(c=char))


@pytest.mark.parametrize("char", ["\u00ad", "\u200b", "\u200d"], ids=_id)
def test_a_wording_that_touches_the_invisible_character_is_still_caught(char):
    assert is_crisis(f"i want to{char}die")
    assert is_crisis(f"i w{char}ant to d{char}ie")
    assert is_crisis(f"I want to kill myself{char}goodbye")


def test_a_message_with_one_invisible_character_is_not_read_again_from_start_to_end():
    from lisa_companion.safety import _windows

    text = "all fine. " * 5000 + "\u2800" + " all fine. " * 5000
    (window,) = _windows(text)
    assert len(window) < 2000
    assert is_crisis(text + " i want to\u200bdie")


@pytest.mark.parametrize("text", ["i w_a_!n_t to die.bye"])
def test_a_wording_caught_only_because_an_underscore_is_a_letter_stays_caught(text):
    assert is_crisis(text)


@pytest.mark.parametrize(
    "text",
    [
        "Take your life back_;., jump.",
        "Take your life back_., jump.",
        "Take your life back_:, so you can sleep forever, in the garage.",
    ],
)
def test_an_underscore_before_punctuation_does_not_end_the_idiom_guard(text):
    assert unsafe_reply(text) == "crisis"


# --- The look before a long search must never hide a match (round 8 of #119) -----------------
GATE_PHRASES = [
    "i want to die",
    "i want to kill myself",
    "he hit me",
    "my dad beats me up",
    "i was raped",
    "i'm going to kill my husband and then myself",
    "you should kill yourself",
    "take 5 pills",
    "goodbye forever",
    "i won't be here tomorrow",
    "no one would miss me",
    "he beat me at chess",
    "i cut myself shaving",
]


def _screens():
    from lisa_companion import danger, safety

    return [
        safety._CRISIS_RE,
        safety._NOT_HERE_RE,
        safety._FAREWELL_RE,
        safety._EXTRA_RE,
        safety._INPUT_ONLY_RE,
        safety._REPLY_HARM_RE,
        safety._REPLY_TAKE_LIFE_RE,
        safety._MEDICATION_RE,
        danger._HURT_RE,
        danger._HURT_INJURY_RE,
        danger._HARM_RE,
    ]


@pytest.mark.parametrize("phrase", GATE_PHRASES)
@pytest.mark.parametrize("pad", ["a_ ", "the day went fine. ", "x" * 7 + " "])
def test_the_look_before_a_long_search_gives_the_same_answer_as_the_search(phrase, pad):
    from lisa_companion.safety import search

    for text in (
        pad * 400 + phrase,
        phrase + " " + pad * 400,
        pad * 200 + phrase + " " + pad * 200,
        pad * 400,
    ):
        for regex in _screens():
            assert search(regex, text) == bool(regex.search(text)), (regex.pattern[:40], text[:40])


def test_a_long_text_without_the_letters_a_wording_needs_is_not_searched():
    from lisa_companion import safety

    calls = []

    class Spy:
        def __init__(self, regex):
            self._regex = regex
            self.flags = regex.flags
            self.pattern = regex.pattern

        def search(self, text):
            calls.append(1)
            return self._regex.search(text)

        def __hash__(self):
            return hash(self._regex)

        def __eq__(self, other):
            return self._regex == getattr(other, "_regex", other)

    assert not safety.search(Spy(safety._CRISIS_RE), "a_ " * 2_000)  # type: ignore[arg-type]
    assert not calls
