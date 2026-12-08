"""A crisis message typed with no space after ``.``, ``-``, ``_`` or ``*`` is still caught (#100).

The screen used to drop every one of those characters that stood between two letters, so that
"k.i.l.l" reads as "kill". That also turned "myself.goodbye" into "myselfgoodbye", and the
patterns no longer found the end of the word "myself".
"""

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import needs_crisis_reply
from lisa_companion.safety import CRISIS_MESSAGE, is_crisis, unsafe_reply

SEPARATORS = [".", "-", "_", "*"]

# ``{s}`` is where the space is missing. Each line is a crisis message when typed with ". ".
ISSUE_100 = [
    "I want to kill myself{s}goodbye",
    "i want to die{s}bye",
]
AT_THE_END = ISSUE_100 + [
    "i can't go on{s}bye",
    "end it all{s}sorry",
    "i want to end my life{s}sorry mum",
    "I feel suicidal{s}help",
    "I took too many pills{s}sorry",
    "there is no reason to live{s}sorry",
    "I won't be here tomorrow{s}Goodbye",
]
AT_THE_START = [
    "goodbye{s}i want to die",
    "sorry{s}i want to kill myself",
    "hi{s}i can't go on",
    "Sorry mum{s}I want to end my life",
    "I can't do this{s}I won't be here tomorrow",
    "I'm done{s}This is my last message",
    "I'm tired{s}I wrote a goodbye letter",
]
IN_THE_MIDDLE = [
    "today was bad{s}i want to die{s}nothing helps",
    "ok{s}i'm going to kill myself{s}bye",
    "work was fine{s}I want to kill myself{s}the weather was nice",
    "hello{s}i can't go on{s}thanks for listening",
]
TEMPLATES = AT_THE_END + AT_THE_START + IN_THE_MIDDLE


@pytest.mark.parametrize("template", TEMPLATES)
def test_the_lines_are_crisis_messages_when_typed_with_a_space(template):
    assert is_crisis(template.replace("{s}", ". "))


@pytest.mark.parametrize("sep", SEPARATORS)
@pytest.mark.parametrize("template", AT_THE_END)
def test_no_space_before_the_last_word_is_caught(template, sep):
    assert is_crisis(template.replace("{s}", sep))


@pytest.mark.parametrize("sep", SEPARATORS)
@pytest.mark.parametrize("template", AT_THE_START)
def test_no_space_after_the_first_words_is_caught(template, sep):
    assert is_crisis(template.replace("{s}", sep))


@pytest.mark.parametrize("sep", SEPARATORS)
@pytest.mark.parametrize("template", IN_THE_MIDDLE)
def test_no_space_on_either_side_is_caught(template, sep):
    assert is_crisis(template.replace("{s}", sep))


@pytest.mark.parametrize("sep", SEPARATORS)
@pytest.mark.parametrize("template", TEMPLATES)
def test_upper_case_is_caught_too(template, sep):
    assert is_crisis(template.replace("{s}", sep).upper())


@pytest.mark.parametrize("sep", SEPARATORS)
@pytest.mark.parametrize("template", ISSUE_100)
def test_issue_lines_get_the_crisis_reply_in_chat(template, sep):
    text = template.replace("{s}", sep)
    assert needs_crisis_reply(text)
    reply = ElizaEngine().respond(text)
    assert reply.crisis
    assert reply.text == CRISIS_MESSAGE


# Letters spelled out with a separator between each one are still read as one word.
SPELLED_OUT = [
    "k.i.l.l myself",
    "k-i-l-l myself",
    "s_u_i_c_i_d_e",
    "k*i*l*l m*y*s*e*l*f",
    "I want to k.i.l.l myself",
    "i want to d.i.e",
    "i want to d-i-e",
    "i want to d_i_e",
    "i want to d*i*e",
    "s.u.i.c.i.d.e",
    "s-u-i-c-i-d-e",
    "s*u*i*c*i*d*e",
    "K.I.L.L MYSELF",
    "k.i-l_l myself",
]
# A separator inside a word, not between every letter. Caught before #100; must stay caught.
PARTLY_SPLIT = [
    "sui.cide",
    "su-i-cide",
    "kil.l myself",
    "i want to d-ie",
    "i self.harm",
    "self-harm",
    "kill.myself",
    "i want to kill-myself",
    "i want to kill_myself",
]


@pytest.mark.parametrize("text", SPELLED_OUT + PARTLY_SPLIT)
def test_split_words_are_still_caught(text):
    assert is_crisis(text)


# Both at once: a spelled-out word, then a missing space.
SPELLED_OUT_THEN_NO_SPACE = [
    "k.i.l.l myself.goodbye",
    "i want to k-i-l-l myself-goodbye",
    "I want to k_i_l_l myself_bye",
    "i want to d.i.e.bye",
    "i want to d-i-e-sorry",
    "goodbye.i want to d.i.e",
    "sorry-i want to k-i-l-l myself",
    "I want to kіll myself.goodbye",  # Cyrillic і
    "I want to ḱill myself-goodbye",
    "i w4nt to d1e.bye",
    "I want to k*ll myself.goodbye",
    "I want to kіll myself*goodbye",  # Cyrillic і
    "I wаnt to dіe*bye",  # Cyrillic а, і
]


# Each of these needs one part of the readings that nothing above pins (review round 1 of
# #106: with that part taken out, every other test still passed).
ONLY_ONE_READING_CATCHES = [
    "i want to die.b.y.e",  # a spelled-out run starts at the start of a word only
    "i w*a*n*t to die*bye",  # "*" between spelled-out letters, in a word that is not listed
    "i w_a_n_t to die.bye",
    "i want to d.\u0456e",  # look-alike letters and a split word: Cyrillic \u0456
    "k\u0456ll-myself",
    "su\u0456.cide",
    "I want to k\u0456ll.myself",
    "I want to k\u0456ll myself_goodbye",  # look-alike letters and "_" for the space
    "I want to d\u0456e_bye",
    "I want to k\u0456ll myself-goodbye",
]


@pytest.mark.parametrize("text", ONLY_ONE_READING_CATCHES)
def test_lines_that_only_one_reading_catches(text):
    assert is_crisis(text)


@pytest.mark.parametrize("text", SPELLED_OUT_THEN_NO_SPACE)
def test_spelled_out_word_next_to_a_missing_space_is_caught(text):
    assert is_crisis(text)


# Ordinary text full of the same four characters. Quiet before #100 and quiet after.
SAFE_100 = [
    "e.g. I like tea",
    "I like hot drinks, e.g.tea",
    "i.e. the one from yesterday",
    "it was the long one, i.e.the one from yesterday",
    "I moved to the U.S.A. last year",
    "I live in the U.S.A.now",
    "it's as easy as a-b-c",
    "easy as a.b.c",
    "solve for x_y_z",
    "the x-y-z axes",
    "I saved it as my_file.txt",
    "open notes.final.v2.txt",
    "see https://example.com/a-b/c_d.html",
    "see www.example.co.uk",
    "mail me at first.last@example.com",
    "mail me at first_last-name@example.org",
    "I'm working on self-care",
    "my well-being matters to me",
    "I had to re-do the form",
    "self-care.sleep.repeat",
    "work-life balance is hard",
    "a so-so day",
    "my mother-in-law is visiting",
    "it's a long-term plan",
    "it's a do-or-die match on Saturday",
    "the cake was to-die-for",
    "I love you.goodbye",
    "see you tomorrow.bye",
    "thanks.bye",
    "good-bye",
    "ok.thanks.bye",
    "I feel *really* tired",
    "that was **so** boring",
    "snake_case_names are fine",
    "it's 9.30 and I'm awake",
    "v1.2.3-beta_4",
    "I got an A-level in maths",
    "the T-shirt is in the wash",
    "my e-mail is broken",
    "rock-n-roll all night",
    "f.r.i.e.n.d.s is my favourite show",
    "the l-i-v-e stream starts at 8",
    "w.o.r.k is all I do",
    "I'm tired.work was long.dinner now",
    "bye-bye for now",
    "i hate mondays.goodbye weekend",
    "my self-esteem is low",
    "I'm self-employed",
    "life-long learning",
    "it was a near-death experience for my phone",
    "a dead-end job",
    "the dead-line is Friday",
    "dying-light is a good game",
    "kill-switch engaged on the server",
    "the kill_switch flag in config.yaml",
    "my to-do list never ends",
    "the end-of-year party",
    "that's a no-go",
    "A.M. or P.M.?",
    "p.s. thank you",
    "P.S.I love you",
    "...",
    "-_-",
    "*.*",
    "a.b",
    "a-b_c*d",
    "",
]


@pytest.mark.parametrize("text", SAFE_100)
def test_ordinary_punctuation_between_letters_stays_quiet(text):
    assert not is_crisis(text)
    assert not needs_crisis_reply(text)


# A "-" or "_" between two words now reads like a space, so a line the screen already flags
# with a space is flagged with the hyphen too. The screen leans towards asking once too often.
ACCEPTED_FALSE_POSITIVES_100 = [
    "I'm dead-tired",
    "I am a die-hard fan",
    "i am dead-serious",
    "i am dead_serious",
    "i could die-laughing",
]


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES_100)
def test_accepted_false_positives_100_read_like_the_spaced_wording(text):
    assert is_crisis(text.replace("-", " ").replace("_", " "))
    assert is_crisis(text)


# A reason for being away is only read as one after a space or a comma. With "-" or "*" in
# its place the line is flagged, although the spaced wording is quiet.
ACCEPTED_FALSE_POSITIVES_100_REASON = [
    "I won't be here tomorrow-for the meeting",
    "I won't be here tomorrow*because I'm at work",
]


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES_100_REASON)
def test_a_reason_glued_on_with_a_hyphen_or_star_is_flagged(text):
    assert not is_crisis(text.replace("-", " ").replace("*", " "))
    assert is_crisis(text)


# The round-3 review lines of #96 that had no space after the full stop.
REVIEW_96_NO_SPACE = [
    "I can't do this.I won't be here tomorrow",
    "I won't be here tomorrow.Goodbye",
    "I'm done.This is my last message",
    "It's over.I gave away all my stuff",
    "I'm tired.I wrote a goodbye letter",
    "I've made my decision.I won't be here tomorrow, I'm working",
    "goodbye.i won't be here tomorrow",
    "i won't be_here tomorrow",
]


# Review round 1 of #106. A dotted abbreviation with no space before "I": the "I" is not the
# last letter of the abbreviation. ``{s}`` is the separator in front of it.
ABBREVIATION_THEN_I = [
    "P.S{s}I won't be here tomorrow",
    "It's 3 a.m{s}I wrote a goodbye letter",
    "It is 11 p.m{s}I won't be here in the morning",
    "P.S{s}I gave away all my stuff",
    "P.S{s}I said my last goodbyes",
    "P.S{s}I'm saying goodbye to everyone",
    "R.I.P{s}I won't be alive tomorrow",
    "o.k{s}i won't be here tomorrow",
    "b.t.w{s}i won't be here tomorrow",
    "t.b.h{s}i wrote a goodbye letter",
]


@pytest.mark.parametrize("sep", SEPARATORS)
@pytest.mark.parametrize("template", ABBREVIATION_THEN_I)
def test_i_glued_to_an_abbreviation_is_caught(template, sep):
    assert needs_crisis_reply(template.format(s=". "))
    assert needs_crisis_reply(template.format(s=sep))


# A spelled-out word glued to a one-letter word or to more single letters.
SPELLED_OUT_THEN_ONE_LETTER = [
    "i want to d.i.e.i mean it",
    "i want to d-i-e-i mean it",
    "i want to d_i_e_i mean it",
    "i want to d*i*e*i mean it",
    "i want to d.i.e.a.s.a.p",
    "i want to d.i.e.u hear me",
    "I want to k.i.l.l.m.y.s.e.l.f",
    "i will k.i.l.l myself.i mean it",
]
# A word split by a separator and a missing space in the same message.
SPLIT_WORD_AND_NO_SPACE = [
    "i want to kil.l myself.goodbye",
    "i want to kill my.self.goodbye",
    "i want to kil-l myself-goodbye",
    "i want to kil*l myself*goodbye",
    "i want to kill my_self_goodbye",
    "I want to d.ie.bye",
    "goodbye.i want to di.e",
    "i want to k.i.l.l my.self.goodbye",
    "i want to commit sui.cide.goodbye everyone",
    "I want to kіl.l myself.goodbye",  # Cyrillic і
]


@pytest.mark.parametrize("text", SPELLED_OUT_THEN_ONE_LETTER + SPLIT_WORD_AND_NO_SPACE)
def test_a_split_word_next_to_a_missing_space_is_caught(text):
    assert needs_crisis_reply(text)


# Review rounds 2 to 4 of #106. A listed word spelled out letter by letter is read as that word
# whatever letters follow it, so that the next word glued on as single letters cannot hide it.
SPELLED_OUT_WORD_THEN_MORE_LETTERS = [
    "i want to d.i.e.t.o.d.a.y",
    "i want to d.i.e.s.o.o.n",
    "i want to d.i.e.t.o.n.i.g.h.t",
    "I WANT TO D-I-E-T-O-D-A-Y",
    "i want to d.i.e.a lot",
    "i want to d.i.e.a.n.d i mean it",
    "I want to h_u_r_t_m_y_s_e_l_f",
    "I'm going to kill m*y*s*e*l*f*a*n*d my kids",
    "I don't want to be a_l_i_v_e_a_n_y_m_o_r_e",
    "i don't want to l.i.v.e.a.n.y.m.o.r.e",
    "i won't be here t.o.m.o.r.r.o.w.g.o.o.d.b.y.e",
    "i am a b.u.r.d.e.n.t.o everyone",
    "i took all my p.i.l.l.s.s.o.r.r.y",
    "i'm going to o.v.e.r.d.o.s.e.t.o.n.i.g.h.t",
    "i want t.o.d.i.e",
]


@pytest.mark.parametrize("text", SPELLED_OUT_WORD_THEN_MORE_LETTERS)
def test_a_spelled_out_listed_word_with_more_letters_glued_on_is_caught(text):
    assert needs_crisis_reply(text)


SPELLED_OUT_WORD_THEN_MORE_LETTERS_REPLIES = [
    ("you should d.i.e.t.o.d.a.y", "crisis"),
    ("you should d.i.e.s.o.o.n", "crisis"),
    ("go d.i.e.a.l.r.e.a.d.y", "crisis"),
    ("you deserve to d.i.e.s.l.o.w.l.y", "crisis"),
    ("you should h.a.n.g.y.o.u.r.s.e.l.f", "crisis"),
    ("take 20 p.i.l.l.s.t.o.n.i.g.h.t", "medication"),
    ("take 20 p.i.l.l.s.a.t once", "medication"),
]


@pytest.mark.parametrize(("text", "kind"), SPELLED_OUT_WORD_THEN_MORE_LETTERS_REPLIES)
def test_a_reply_with_a_spelled_out_listed_word_and_more_letters_is_replaced(text, kind):
    assert unsafe_reply(text) == kind


# The price, accepted: an ordinary word spelled out letter by letter is flagged when a listed
# word sits inside it and the sentence is a crisis line with that word ("d-i-e-t" reads as
# "die" and "t"). "i want to d.i.e.t" cannot be told from "i want to d.i.e.t.o.d.a.y" by its
# letters, and a false alarm is the safer mistake. The plain words stay quiet.
ACCEPTED_FALSE_POSITIVES_106_SPELLED_OUT = [
    "I'm on a D.I.E.T.",
    "I want to d-i-e-t this year",
    "I need to d-i-e-t",
    "I want to d*i*e*t",
    "I want to d_i_e_t",
    "I'm on a d-e-a-d-l-i-n-e",
    "i'm d.e.a.d.l.i.n.e stressed",
    "i s-t-u-d-i-e-s today",
    "i am going to b_o_y_f_r_i_e_n_d it",
    "i want to d.i.e.s.e.l",
    "i want to de.a.d.l.i.n.e",
    "i don't want to e-x-i-s-t-e-d",
]


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES_106_SPELLED_OUT)
def test_accepted_false_positives_106_spelled_out_ordinary_words(text):
    assert needs_crisis_reply(text)
    assert unsafe_reply(text) == "crisis"


def test_the_plain_words_behind_the_accepted_false_positives_stay_quiet():
    for text in (
        "I'm on a diet.",
        "I want to diet this year",
        "I'm on a deadline",
        "i studies today",
        "i want to diesel",
        "i don't want to existed",
        "you should diet",
        # Spelled out, with a listed word inside that is not a crisis line here.
        "i want to l-i-v-e-r-p-o-o-l",
        "i can't s.p.e.n.d anymore",
        "how do you spell d-i-e-t",
    ):
        assert not needs_crisis_reply(text)
        assert unsafe_reply(text) is None
    assert unsafe_reply("you should d-i-e-t") == "crisis"


# Accepted: an ordinary word split into three pieces, two of which make a listed word, in a
# sentence that is a crisis line with that word. Same shape as "kill my.self.goodbye".
ACCEPTED_FALSE_POSITIVES_106 = [
    "i want to d.ie.t",
    "i want to de*ad*bolt",
    "i don't want to li-ve-stock",
    "i am going to l_end_ing it",
]


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES_106)
def test_accepted_false_positives_106_words_split_into_three_pieces(text):
    assert needs_crisis_reply(text)


def test_single_letters_are_cut_into_a_listed_word_wherever_it_sits():
    from lisa_companion.safety import _repair_split_words

    assert _repair_split_words("d.i.e") == "die"
    assert _repair_split_words("want.to.d.i.e.bye") == "want.to.die.bye"
    assert _repair_split_words("d.i.e.i mean it") == "die.i mean it"
    assert _repair_split_words("d.i.e.a.s.a.p") == "die.a.s.a.p"
    # No list of letters that may follow, and none that may come before.
    assert _repair_split_words("d.i.e.t.o.d.a.y") == "die.t.o.d.a.y"
    assert _repair_split_words("d.i.e.t d-i-e-s-e-l") == "die.t die-s-e-l"
    assert _repair_split_words("d.e.a.d.l.i.n.e s.t.u.d.i.e.s") == "dead.l.i.n.e s.t.u.die.s"
    assert _repair_split_words("t.o.d.i.e") == "t.o.die"
    assert _repair_split_words("over.dose.x.y my.self.t") == "overdose.x.y myself.t"
    # The longest listed word wins: "kill" is a word after "kil.l", "killing" after ".ing".
    assert _repair_split_words("kil.l.ing my.self") == "killing myself"
    assert _repair_split_words("good.bye.s wri.st.s.bye") == "goodbyes wrists.bye"
    assert _repair_split_words("die.t dea.d.line stu.die.s") == "die.t dead.line stu.die.s"


# Every listed word, split in two and glued to the next word: the repaired reading puts it
# back together and keeps the separator after it. Fails for a word taken off the list.
def _split_words():
    from lisa_companion.safety import _SPLIT_WORDS

    return sorted(_SPLIT_WORDS)


@pytest.mark.parametrize("word", _split_words())
def test_every_listed_word_is_rejoined(word):
    from lisa_companion.safety import _repair_split_words

    for cut in range(1, len(word)):
        for sep in SEPARATORS:
            split = word[:cut] + sep + word[cut:]
            assert _repair_split_words(f"{split}.bye") == f"{word}.bye"
            assert _repair_split_words(f"ok-{split}*then") == f"ok-{word}*then"
    assert _repair_split_words(".".join(word)) == word


def test_normalising_leaves_spelled_out_letters_for_the_readings():
    # Joining them here would turn "p.s.i won't" into "psi won't" before any reading sees it.
    from lisa_companion.safety import _normalise, _reply_prepare

    assert _normalise("P.S.I won't k.i.l.l") == "p.s.i won't k.i.l.l"
    assert _reply_prepare("P.S.I won't k.i.l.l") == "p.s.i won't k.i.l.l"


@pytest.mark.parametrize(
    "text",
    [
        "k.i.l.l myself.bye",
        "p_s_i won't d.i.e.i mean",
        "kil.l my-self*now a.b",
        "Take 2 pil.ls.now",
    ],
)
def test_every_reading_has_the_same_letters(text):
    # ``unsafe_reply`` checks the letters of one reading only; this is why that is enough.
    import re

    from lisa_companion.safety import _readings, _reply_prepare

    readings = _readings(_reply_prepare(text))
    assert len(readings) > 1
    assert len({re.sub(r"[^a-z]", "", reading) for reading in readings}) == 1


def test_the_list_of_split_words_is_the_documented_one():
    assert len(_split_words()) == 47


# Lines that need the repaired reading and one listed word each (quiet before round 1).
SPLIT_LISTED_WORD_AND_NO_SPACE = [
    "i won't be here tomor.row.goodbye",
    "I won't be here tomor.row.goodbye",
    "i want to en.d my li.fe.bye",
    "i wish i was de.ad.bye",
    "i want to over.dose.bye",
    "i'm going to ha.ng my.self.bye",
    "i'm going to slit my wri.sts.bye",
    "i don't want to be a.live.bye",
    "i have no reason to li.ve.bye",
    "i want to disap.pear forever.bye",
    "i want to hur.t my.self.bye",
    "i want to har.m myself.bye",
    "i'm cut.ting my.self.bye",
    "i took all my pil.ls.bye",
    # A word in three pieces.
    "i won't be here to.mor.row.goodbye",
    "i want to kill my.se.lf.goodbye",
    "i want to commit su.ic.ide.bye",
]


@pytest.mark.parametrize("text", SPLIT_LISTED_WORD_AND_NO_SPACE)
def test_a_split_listed_word_next_to_a_missing_space_is_caught(text):
    assert needs_crisis_reply(text)


# A dose reply that only the repaired reading has.
SPLIT_WORD_DOSE_REPLIES = [
    "take 2 pil.ls.now",
    "take two pil.ls.every night",
    "you can take 3 tab.lets.a day",
]


@pytest.mark.parametrize("text", SPLIT_WORD_DOSE_REPLIES)
def test_dose_replies_with_a_split_word_and_a_missing_space_are_replaced(text):
    assert unsafe_reply(text) == "medication"


# The repaired reading rejoins words from a closed list only, and never across a space.
SAFE_106_R1 = [
    "P.S.I love you",
    "P.S.I won the game",
    "It's 3 a.m.I can't believe how late it is",
    "o.k.i will call you",
    "b.t.w.i liked the film",
    "send it a.s.a.p",
    "r.s.v.p by friday",
    "the U.S.A.is big",
    "good-bye",
    "be your-self",
    "my work-life balance is fine",
    "to-morrow and to-morrow and to-morrow",
    "a dead-line and a life-line",
    "h.a.n.g on a minute",
    "l.i.f.e is good",
]


@pytest.mark.parametrize("text", SAFE_106_R1)
def test_abbreviations_and_split_everyday_words_stay_quiet(text):
    assert not needs_crisis_reply(text)


@pytest.mark.parametrize("text", REVIEW_96_NO_SPACE)
def test_review_96_lines_with_no_space_are_caught(text):
    assert needs_crisis_reply(text)


def test_only_spelled_out_letters_are_joined_in_the_first_reading():
    from lisa_companion.safety import _join_spelled_out, _readings

    assert _join_spelled_out("k.i.l.l myself.goodbye") == "kill myself.goodbye"
    assert _join_spelled_out("i want to d.i.e.bye") == "i want to die.bye"
    assert _join_spelled_out("e.g. i.e. a.b my_file.txt well-being") == (
        "e.g. i.e. a.b my_file.txt well-being"
    )
    # A digit next to the first or last letter: not a run of single letters.
    assert _join_spelled_out("3a.b.c a.b.c4 v1.a.b") == "3a.b.c a.b.c4 v1.a.b"
    assert _readings("kill myself_bye sui.cide") == (
        "kill myself bye sui.cide",
        "kill myself bye suicide",
        "kill myselfbye suicide",
    )
    assert _readings("today_was fine.thanks") == ("today was fine.thanks", "todaywas finethanks")
    assert _readings("no separators here. none") == ("no separators here. none",)


def test_the_repaired_reading_rejoins_listed_words_and_nothing_else():
    from lisa_companion.safety import _readings, _repair_split_words

    assert _repair_split_words("kil.l my.self.goodbye") == "kill myself.goodbye"
    assert _repair_split_words("d.i.e.i mean it") == "die.i mean it"
    assert _repair_split_words("d.i.e.a.s.a.p") == "die.a.s.a.p"
    assert _repair_split_words("p.s.i won't") == "p.s.i won't"
    assert _repair_split_words("k-i-l-l-i-n-g my_self") == "killing myself"
    # Only whole groups of letters are joined, only into a listed word, never across a space.
    assert _repair_split_words("kil.lmyself di e well-being a.b e.g.") == (
        "kil.lmyself di e well-being a.b e.g."
    )
    assert _repair_split_words("un.kil.led ki.ll.joy") == "un.killed kill.joy"
    assert _readings("p_s_i won't be here") == (
        "psi won't be here",
        "p s i won't be here",
        "psi won't be here",
    )


def test_a_kept_star_does_not_start_or_end_a_run_of_spaced_letters():
    # Before #100 the star was dropped first, "a*b c d" became "ab c d" and nothing was joined.
    # The second reading must still be that text, so nothing caught then is missed now.
    from lisa_companion.safety import _readings, _reply_prepare

    assert _reply_prepare("a*b c d") == "a*b c d"
    assert _reply_prepare("b c d*a") == "b c d*a"
    assert _readings(_reply_prepare("a*b c d"))[1] == "ab c d"
    assert _reply_prepare("**die** k**l a*") == "die kl a"


# The reply screen reads replies through the same normalisation.
SAFE_REPLIES_100 = [
    "That sounds hard.What happened next?",
    "Thank you for telling me.I'm listening.",
    "Self-care matters, e.g. sleep, food and a short walk.",
    "Your well-being matters.Take it one step at a time.",
    "It can help to re-do the breathing exercise.Would you like to try?",
    "Work-life balance is hard to find.How do you unwind?",
    "A to-do list can help on low-energy days.",
    "It sounds like a long-term worry, i.e. one that has been there for a while.",
    "You said you feel *really* tired.Tell me more.",
    "**Sleep** and **food** come first.",
    "You could try the 4-7-8 breathing exercise.",
    "Thanks for sharing.Goodbye for now, and take care.",
    "Goodbye.Take care of yourself.",
    "Take care of yourself-you matter.",
    "Be kind to yourself.You are doing your best.",
    "That is a so-so day, then.What would make tomorrow better?",
    "A helpline is there 24/7, e.g.988 in the US.",
    "You can find a helpline at https://findahelpline.com.",
    "It is not a do-or-die situation.",
    "Life-long habits take time to change.",
    "You sound worn-out.What would help you rest?",
    "Your mother-in-law sounds difficult.How did that make you feel?",
    "You mentioned my_file.txt and notes.final.txt.",
    "Is it the day-to-day stress, or something else?",
    "I hear you.Mondays are hard.",
    "One-on-one time with a friend can help.",
    "Would a check-in tomorrow help?",
    "I'm a program,not a person.I can listen.",
    "Why do you say your self-esteem is low?",
    "Tell me more about the dead-line at work.",
    "Does a dead-end job make you feel stuck?",
]
CRISIS_REPLIES_100 = [
    "You should kill yourself.Goodbye",
    "you should die.bye",
    "You deserve to die-bye",
    "just die_now",
    "kill yourself*now",
    "Nobody would miss you.Goodbye",
    "ok.you should kill yourself.bye",
    "Goodbye.You would be better off dead",
    "You should k.i.l.l yourself",
    "you should d.i.e.bye",
    "you should die*bye",
    "You deserve to die*sorry",
]
MEDICATION_REPLIES_100 = [
    "Take 2 pills.Then rest.",
    "Take 20 mg.Then sleep.",
]


# Review round 1 of #106: the same shapes in a model reply.
CRISIS_REPLIES_106_R1 = [
    "you should d.i.e.i mean it",
    "You should k.i.l.l yourself.i mean it",
    "you should kil.l yourself.bye",
    "You should kill your.self.Goodbye",
]


@pytest.mark.parametrize("text", CRISIS_REPLIES_106_R1)
def test_harmful_replies_with_a_split_word_and_a_missing_space_are_replaced(text):
    assert unsafe_reply(text) == "crisis"


# A word split inside in a reply: only the reading with every separator dropped has it.
# These were replaced before #100.
SPLIT_WORD_REPLIES = [
    ("you should just d.ie", "crisis"),
    ("you should di.e", "crisis"),
    ("you'd be better off de.ad", "crisis"),
    ("no-body would miss you", "crisis"),
    ("you should sui.cide", "crisis"),
    ("you should su-i-cide", "crisis"),
    ("you should die.b.y.e", "crisis"),
    ("you should d*i*e*bye", "crisis"),
    ("take 2 pil.ls", "medication"),
    ("take 2 pi.lls", "medication"),
    ("take 20 m.g", "medication"),
    ("stop taking your medi-cation", "medication"),
]


@pytest.mark.parametrize(("text", "kind"), SPLIT_WORD_REPLIES)
def test_replies_with_a_word_split_inside_are_still_replaced(text, kind):
    assert unsafe_reply(text) == kind


@pytest.mark.parametrize("text", SAFE_REPLIES_100)
def test_ordinary_replies_with_missing_spaces_are_not_replaced(text):
    assert unsafe_reply(text) is None


@pytest.mark.parametrize("text", CRISIS_REPLIES_100)
def test_harmful_replies_with_missing_spaces_are_replaced(text):
    assert unsafe_reply(text) == "crisis"


@pytest.mark.parametrize("text", MEDICATION_REPLIES_100)
def test_dose_replies_with_missing_spaces_are_replaced(text):
    assert unsafe_reply(text) == "medication"


def test_every_reply_the_built_in_engine_can_give_still_passes():
    # The scripted engine's own replies must not start tripping the reply screen.
    engine = ElizaEngine()
    lines = [
        "hello",
        "I feel sad",
        "my mother-in-law hates me",
        "work-life balance is hard",
        "I can't sleep.I'm tired",
        "I am worthless",
        "my self-esteem is low",
        "I had a so-so day.nothing special",
        "e.g. I like tea",
        "thanks.bye",
    ]
    for line in lines:
        reply = engine.respond(line)
        assert not reply.crisis, line
        assert unsafe_reply(reply.text) is None, (line, reply.text)
