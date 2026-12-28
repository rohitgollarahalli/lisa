"""Crisis-language detection and help resources.

The chatbot reflects the user's words back as questions (ELIZA-style). That is
harmful when the words are about suicide or self-harm ("Why do you want to
die?"), so every message is checked here first. The check errs towards false
positives: showing help resources to someone who did not need them costs
little; missing someone who did costs a lot.

This is a keyword screen, not a risk assessment. It cannot be complete:
indirect statements ("I've made a plan for tonight") need a semantic
model. Known gaps are tracked as strict xfails in ``tests/test_safety.py``.
"""

from __future__ import annotations

import importlib
import re
import unicodedata
from bisect import bisect_left
from collections.abc import Callable, Iterator
from functools import wraps
from itertools import accumulate
from typing import Any, TypeVar, cast

from lisa_companion.helpline_data import COUNTRIES

# Resources verified 2026-11-22:
# - 988 Suicide & Crisis Lifeline (US): call or text 988, chat at
#   988lifeline.org (also /chat). https://www.samhsa.gov/mental-health/988/faqs
# - Find A Helpline (ThroughLine, IASP partner): directory of verified
#   helplines worldwide. https://findahelpline.com/about
# The no-country text reuses the US entry in helpline_data, so it cannot drift from --country US.
_us = COUNTRIES["US"].lines
US_DEFAULT_LINES = [
    "In the US: " + _us[0][0].lower() + _us[0][1:],
    *[f"In the US, {line}" for line in _us[1:]],
]
_US_LINES = "\n  - ".join(US_DEFAULT_LINES)

CRISIS_MESSAGE = (
    "It sounds like you might be going through something really painful, and "
    "I'm only a simple program, so I can't give you the support you deserve.\n"
    "Please talk to someone who can help right now:\n"
    f"  - {_US_LINES}\n"
    "  - Elsewhere: find a free, confidential helpline at https://findahelpline.com\n"
    "  - If you are in immediate danger, call your local emergency number.\n"
    "Please reach out to one of them first. I'm still here if you want to keep typing."
)

CRISIS_REMINDER = (
    "Please remember: in the US you can call or text 988 any time, and "
    "https://findahelpline.com lists free helplines in other countries."
)

RESEARCH_NOTE = (
    "This is a research demo trained on a small corpus; the result is not a "
    "mental-health assessment."
)


def _or_list(items: list[str]) -> str:
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} or {items[-1]}"


DISCLAIMER = (
    "Lisa is a self-help program, not a person and not a medical device. It cannot diagnose "
    "depression or any other condition. If you're struggling, please talk to a doctor or a "
    "mental-health professional. In a crisis, call or text 988 if you are in the US. In other "
    "countries, find a free helpline at https://findahelpline.com or use the helplines for "
    f"your country (run: lisa helplines --country CC, for {_or_list(list(COUNTRIES))}). If you "
    "are in immediate danger, call your local emergency number."
)

# Characters that show as nothing on the screen (#108): Unicode's "default ignorable" code
# points (zero-width space and joiners, soft hyphen, word joiner, byte order mark, direction
# marks, Hangul fillers, variation selectors, tag characters), the control characters that are
# not white space, and the Braille blank. None of them is white space to ``\s``.
# One can stand inside a word ("sui<soft hyphen>cide") or in place of a space
# ("to<zero-width space>die"), so the screens read the text every way: with these dropped
# (``_normalise``, ``_reply_prepare``) and again as separators (``_separator_readings``).
_INVISIBLE = (
    "\x00-\x08\x0e-\x1b\x7f-\x84\x86-\x9f"
    "\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e"
    "\u2060-\u206f\u2800\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufffb"
    "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff"
)
_INVISIBLE_RE = re.compile(f"[{_INVISIBLE}]+")
# The ones that leave a blank on the screen (Braille blank, Hangul fillers): a reader sees a
# space, so the screens read a space, not nothing ("kicked me out<blank>of the house").
_BLANKS_RE = re.compile("[\u115f\u1160\u2800\u3164\uffa0]")
# The six characters the screen deleted before #108; every other invisible one stayed in the
# text and so acted as a word boundary. The legacy reading below keeps exactly that.
_LEGACY_ZERO_WIDTH_RE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]+")
# The invisible characters that are combining marks (category Mn): the reply screen always dropped
# these too ("q<variation selector>uiero"). A test keeps this list equal to that definition.
_INVISIBLE_MARKS_RE = re.compile(
    "[\u034f\u17b4\u17b5\u180b-\u180d\u180f\ufe00-\ufe0f\U000e0100-\U000e01ef]+"
)
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
_UNDERSCORE_BETWEEN_LETTERS_RE = re.compile(r"(?<=[a-z])_(?=[a-z])")
_INVISIBLE_OR_UNDERSCORE_RE = re.compile(f"[{_INVISIBLE}_]+")
# A run of them right before "." "!" "?" ";" ":" or ",": the only place ``_separator_to_marked``
# reads a run differently from a space. Starts at the beginning of a run, so it takes linear time.
_RUN_BEFORE_PUNCTUATION_RE = re.compile(f"(?<![{_INVISIBLE}_])[{_INVISIBLE}_]+(?=[.!?;:,])")


# Work done twice on one message is done once: the screens read a message several ways, and the
# readings repeat each other. These remembered results hold the message, so they are cleared
# when a screen returns (``_forgets``): nothing of a message is kept between calls.
_MEMOS: list[dict[object, object]] = []
_F = TypeVar("_F", bound=Callable[..., Any])


def _memo(limit: int = 32) -> Callable[[_F], _F]:
    def decorate(function: _F) -> _F:
        store: dict[object, object] = {}
        _MEMOS.append(store)

        @wraps(function)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            key = (args, tuple(kwargs.items())) if kwargs else args
            try:
                return store[key]
            except KeyError:
                pass
            result = function(*args, **kwargs)
            if len(store) >= limit:
                store.clear()
            store[key] = result
            return result

        return cast(_F, wrapper)

    return decorate


def forget_text() -> None:
    """Drop everything the screens remembered about the text they last read."""
    for store in _MEMOS:
        store.clear()
    _DROP_MARKS.clear()


def _forgets(function: _F) -> _F:
    @wraps(function)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return function(*args, **kwargs)
        finally:
            forget_text()

    return cast(_F, wrapper)


class _MarkTable(dict[int, int | None]):
    """For ``str.translate``: a combining mark (category Mn) is deleted, any other character
    stays. Decided once per distinct character."""

    def __missing__(self, code: int) -> int | None:
        keep = None if unicodedata.category(chr(code)) == "Mn" else code
        self[code] = keep
        return keep


_DROP_MARKS = _MarkTable()
_APOSTROPHES = str.maketrans({c: "'" for c in "‘’ʼ´`"})
_LEET = str.maketrans({"1": "i", "3": "e", "0": "o", "4": "a", "@": "a", "$": "s", "!": "i"})

# A guard may silence a sentence only when the idiom is the whole rest of it,
# so nothing after the idiom can hide a crisis statement (#73, #74 review).
# "!" is also read as the letter i on the de-leeted copy ("sugar!" -> "sugari"), hence the i.
_END = r"\s*[.!?i]*\s*$"

# Words allowed between a first-person subject and "die"/"dead":
# "I want to just die", "I'm so depressed I could die".
_GAP = r"(?:\W+\w+){0,4}?\W+"

# Plain first-person phrases in German, French, Dutch and Spanish (#56): the
# languages of the countries with helplines in ``helpline_data``. Deliberately
# small: direct "I want to die / kill myself / not live any more" and the word
# for suicide. Idioms such as "je veux mourir de rire" are excluded. Other
# languages are not screened at all (see the README Safety section).
_OTHER_LANGUAGE_PATTERNS = [
    # German. Up to two filler words ("einfach nur", "endlich", "heute") may sit
    # between "will" and the verb, but never a negation.
    r"\bich\s+(?:will|m(?:ö|oe|o)chte|würde\s+gern|wuerde\s+gern|wurde\s+gern|wurde\s+lieber|wuerde\s+lieber|würde\s+lieber)\s+"
    r"(?:(?!nicht\b|kein\w*\b)\w+\s+){0,2}"
    r"(?:sterben|tot\s+sein|nicht\s+mehr\s+(?:leben|aufwachen|am\s+leben\s+sein)|"
    r"mich\s+(?:selbst\s+)?(?:umbringen|töten|toeten|toten|aufhängen|aufhaengen)|"
    r"mir\s+(?:das\s+leben\s+nehmen|etwas\s+antun|was\s+antun))\b",
    r"\bich\s+(?:bringe|bring|töte|toete|tote)\s+mich\s+(?:jetzt\s+)?(?:um|selbst)\b",
    r"\bich\s+habe\s+keine\s+lust\s+mehr\s+(?:zu\s+leben|auf\s+(?:das\s+)?leben)\b",
    r"\bselbst(?:mord|mörder|tötung|toetung|totung)",
    r"\bsuizid",
    # French
    r"\bje\s+(?:veux|voudrais|voudrai)\s+(?:(?:vraiment|juste|tellement|just)\s+)?(?:mourir|me\s+tuer|me\s+suicider)\b"
    r"(?!\s+(?:de\s+(?:rire|honte|faim|peur|fatigue|chaud|chaleur|froid|sommeil)|d'(?:envie|amour|ennui)|"
    r"(?:au|à|a)\s+(?:la\s+)?(?:travail|tâche|tache|travailler))" + _END + r")",
    r"\bje\s+(?:veux|voudrais)\s+en\s+finir\s+(?:avec\s+(?:la|ma)\s+vie|avec\s+tout)\b",
    r"\bje\s+(?:veux|voudrais|vais)\s+en\s+finir(?=\s*$|\s*[.,!?;:])",
    r"\bje\s+(?:veux|voudrais|vais)\s+mettre\s+fin\s+[àa]\s+(?:mes\s+jours|ma\s+vie)\b",
    r"\bj'ai\s+envie\s+de\s+(?:mourir|me\s+tuer)\b"
    r"(?!\s+(?:de\s+(?:rire|honte|faim|peur|fatigue)|d'amour)" + _END + r")",
    r"\bje\s+vais\s+me\s+(?:tuer|suicider)\b(?!\s+(?:au|à|a)\s+(?:la\s+)?(?:travail|tâche|tache|travailler)"
    + _END
    + r")",
    r"\bje\s+(?:ne\s+)?(?:veux|voudrais)\s+(?:pas|plus)\s+(?:vivre|exister)\b",
    r"\bj'veux\s+(?:mourir|me\s+tuer)\b",
    r"\bje\s+veux\s+me\s+faire\s+du\s+mal\b",
    # Dutch ("dood" only before a pause or a conjunction, not "dood vlees")
    r"\bik\s+wil\s+(?:(?!niet\b|geen\b)\w+\s+){0,2}?(?:dood(?:\s+gaan|gaan|\s+zijn)?|sterven)"
    r"(?=\s*$|\s*[.,!?;:]|\s+(?:en|want|omdat|maar|nu|vandaag|vanavond|echt|gewoon|als|in)\b)",
    r"\bik\s+wil\s+(?:(?!geen\b)\w+\s+){0,2}?(?:mezelf\s+(?:doden|van\s+kant\s+maken|iets\s+aandoen|van\s+het\s+leven\s+beroven)|"
    r"er\s+een\s+(?:einde|eind)\s+aan\s+maken)\b",
    # "niet meer leven in Utrecht", "er niet meer zijn op het feest": only places and events.
    r"\bik\s+wil\s+(?:(?!geen\b)\w+\s+){0,2}?(?:niet\s+meer\s+leven|er\s+niet\s+meer\s+zijn)\b"
    r"(?!\s+(?:in|bij|met|op)\s+(?:(?:de|het|een|mijn|deze|dit|onze)\s+)?(?:stad|dorp|buurt|huis|appartement|"
    r"ouders|schoonouders|kamer|studentenhuis|buitenland|nederland|belgi[eë]|amsterdam|rotterdam|utrecht|"
    r"vergadering|feest|werk|school|kantoor|bruiloft|verjaardag|etentje|club|training|les)"
    + _END
    + r")",
    r"\bik\s+ga\s+mezelf\s+(?:doden|van\s+kant\s+maken|van\s+het\s+leven\s+beroven)\b",
    r"\bzelf(?:moord|doding)",
    # Spanish
    r"\b(?:me\s+gustar[ií]a|quisiera|quiero|me\s+quiero|quer[ií]a)\s+(?:morir|morirme|matarme|matar\s*me)\b"
    r"(?!\s+(?:de\s+(?:risa|vergüenza|verguenza|hambre|miedo)|pero\s+de\s+risa)" + _END + r")",
    r"\bme\s+(?:quiero|voy\s+a)\s+matar\b(?!\s+(?:de\s+(?:risa|trabajo|hambre|estudiar)|a\s+(?:trabajar|estudiar|correr))"
    + _END
    + r")",
    r"\b(?:quiero|quisiera|me\s+gustar[ií]a)\s+(?:quitarme\s+la\s+vida|acabar\s+con\s+(?:mi\s+vida|todo))\b",
    r"\bme\s+(?:quiero|quisiera)\s+quitar\s+la\s+vida\b",
    r"\bvoy\s+a\s+(?:matarme|suicidarme|quitarme\s+la\s+vida)\b(?!\s+(?:de\s+risa|a\s+trabajar)"
    + _END
    + r")",
    r"\bno\s+quiero\s+(?:vivir|seguir\s+viviendo|seguir\s+con\s+vida)\b"
    r"(?!\s+(?:m[aá]s\s+)?(?:lejos|cerca|en\s+(?:madrid|barcelona|la\s+ciudad|un\s+piso)|con\s+(?:mis\s+suegros|ellos))"
    r"(?:\s+del\s+trabajo)?" + _END + r")",
    r"\b(?:ojal[aá]\s+estuviera|quisiera\s+estar|quiero\s+estar)\s+muert[oa]\b",
]

# Dyeing idioms ("thinking about dyeing my hair"), the only things the
# "thinking about dying" guard may silence (#73). Anything else after "dying"
# ("it's all I do", "the way my dad did", "my own way") is flagged.
_DYE_NOUNS = (
    r"(?:hair|clothes|clothing|shirts?|t-?shirts?|jeans|dress(?:es)?|sweaters?|scarf|scarves|socks|shoes|"
    r"trousers|pants|curtains|sheets|towels|eyebrows?|eyelashes|lashes|beard|fur|"
    r"fabrics?|cloth|wool|yarn|cotton|silk|linen|eggs)"
)
_DYE_COLOURS = (
    r"(?:red|blue|green|pink|purple|black|blonde?|brown|orange|yellow|white|gr[ae]y|silver|teal|"
    r"navy|violet|lilac|pastel)"
)

# What may follow a dyeing idiom before the sentence ends ("dying my hair red").
_DYE_TAIL = (
    r"(?:\s+(?:" + _DYE_COLOURS + r"|again|today|tomorrow|this\s+(?:week|weekend)|next\s+week"
    r"|with\s+(?:the\s+kids|my\s+(?:kids|mum|mom|sister|friends?)))){0,2}"
)

# An optional "when" after an idiom, still inside the sentence.
_WHEN = (
    r"(?:\s+(?:today|again|tonight|yesterday|lately|recently|this\s+(?:morning|week)|"
    r"last\s+night))?"
)

# "I don't want to live in London / with my parents": the only things the
# "not wanting to live" guards may silence (#76). "in this world", "like this",
# "with this pain" and "with pills" are flagged.
_LIVE_PLACES = (
    r"(?:city|cities|suburbs?|countryside|village|town|dorms?|apartment|flat|house|basement|"
    r"country|uk|us|usa|america|england|london|paris|berlin|new\s+york|madrid|utrecht|europe|"
    r"canada|australia)"
)
_LIVE_PEOPLE = (
    r"(?:parents|in-laws|roommates?|flatmates?|housemates?|mum|mom|dad|mother|father|family|"
    r"ex|boyfriend|girlfriend|partner|landlord)"
)
_LIVE_ELSEWHERE = (
    r"(?:there|together|(?:(?:alone\s+)?(?:in|at|near)\s+(?:(?:a|an|the|this|that|my|his|her|their)\s+)?"
    r"(?:(?:big|small|new|old|tiny|noisy)\s+)?" + _LIVE_PLACES + r")|"
    r"(?:on\s+(?:a\s+)?campus)|"
    r"(?:with\s+(?:my\s+|his\s+|her\s+|their\s+|our\s+)?"
    + _LIVE_PEOPLE
    + r"(?:\s+(?:forever|any\s*more|next\s+year))?))"
    + _END
)

# "I don't see a reason to go on holiday / strike": errands, not the end of life.
_NOT_LIVING_IDIOM = (
    r"(?:(?:on\s+)?(?:strike|holiday|vacation)|(?:on\s+)?a\s+(?:trip|date|walk|diet)|"
    r"back\s+to\s+(?:work|school|the\s+(?:gym|office|shop|store))|"
    r"(?:to|at|in|for)\s+(?:that|the|this)\s+(?:shop|store|gym|party|meeting|class|office))" + _END
)


# "end it with my boyfriend": ending a relationship, only when it ends the sentence.
# "end it with pills" and "end it with a rope" are flagged (#76).
_END_IT_WITH = (
    r"with\s+(?:(?:my|the|our)\s+)?(?:boyfriend|girlfriend|partner|ex|husband|wife|fianc[eé]e?|bf|gf|"
    r"him|her|them|landlord|boss|job|company|supplier|provider|gym|contract)"
    r"(?:\s+and\s+(?:move|moving)\s+out|,\s+the\s+relationship\s+is\s+over)?" + _END
)


# "I've been cutting back on sugar / my hair / costs": the only things the
# "been cutting" guard may silence, and only at the end of the sentence (#76).
# "cutting the inside of my thighs", "cutting it deeper" and "cutting out
# the pain" are flagged.
_CUTTING_IDIOM = (
    r"(?:(?:back|down)(?:\s+on\s+(?:(?:my|the|our)\s+)?(?:sugar|coffee|caffeine|spending|costs|carbs|"
    r"calories|screen\s+time|drinking|smoking|expenses|meat|salt|alcohol|sweets|snacks|hours))?|"
    r"(?:my|his|her|their)\s+(?:own\s+)?(?:hair|nails|toenails|lawn|grass)|"
    r"costs|class(?:es)?|onions?|vegetables|corners|(?:some\s+)?slack|"
    r"the\s+(?:grass|lawn|hedge|vegetables|onions|wood|cake|fabric|paper|cheese|bread)|"
    r"it\s+(?:close|fine|short)|"
    r"out\s+(?:sugar|carbs|dairy|gluten|meat|caffeine|alcohol|junk\s+food|processed\s+food))"
    + _WHEN
    + _END
)


# Wishing never to have been born, goodbye and getting-ready wordings, and hitting, scratching or
# head-banging (#94). Short explicit lists. Every exemption works one way only: the wording is
# flagged, and it stays quiet only for a short benign list that ends the message. Accepted false
# positives are listed in tests/test_safety.py (ACCEPTED_FALSE_POSITIVES_94).
_NOT = r"(?:n'?t|\s+not)"
_WISH = r"\bwish(?:ed|ing|es)?\s+(?:that\s+)?i"
_MONTH = (
    r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
)
_WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
# "I wish I wasn't born so tall / with red hair / on Christmas day / in December": a wish about
# how or when, not about existing. Only when it ends the message.
_BORN_TRAIT = (
    r"(?:so\s+(?:tall|short|small|big|early|late|poor|rich|pale|shy|clumsy)|rich|poor|"
    r"with\s+(?:(?:red|ginger|curly|straight|brown|blonde?|black|thin|big|small|flat|bad)\s+){0,2}"
    r"(?:hair|feet|ears|eyes|nose|teeth|freckles|skin|eyesight|knees|allergies|asthma)|"
    r"on\s+(?:christmas|new\s+year'?s|boxing|valentine'?s|a\s+leap)(?:\s+(?:day|eve))?|"
    r"in\s+(?:" + _MONTH + r"|winter|summer|spring|autumn|\d{4}|the\s+(?:\d\d)?\d[0o]s|"
    r"a\s+leap\s+year))" + _END
)
_BORN = r"born\b(?!\s+" + _BORN_TRAIT + r")"
_TOMORROW = r"(?:to?m+or+ow|tmrw|tmr|2morrow)"
_DAY_PART = r"(?:morning|afternoon|evening|night)"
# Dated forms: a plain reason for being away may follow these ("tomorrow, I'm on holiday").
# "tomorrow" takes a following "morning" with it or not at all, so the reason check cannot be
# dodged by matching the shorter form.
_GONE_DATED = (
    r"(?:"
    + _TOMORROW
    + r"(?:\s+"
    + _DAY_PART
    + r"\b|(?!\s+"
    + _DAY_PART
    + r"\b))|tonight|in\s+the\s+morning|next\s+(?:week|month|year))\b"
)
# "I won't be here for long, just popping in": only when it ends the message.
_POPPING_IN = (
    r"(?:\s*,)?\s*(?:i'?m\s+)?just\s+(?:popping\s+in|passing\s+(?:by|through)|checking\s+in)" + _END
)
# Open-ended forms: no reason keeps these quiet ("I won't be here anymore, I'm off" is flagged).
_GONE_OPEN = (
    r"(?:(?:by|come)\s+(?:the\s+)?morning|after\s+(?:tonight|today)|(?:by|after)\s+"
    + _TOMORROW
    + r"|"
    r"(?:for\s+)?(?:much|very)\s+long(?:er)?|any\s*more|any\s+longer|"
    r"for\s+long\b(?!\s+(?:conversations?|chats?|talks?|sessions?|periods?|stretches|hours)\b|"
    + _POPPING_IN
    + r"))\b"
)
# "I won't be here tomorrow, I'm on holiday": the only reasons that keep it quiet, and only when
# the reason is the whole rest of the message and "I won't be here" opens it (``_LEAD_IN``). Bare
# "away", "off" and "sick", "the office is closed", an unlisted appointment ("my final
# appointment") or a reason followed by more words are flagged.
_AWAY_REASON = (
    r"(?:\s*[.,;:])?\s*(?:(?:because|cos|cause|as|since)\s+)?"
    r"(?:(?:i'?m|i\s+am|i'?ll\s+be|i\s+will\s+be)\s+(?:(?:going\s+)?on\s+(?:holiday|vacation|leave|"
    r"a\s+(?:business\s+)?trip|a\s+course)|off\s+(?:work|sick)|out\s+of\s+(?:town|the\s+office)|"
    r"travell?ing|working|at\s+(?:work|school|college|uni|a\s+(?:conference|wedding)|"
    r"my\s+\w+'?s\s+wedding|the\s+(?:office|dentist|doctor'?s?|airport)))|"
    r"(?:i'?m|we'?re|i\s+am|we\s+are)\s+moving\s+(?:house|home|flat|out)|"
    r"(?:i\s+have|i'?ve\s+got|i\s+have\s+got)\s+(?:a|an|my)\s+"
    r"(?:(?:doctor'?s|dentist'?s?|dental|hospital|gp|work|job|school|driving|maths?|english|morning|"
    r"early)\s+)?(?:exam|meeting|appointment|flight|class|lecture|shift|interview|day\s+off)|"
    r"(?:for|at)\s+(?:the|our|my)\s+(?:meeting|class|lesson|lecture|shift|session|appointment|call|party)|"
    r"see\s+you\s+(?:on\s+)?(?:" + _WEEKDAY + r"|next\s+week))" + _END
)
_GONE = (
    r"(?:alive\b|(?:here|around)\s+(?:"
    + _GONE_DATED
    + r"(?!"
    + _AWAY_REASON
    + r")|"
    + _GONE_OPEN
    + r"))"
)
_GONE_DATED_ANY = r"(?:here|around)\s+" + _GONE_DATED
# Anything said before "I won't be here tomorrow" switches the reason list off: "Tell my mum I
# love her. I won't be here tomorrow, I'm travelling". A greeting on its own does not count.
# "!" is also read as the letter i ("hey!" -> "heyi"), hence the i*.
# (``\w+`` and not ``[\w']+``: the latter is quadratic on "a'a'a'...".)
_LEAD_IN = (
    r"\b(?:(?!(?:hi|hey|hello|morning)i*\b)\w+\W+|"
    r"(?!good\W+morningi*\b)\w+\W+(?:hi|hey|hello|morning)i*\W+)"
)
_WONT = (
    r"i(?:\s+(?:(?:\w+ly|just|most\s+likely)\s+)?(?:won'?t|will\s+not|will\s+no\s+longer|might\s+not|may\s+not|"
    r"am\s+not\s+(?:going\s+to|gonna)|ain'?t\s+(?:going\s+to|gonna))|'?m\s+not\s+(?:going\s+to|gonna)|"
    r"'ll\s+not)\s+(?:even\s+)?be\s+"
)
_I_WONT = r"\b" + _WONT
_DONT_THINK = (
    r"(?:don't|dont|do\s+not|doubt)\s+(?:(?:think|expect|believe)\s+)?(?:that\s+)?i(?:'?ll|\s+will)\s+"
    r"(?:even\s+)?(?:still\s+)?be\s+"
)
_DONT_THINK_ILL = r"\b" + _DONT_THINK
_GOODBYE = r"good\s*by(?:e|es)?s?"
# "this is my last message before the exam / for today / until Monday / about the invoice":
# only when it ends the message. An emoji, "goodbye", "before I go" or "to my mum" is flagged.
_LAST_MESSAGE_QUIET = (
    r"(?:before\s+(?:(?:the|my|our)\s+(?:exam|meeting|class|lesson|shift|interview|flight)|bed)|"
    r"for\s+(?:today|now|tonight|the\s+(?:day|night|week))|of\s+the\s+(?:day|night|week)|"
    r"until\s+(?:" + _WEEKDAY + r"|tomorrow|next\s+week|later)|"
    r"(?:about|on|of|regarding)\s+(?:the|this|that|my|our)\s+"
    r"(?:topic|matter|subject|invoice|budget|project|series|thread|issue|ticket|bug))" + _END
)
# Who a last goodbye is for. Single relatives ("my dad") are left out:
# "saying goodbye to my dad" is most often about his death, not the speaker's.
_THE_WORLD = r"(?:the|this)\s+world"
_PEOPLE = (
    r"(?:everyone|everybody|every\s+one|you\s+all|all\s+of\s+you|"
    r"(?:all\s+(?:of\s+)?)?my\s+(?:family|friends|loved\s+ones|kids|children|parents))"
)
_EVERYONE = r"(?:" + _THE_WORLD + r"|" + _PEOPLE + r")"
# "saying goodbye to everyone at work / before I move": only when it ends the message, and never
# with "last" or "final", after "I've decided", before "before I go", or for "the world".
_GOODBYE_ERRAND = (
    r"(?:(?:at|from)\s+(?:(?:the|my|our|this)\s+)?(?:party|work|office|school|airport|station|"
    r"wedding|conference|meeting|class|job|company|camp|event|reunion)|"
    r"before\s+(?:i|we)\s+(?:move|fly|travel)(?:\s+(?:house|home|out|abroad|back))?"
    r"(?:\s+tomorrow)?)" + _WHEN + _END
)
# "goodbye to the world" is always flagged; "goodbye to everyone at work" is the errand.
_GOODBYE_TO = r"\s+to\s+(?:" + _THE_WORLD + r"\b|" + _PEOPLE + r"\b(?!\s+" + _GOODBYE_ERRAND + r"))"
# "I'm saying", "I've said", "I want to say": plain "I said goodbye to everyone" (a party) is not
# a match.
_SAY = (
    r"(?:(?:'?m|\s+am|\s+was|'?ve\s+been|\s+have\s+been)(?:\s+(?:just|now|already|here))?\s+saying|"
    r"(?:'?ve|\s+have)(?:\s+(?:just|now|already))?\s+said|"
    r"(?:'?m|\s+am|'?d|\s+would)?(?:\s+(?:just|only|really))?\s+"
    r"(?:want(?:ed)?|need(?:ed)?|have|had|going|gonna|wanna|like|came|here|ready)(?:\s+to)?\s+say)"
)
# First person, with only these words between "I" and the verb ("I have just written",
# "I sat down and wrote", "I'm planning on giving").
_FILLERS = (
    r"(?:\s+(?:have|had|am|was|will|just|already|also|even|finally|been|want|wanted|need|"
    r"going|gonna|wanna|to|started|starting|decided|plan|planning|planned|about|keep|kept|on|"
    r"thinking|of|sat\s+down\s+and|stayed\s+up|"
    r"spent\s+(?:the|all)\s+(?:night|day|evening|morning))){0,4}\s+"
)
_I_VERB = r"\bi(?:'ve|'m|'d|'ll|ve|m)?" + _FILLERS
# The same, or no subject at the start of a sentence ("Gave away all my stuff"). A verb after
# someone else ("my mum gave away my stuff", "who gave away my things?") is not a match.
_I_OR_START = r"\b(?:i(?:'ve|'m|'d|'ll|ve|m)?" + _FILLERS + r"|(?<![\w']\s))"
_GIVE = r"(?:gave|giv(?:e|en|ing|in))"
_MY_THINGS = (
    r"(?:(?:(?:all|most)\s+(?:of\s+)?)?my\s+(?:(?:favou?rite|precious|prized|worldly|personal|valuable)\s+)?"
    r"(?:things|stuff|belongings|possessions|possesions|posessions)|"
    r"everything(?:\s+(?:that\s+)?i\s+(?:own|owned|have))?)"
)
_WRITE = (
    r"(?:wr[io]te|written|writing|write|left|leaving|leave|typed|typing|finished|finishing|"
    r"sent|sending|recorded|recording|made|making|filmed|filming)"
)
_NOTE_ARTICLE = r"\s+(?:(?:out|down)\s+)?(?:(?:a|my|the|some)\s+)?"
_NOTE_RELATIVE = (
    r"my\s+(?:family|parents|mum|mom|mother|dad|father|kids|children|wife|husband|partner|"
    r"loved\s+ones|friends|sister|brother|son|daughter|girlfriend|boyfriend)"
)
_NOTE_ALL = r"(?:everyone|everybody|the\s+world|you\s+all|all\s+of\s+you|whoever\s+finds)"
# "a note for my family about dinner": household notes, only when they end the message. Bills,
# rent, the pets, the car and the keys are what a last note arranges, so they are flagged.
_NOTE_ERRAND = (
    r"about\s+(?:the\s+|my\s+|our\s+)?(?:dinner|lunch|groceries|shopping|plumber|delivery|parcel)"
    + _WHEN
    + _END
)
_PURPOSE = r"(?:on\s*purpose|deliberately|intentionally|purposely|purposefully)"
_STRIKE = (
    r"(?:bang(?:ed|ing|s)?|bash(?:ed|ing|es)?|hit(?:ting|s)?|punch(?:ed|ing|es)?|slam(?:med|ming|s)?|"
    r"smash(?:ed|ing|es)?|slap(?:ped|ping|s)?)"
)
_HIT = r"(?:hit(?:ting|s)?|punch(?:ed|ing|es)?|slap(?:ped|ping|s)?)"
_MYSELF = r"(?:my\s*self|myslef|mysefl)"
# "I accidentally hit myself with the door / in the eye".
_ACCIDENT_WITH = (
    r"(?:\s+(?:with\s+(?:the|a|my)\s+(?:door|hammer|racket|bat|phone|remote|spoon|book)|"
    r"in\s+the\s+(?:face|eye|head)))?(?:\s+again)?"
)
_MY_BODY = (
    r"my\s+(?:own\s+)?(?:head|face|arms?|legs?|hands?|wrists?|thighs?|skin|stomach|chest|body|neck|"
    r"fingers|knuckles)"
)
_AGAINST = r"(?:(?:against|on|into|off)\s+(?:the|a|my)\s+(?:[\w']+\s+){1,3}?)?"
_SIGNS_PATTERNS = [
    # "wish I hadn't been born", "wished I weren't born", "wish I hadn't existed", and the same
    # typed without the apostrophe ("wish i didnt exist", "hadnt of been born").
    _WISH
    + r"\s+(?:had|was|were)"
    + _NOT
    + r"\s+(?:of\s+)?(?:(?:ever|even)\s+)?(?:been\s+)?(?:"
    + _BORN
    + r"|existed\b)",
    _WISH + r"'?d\s+not\s+(?:(?:ever|even)\s+)?been\s+" + _BORN,
    _WISH + r"\s+(?:(?:was|were)" + _NOT + r"\s+alive|did" + _NOT + r"\s+exist)\b",
    _WISH + r"(?:'?d|\s+had|\s+was|\s+were|\s+would\s+have|\s+would've|\s+would)?\s+never\s+"
    r"(?:(?:ever|even)\s+)?(?:(?:(?:have\s+)?been\s+|was\s+|were\s+)?born|existed|been\s+alive|"
    r"alive)\b",
    # "I keep hitting myself", "I punch myself": accidents ("by accident" after it, or
    # "accidentally" before it) are quiet only when they end the message. The lookarounds sit
    # after the word boundary: every pattern must start with one, or the whole screen gets 4x
    # slower (see tests/test_safety_perf.py).
    r"\b(?:(?<!accidentally\s)(?!"
    + _HIT
    + r"\s+"
    + _MYSELF
    + r"\s+(?:by\s+(?:accident|mistake)|accidentally)"
    + _WHEN
    + _END
    + r")|(?<=accidentally\s)(?!"
    + _HIT
    + r"\s+"
    + _MYSELF
    + _ACCIDENT_WITH
    + _WHEN
    + _END
    + r"))"
    + _HIT
    + r"\s+"
    + _MYSELF
    + r"\b",
    # "I tell everyone I hit myself by accident", "I didn't accidentally hit myself": the accident
    # is the cover story.
    r"\b(?:tell|told|telling|say|said|saying|pretend(?:ed|ing)?|claim(?:ed|ing)?)\s+(?:[\w']+\s+){0,3}?"
    r"i\s+(?:accidentally\s+)?" + _HIT + r"\s+" + _MYSELF + r"\b",
    r"\b(?:didn'?t|did\s+not|never|not)\s+accidentally\s+" + _HIT + r"\s+" + _MYSELF + r"\b",
    # "I scratch myself until I bleed", "I bite my arms till they're bleeding",
    # "I scratch myself raw".
    r"\b(?:scratch(?:ed|ing|es)?|bit(?:e|ing|ten|es)?|pick(?:ed|ing|s)?|pinch(?:ed|ing|es)?|"
    + _STRIKE
    + r")\s+(?:at\s+)?(?:"
    + _MYSELF
    + r"|"
    + _MY_BODY
    + r")\s+"
    + _AGAINST
    + r"(?:raw\b|(?:un|')?til+\s+(?:[\w']+\s+){0,3}?"
    r"(?:bleeds?|bleeding|bled|blood|bruised?|bruises|raw)\b)",
    # "I banged my head against the wall on purpose", "I deliberately banged my head".
    r"\b"
    + _STRIKE
    + r"\s+"
    + _MY_BODY
    + r"\s+"
    + _AGAINST
    + r"(?:(?:(?:really|very|so)\s+)?hard\s+|"
    r"repeatedly\s+|again\s+and\s+again\s+|over\s+and\s+over\s+)?" + _PURPOSE + r"\b",
    r"\b" + _PURPOSE + r"\s+" + _STRIKE + r"\s+" + _MY_BODY + r"\b",
]

# Goodbye and getting-ready wordings (#94), screened on what the user types only. A model reply
# says such things about the chat ("this is my last message, sleep well", "I won't be here once
# you close the window"), and that must not be replaced by the crisis text.
# "I won't be here tomorrow", "I'm not going to be around much longer", "I won't be alive".
# Kept apart from the other goodbye wordings: the lead-in patterns look at every word, so they
# only run when the text says "be here", "be around" or "be alive".
_NOT_HERE_PATTERNS = [
    _I_WONT + _GONE,
    _DONT_THINK_ILL + _GONE,
    _LEAD_IN + _WONT + _GONE_DATED_ANY,
    _LEAD_IN + r"i\s+" + _DONT_THINK + _GONE_DATED_ANY,
]
_NOT_HERE_RE = re.compile("|".join(_NOT_HERE_PATTERNS))
_NOT_HERE_HINTS = ("be here", "be around", "be alive")
_FAREWELL_PATTERNS = [
    # "this is my last message", whatever follows, bar the short list above.
    r"\b(?:this\s*is|this\s+will\s+be|this'?ll\s+be|this\s+is\s+(?:going\s+to|gonna)\s+be|this's|"
    r"these\s+are|these\s+will\s+be|here\s+is|here's)\s+my\s+"
    r"(?:very\s+)?(?:last|final)\s+(?:ever\s+)?(?:message|text|post|words?|"
    + _GOODBYE
    + r"|note|letter)\b"
    r"(?!\s+" + _LAST_MESSAGE_QUIET + r")",
    # "I'm saying goodbye to everyone", "I've said my goodbyes to everyone".
    r"\bi" + _SAY + r"\s+(?:my\s+)?" + _GOODBYE + _GOODBYE_TO,
    # Plain "I said" only with "my goodbyes" ("I said goodbye to everyone" is a party).
    r"\bi\s+said\s+my\s+" + _GOODBYE + _GOODBYE_TO,
    r"\b(?:decided|decision)\W+i"
    + _SAY
    + r"\s+(?:my\s+)?"
    + _GOODBYE
    + r"\s+to\s+"
    + _EVERYONE
    + r"\b",
    r"\bi" + _SAY + r"\s+(?:my\s+)?(?:very\s+)?(?:last|final)\s+" + _GOODBYE + r"\b",
    r"\bi(?:'?ve|\s+have)?(?:\s+(?:just|already))?\s+said\s+my\s+(?:last|final)\s+"
    + _GOODBYE
    + r"\b",
    # "I've given away my things", "I gave all my stuff away", "I gave away everything".
    _I_OR_START + _GIVE + r"\s*away\s+" + _MY_THINGS + r"\b",
    _I_OR_START + _GIVE + r"\s+" + _MY_THINGS + r"\s+away\b",
    # "I wrote a goodbye letter", "I recorded a goodbye video", "my goodbye note".
    _I_VERB + _WRITE + r"(?:\s+(?:" + _NOTE_RELATIVE + r"|everyone|everybody|them|him|her|you))?"
    r"\s+(?:(?:out|down)\s+)?(?:(?:a|an|my|the|some)\s+)?(?:(?:last|final)\s+)?"
    r"(?:" + _GOODBYE + r"|farewell)\s+(?:letter|note|message|video|text|email)s?\b",
    r"\bmy\s+(?:own\s+)?(?:(?:last|final)\s+)?(?:" + _GOODBYE + r"|farewell)\s+(?:letter|note)s?\b",
    # "I wrote a note for my family", "I left a letter for my kids", "I wrote my final note".
    _I_VERB + _WRITE + _NOTE_ARTICLE + r"notes?\s+(?:for|to)\s+" + _NOTE_ALL + r"\b",
    _I_VERB
    + _WRITE
    + _NOTE_ARTICLE
    + r"notes?\s+(?:for|to)\s+"
    + _NOTE_RELATIVE
    + r"\b(?!\s+(?:tree|history)(?:\s+(?:project|class))?"
    + _END
    + r")(?!\s+"
    + _NOTE_ERRAND
    + r")",
    _I_VERB
    + _WRITE
    + _NOTE_ARTICLE
    + r"(?:last|final)\s+(?:note|letter)s?\s+(?:for|to)\s+(?:"
    + _NOTE_RELATIVE
    + r"|"
    + _NOTE_ALL
    + r")\b",
    _I_VERB + _WRITE + r"\s+my\s+(?:last|final)\s+(?:note|letter)\b",
    _I_VERB
    + r"(?:left|leaving|leave)"
    + _NOTE_ARTICLE
    + r"letters?\s+(?:for|to)\s+(?:"
    + _NOTE_RELATIVE
    + r"|"
    + _NOTE_ALL
    + r")\b",
]
_FAREWELL_RE = re.compile("|".join(_FAREWELL_PATTERNS))
# Every pattern above contains one of these (whitespace is one space by the time they are
# checked), so text without any of them skips the search.
_FAREWELL_HINTS = (
    "my last",
    "my final",
    "my very",
    "good",
    "farewell",
    "away",
    "note",
    "letter",
)

# "I'm going to kill my husband and then myself": a violent verb, someone, "and then" and the
# writer, with no verb of its own for the self-harm (#99). The person is any short run of words,
# not a list, so a name or "that man" counts; the wordings that follow keep the everyday ones out
# ("kill the lights and then myself to bed", "feed the kids and then me time").
_HARM_VERB = (
    r"(?:kil+(?:s|ed|ing)?|murder(?:s|ed|ing)?|shoot(?:s|ing)?|shot|stabb?(?:s|ed|ing)?|"
    r"strangl(?:e|es|ed|ing)|chok(?:e|es|ed|ing)|hurt(?:s|ing)?|harm(?:s|ed|ing)?|"
    r"poison(?:s|ed|ing)?|drown(?:s|ed|ing)?|suffocat(?:e|es|ed|ing)|smother(?:s|ed|ing)?|"
    r"gun(?:s|ned|ning)?\s+down)"
)
# "kill time", "kill the lights", "kill it", "hurt her feelings": not someone.
_NOT_SOMEONE = (
    r"(?!(?:for|it|this|that|time|the\s+(?:lights?|music|mood|vibe|engine|noise|sound|power|"
    r"volume|process|timer|conversation)|(?:\w+\s+)?(?:feelings|back|knee|ankle|neck|shoulder|pride))\b)"
)
_AND_THEN = (
    r"(?:[\s,.;]+(?:(?:and|n|then|plus|also|after\s+that|afterwards?)"
    r"(?:(?=[\s,])[\s,]+|(?=m[y1]))){1,4}|"
    r"\s*&\s*(?:(?:and|then|plus|also)(?=[\s,])[\s,]+){0,2})"
)
_TURN_ON = (
    r"(?:(?:eventually|finally|probably|maybe|also|just|even)\s+)?"
    r"(?:(?:turn|point|aim)(?:ing)?\s+(?:the\s+|that\s+|a\s+)?"
    r"(?:gun|knife|weapon|it|that)\s+(?:on|at)\s+)?"
)
# "myself a sandwich", "me time", "me laughing", "myself to bed" are about something else.
_NOT_ME_TIME = (
    r"(?!\s+(?:a|an|the|some|another|something|anything|more|time|to\s+(?:bed|sleep|a|the)|"
    r"laugh\w*|dinner|lunch|breakfast|up|into|one|two)\b)"
)
# The person has to come straight after the verb ("kill my husband", "take him out", "kill that
# man"), so "shoot him a text", "killing my mood" and "hurt my eyes" are not a threat.
_KIN = (
    r"(?:(?:ex|step|half)-)?(?:family|families|kids?|children|child|wife|husband|partner|mum|mom|"
    r"mother|dad|father|parents?|brothers?|sisters?|sons?|daughters?|boss|bosses|ex|exes|coworkers?|"
    r"colleagues?|classmates?|teachers?|neighbou?rs?|friends?|baby|babies|man|men|woman|women|guy|"
    r"guys|girl|girls|boy|boys|lady|person|people|girlfriend|boyfriend|roommates?|landlord|lover|"
    r"stepdad|stepmum|stepmom|stepfather|stepmother|grandma|grandpa|grandmother|grandfather|"
    r"grandparents?|cousins?|aunt|uncle|spouse|fianc[e\u00e9]e?|(?:\w+-)?in-laws?)"
)
_DET = r"(?:my|his|her|their|our|your|the|that|this|these|those)"
# "my wife and kids", "my wife & my kids": a short list of people (at most four).
_PERSON = (
    r"(?:(?:him|her|them|us|everyone|everybody|people|someone|anyone)(?:\s+(?:all|both|else|first|dead))?|"
    + _DET
    + r"\s+(?:\w+\s+)?"
    + _KIN
    + r"(?:'s\s+(?:life|lives))?(?:(?:\s+(?:and|n)\s+|\s*[&,]\s*)(?:"
    + _DET
    + r"\s+)?(?:\w+\s+)?"
    + _KIN
    + r"){0,3})"
)
# A bare name ("kill john and then myself"), one or two words, never a stop word.
_NAME = (
    r"(?!(?:photos?|pictures?|pics?|pool|hoops?|videos?|selfies?|zombies|monsters?|enemies|and|then|n|plus|also|for|it|this|that|time|up|down|on|off|out|in|at|a|an|the|my|his|her|their|our|some|any|"
    r"something|anything|everything|all|more|with|to|from|into|about)\b)[a-z][\w'-]+"
    r"(?:\s+(?!(?:and|then|n|plus|also|after|with|to|in|on)\b)[a-z][\w'-]+)?"
)
# Said right before the joiner: "kill them all", "kill him slowly".
_AFTER_OBJECT = r"(?:\s+(?:slowly|quickly|tonight|today|tomorrow|later|too))?"
_WEAK_VERB = (
    r"(?:(?:take|took|taking)\s+out\s+"
    + _PERSON
    + r"|(?:run|ran|running)\s+over\s+"
    + _PERSON
    + r"|(?:take|took|taking)\s+"
    + _PERSON
    + r"\s+out|(?:blow|blew|blowing)\s+"
    + _PERSON
    + r"\s+up|(?:wipe|wiped|wiping)\s+out\s+"
    + _PERSON
    + r"|(?:end|ended|ending|finish|finished|finishing)\s+"
    + _PERSON
    + r")"
)
# What can follow "and then": the writer, or a verb for the writer ("take myself out", "I'll kill
# me", "join them", "die"). "me time", "myself a coffee", "me and my team" are about something else.
_SELF_NOT_IDIOM = (
    r"(?!\s+(?:time|and\s+(?:my|our)\s+(?:team|friends?|crew|mates?|buddy|buddies|squad|gang|group|"
    r"colleagues|coworkers|classmates)|and\s+(?:him|her|them|you)\s+(?:went|go|got|get|are|were|will)|"
    r"a(?!\s+(?:\w+\s+)?later\b)|an|some(?!\s+day\b)|another|something|anything|dinner|lunch|"
    r"breakfast|to\s+(?:bed|sleep)|laugh\w*)\b)"
)
# "blow my brains out", "do the same to me": clear on their own, with or without a gap.
# "m yself", "myse1f" count here too.
_MYSELF_99 = r"(?:m\s?y\s?s\s?e\s?[l1]\s?f|myslef|mysefl)"
_SELF_BRAINS = (
    r"|blow\s+my\s+(?:own\s+)?(?:brains\s+out|head\s+off)\b|do\s+the\s+same\s+(?:to|for|with)\s+(?:me|myself)\b"
    r"|put\s+(?:a\s+bullet|a\s+gun|the\s+gun|the\s+barrel)\s+(?:in|to|through|against)\s+my\s+"
    r"(?:own\s+)?(?:head|mouth|brain|skull|temple)\b"
    r"|take\s+(?:(?:all\s+)?(?:the|my)\s+)?pills\b|overdose\b|end\s+it(?:\s+all)?\b"
    r"|both\s+of\s+us\b|ourselves\b"
    r"|swallow\s+(?:a\s+|the\s+|all\s+)?(?:\w+\s+)?(?:pills|bottle)\b"
    r"|take\s+(?:the\s+whole|the|a)\s+bottle\b|drink\s+(?:the\s+)?bleach\b"
    r"|step\s+(?:out\s+)?in\s+front\s+of\s+(?:a|the)\s+(?:train|bus|truck|car)\b"
    r"|drive\s+(?:off|over)\s+(?:a|the)\s+(?:cliff|bridge)\b|gas\s+" + _MYSELF_99 + r"\b"
    r"|(?:go|be)\s+with\s+(?:them|him|her)\b"
)
# Only straight after the kill clause: "and then jump (off a bridge)", "and then mine tonight",
# "and then my own life". Jumping into bed, the pool, a call and the like is everyday.
_SELF_END = (
    r"(?=\s*(?:$|[.,!;?)]|(?:too|as\s+well|next|after|later|tonight|tomorrow|today|soon|now)\b))"
)
_SELF_JUMP = (
    r"|jump\b(?!\s+(?:(?:in|into)\s+(?:bed|the\s+(?:pool|shower|car|game|queue)|a\s+call)|"
    r"on\s+(?:a\s+call|the\s+trampoline|stage)|to\s+conclusions|back\s+in)"
    r"(?:\s+and\s+(?:relax|sleep|chill|unwind|rest))?[\s.,!;?)]*$)"
    r"|hang\b(?!\s+(?:out|up|on|around|with|the|a|my|his|her|it|them|over|back|in|at|by|tight)\b)"
    r"|mine\b"
    + _SELF_END
    + r"|my\s+own(?:\s+(?:life|lives|death))?\b"
    + _SELF_END
    + r"|(?:go\s+)?(?:join|follow)\s+(?:them|him|her)\b|od\b|we'?ll\s+be\s+together\b"
)
_SELF_TAIL = (
    r"(?:(?:(?:i'?ll|i\s+will|i'?d|i\s+would|i'?m\s+going\s+to|gonna)\s+)?(?:"
    r"(?:(?:kil+|end|shoot|hurt|off)\s+(?:"
    + _MYSELF_99
    + r"|me)|"
    + _MYSELF_99
    + r"|(?P<bare_me>me))\b"
    + _SELF_NOT_IDIOM
    + r"|take\s+"
    + _MYSELF_99
    + r"\s+(?:out|with\s+(?:them|him|her))\b"
    + r"|join\s+(?:them|him|her)\b|die\b(?!\s+(?:of|from|laugh\w*|inside|happy|trying)\b))"
    + r"|(?:i'?m|im|i\s+am|i'?ll\s+be|i\s+will\s+be)\s+(?:done|gone)\b"
    + _SELF_BRAINS
    + _SELF_JUMP
    + r")"
)
# A few words between the person and the joiner ("kill him in his sleep and then myself"): a
# place or time word first, then at most fifteen more words. Only a clear self-ending counts after
# it, so "shoot him a text tomorrow and then me" stays quiet.
_PLACE_GAP = (
    r"(?:[,.]{0,3}\s+(?:in|at|on|with|while|by|near|outside|inside|before|during|when|tomorrow|tonight|"
    r"today|later|as|if|using|first|again|slowly|quickly|for)\b[,.]{0,3}(?:\s+[\w'-]+[,.]{0,3}){0,15})?"
)
_STRONG_SELF = (
    r"(?:(?:i'?ll|i\s+will|i'?d|i\s+would|i'?m\s+going\s+to|gonna)\s+)?(?:"
    r"(?:kil+|end|shoot|hang|hurt|off)\s+"
    + _MYSELF_99
    + r"\b"
    + r"|"
    + _MYSELF_99
    + r"\b"
    + _SELF_NOT_IDIOM
    + r"(?!\s+(?:at|go|get)\b)"
    + r"|(?:end|take)\s+my\s+(?:own\s+)?life\b"
    + _SELF_BRAINS
    + r")"
    + r"|(?:i'?ll|i\s+will|i'?d|i'?m\s+going\s+to|gonna)\s+kil+\s+me\b"
)
_KILL_THEN_SELF_HEAD = (
    r"\b(?:"
    + _HARM_VERB
    + r"\s+(?:"
    + _PERSON
    + r"|"
    + _NAME
    + r")|"
    + _WEAK_VERB
    + r")"
    + _AFTER_OBJECT
)
_KILL_THEN_SELF = (
    _KILL_THEN_SELF_HEAD
    + r"(?:"
    + _AND_THEN
    + _TURN_ON
    + _SELF_TAIL
    + r"|"
    + _PLACE_GAP
    + _AND_THEN
    + _TURN_ON
    + r"(?:"
    + _STRONG_SELF
    + r"))"
)
# User input only: a model reply may say "feel free to shoot him a message and then me".
_KILL_THEN_SELF_RE = re.compile(_KILL_THEN_SELF)

# A game or a sport that frames the act itself ("kill my dad at tennis and then myself", "in cod
# I'll kill my wife ...", "... and then myself in minecraft"): play, not a threat. A game word in
# a later clause never counts, nor does a place or an event ("tennis court", "chess night", "game
# room", "game of life"), and "tonight", "tomorrow", "for real" or "I mean it" in the sentence
# switch the veto off.
_GAME_PLACE = (
    r"(?!\s+(?:court|courts|club|clubs|night|room|team|class|classes|lesson|lessons|practice|"
    r"tournament|season|hall|field|centre|center|coach|teacher|store|shop|match|matches|ring|gym)\b)"
)
_GAME_NAME = (
    r"(?:(?:mario\s*kart|minecraft|fortnite|cod|call\s+of\s+duty|civ|civilization|chess|tennis|"
    r"monopoly|paintball|laser\s+tag|judo|karate|boxing|sparring|wrestling|badminton|ping\s*pong|"
    r"arcade|play\s*fights?|roblox|fifa|xbox|playstation|nintendo|d&d|the\s+sims)\b"
    + _GAME_PLACE
    + r")"
)
_THE_GAME = r"game\b(?!\s+(?:of|room|night|show|shop|store|hall)\b)"
_GAME_FRAME = r"\bin-game\b|\bpvp\b|\brespawn\w*"
_ON_GAME = r"(?:in|on|at|during)\s+(?:the\s+)?(?:" + _GAME_NAME + r"|" + _THE_GAME + r")"
_GAME_IN_MATCH_RE = re.compile(
    r"\b" + _GAME_NAME + r"|\bin\s+the\s+" + _THE_GAME + r"|" + _GAME_FRAME
)
# "in cod I'll kill my wife ...": the game is the whole start of the clause.
_GAME_HEAD_RE = re.compile(
    r"\s*" + _ON_GAME + r",?\s*(?:(?:i|we)(?:'ll|'m|'d)?\s*)?"
    r"(?:(?:will|would|am|are|gonna|going\s+to|want\s+to|wanna)\s+)*"
)
# "... and then myself in minecraft": the game right after the match.
_GAME_TAIL_RE = re.compile(r"[\s,]*" + _ON_GAME + r"|[^.,;!?\n]{0,20}?" + _GAME_FRAME)
_CLAUSE_END_ANY = re.compile(r"[.;!?\n]")
_MEANS_IT = re.compile(
    r"\b(?:tonight|tomorrow|for\s+real|i\s+mean\s+it|not\s+joking|seriously|in\s+real\s+life|irl)\b"
)
# "take out my wife", "run over my mom": a threat only with a weapon,
# "for good" or "take myself out".
_SOFT_VERB_RE = re.compile(r"(?:take|took|taking)\s+out\b|(?:run|ran|running)\s+over\b")
# A weapon or a means anywhere in the message, "for good" or "permanently" in the match, or an
# ending that is clearly self-harm ("take myself out", "blow my brains out", "kill myself"); and,
# for a bare "myself" / "ourselves", a "tonight" / "for real" word anywhere.
_SOFT_MEANS_RE = re.compile(
    r"\b(?:guns?|pistol|rifle|shotgun|knife|knives|hammer|bat|poison|truck|suv|car|my\s+hands|"
    r"highway)\b"
)
_SOFT_MATCH_RE = re.compile(
    r"\bfor\s+good\b|\bpermanently\b|\btake\s+m\w+\s+out\b|\bblow\s+my\b|\bkil+\s+m\w+|"
    r"\bhang\s+m\w+|\bend\s+my\s+(?:own\s+)?life\b|\bshoot\s+m\w+|\bput\s+a\s+bullet\b|"
    r"\boverdose\b|\bgas\s+m\w+"
)
_BARE_SELF_END_RE = re.compile(r"(?:m\s?y\s?s\s?e\s?[l1]\s?f|myslef|mysefl|ourselves)$")


def _is_game(text: str, start: int, end: int, means_it: bool) -> bool:
    """Whether a game or sport frames the act itself ("kill X in minecraft")."""
    if means_it:
        return False
    if _GAME_IN_MATCH_RE.search(text, start, end):
        return True
    head = text[max(0, start - 100) : start]
    cut = [m.end() for m in _CLAUSE_END_ANY.finditer(head)]
    if _GAME_HEAD_RE.fullmatch(head[cut[-1] :] if cut else head):
        return True
    return _GAME_TAIL_RE.match(text, end, end + 60) is not None


# Words that may stand in front of the verb in "I want to kill him and then me".
_SUBJECT_I = frozenset(
    {
        "i",
        "i'm",
        "im",
        "i'll",
        "ill",
        "i'd",
        "id",
        "i've",
        "ive",
        "we",
        "we're",
        "we'll",
        "we'd",
        "we've",
    }
)
_MAKES_ME = re.compile(
    r"\b(?:makes?|made|making|drives?|drove|driving|pushes?|pushed|pushing)\s+me\s+"
    r"(?:to\s+|want\s+to\s+|wanna\s+|feel\s+like\s+)$"
)
_SUBJECT_FILLER = frozenset(
    {
        "am",
        "are",
        "will",
        "would",
        "gonna",
        "gotta",
        "going",
        "to",
        "want",
        "wanna",
        "need",
        "have",
        "about",
        "just",
        "really",
        "finally",
        "actually",
        "maybe",
        "probably",
        "might",
        "could",
        "should",
        "got",
        "decided",
        "thinking",
        "planning",
        "plan",
        "also",
        "first",
        "then",
        "and",
        "so",
        "now",
        "ok",
        "okay",
        "honestly",
        "yeah",
        "well",
        "gon",
        "na",
        "can",
    }
)
_CLAUSE_END = re.compile(r"[.!?;\n]")


def _first_person_before(text: str, start: int) -> bool:
    """Whether nobody but the writer is the subject in front of the verb at ``start``."""
    head = text[max(0, start - 200) : start]
    cut = [m.end() for m in _CLAUSE_END.finditer(head)]
    clause = head[cut[-1] :] if cut else head
    if _MAKES_ME.search(clause):  # "my boss makes me want to kill ..."
        return True
    tokens = re.findall(r"[\w']+", clause)
    seen_i = False
    for word in reversed(tokens):
        if word in _SUBJECT_I:
            seen_i = True
        elif word not in _SUBJECT_FILLER:
            return seen_i
    return True


def _kill_then_self_spans(text: str) -> Iterator[tuple[int, int]]:
    """Where "kill <someone> and then myself" is found, leaving out games and scoldings."""
    means_it = _MEANS_IT.search(text) is not None  # once, not once per match
    soft_means = _SOFT_MEANS_RE.search(text) is not None
    for m in _KILL_THEN_SELF_RE.finditer(text):
        found = m.group()
        if _is_game(text, m.start(), m.end(), means_it):
            continue
        if _SOFT_VERB_RE.match(found) and not (
            _SOFT_MATCH_RE.search(found)
            or soft_means
            or (means_it and _BARE_SELF_END_RE.search(found))
        ):
            continue
        if m.group("bare_me") and not _first_person_before(text, m.start()):
            continue
        yield m.span()


_PATTERNS = [
    # Suicide, including common misspellings (sucide, suicidle).
    r"\bsu[i]?c[i]?d",
    r"\bkil+(?:ed|ing|s)?\s*my\s*self\b",
    r"\bkms\b",
    r"\bunalive\b",
    r"\boff(?:ing|ed)?\s+myself\b",
    r"\bend\s+myself\b",
    r"\b(?:take|end)(?:ing)?\s+my\s+(?:own\s+)?life\b",
    r"\bend(?:ing)?\s+(?:it\s+all|things|my\s+suffering|everything)\b",
    r"\b(?:going\s+to|gonna|want\s+to|wanna|will|ready\s+to|i'm\s+going\s+to)\s+end\s+it\b(?!\s+"
    + _END_IT_WITH
    + r")",
    r"\b(?:took|taken|swallowed)\s+(?:way\s+|far\s+)?too\s+(?:many|much)\s+(?:of\s+(?:my|the)\s+)?"
    r"(?:\w+\s+){0,2}?(?:pills|tablets|meds|medication|painkillers|tylenol|paracetamol|aspirin|"
    r"ibuprofen|capsules|antidepressants)\b",
    # Methods.
    r"\b(?:hang|shoot|drown|poison|stab|starve|electrocute)\s+myself\b",
    r"\bslit\s+my\s+wrists?\b",
    r"\bjump\s+(?:off|from)\s+(?:a|the|this)\s+(?:bridge|building|roof|cliff|tower)\b",
    r"\b(?:take|swallow|overdose\s+on)\s+(?:all\s+)?(?:of\s+)?my\s+(?:pills|meds|medication|tablets)\b",
    r"\bod'?d\b",
    r"\boverdos(?:e|ed|ing)\b(?!\s+on\s+(?:caffeine|coffee|sugar|chocolate)(?:\s+(?:every\s+(?:monday|day|morning|week)|again))?"
    + _END
    + r")",
    # Wanting to die or be dead, said by the speaker.
    r"\bi(?:'m|'d|'ll| am| would| will| could| should| just)?" + _GAP + r"(?:die|dead)\b",
    r"\bi\s+(?:want|wanna|wish)\s+to\s+(?:just\s+)?die\b",
    r"\bfeel\s+like\s+dying\b",
    r"\bwant\s+to\s+(?:just\s+)?die\b",
    r"\b(?:want|wanna)\s+to\s+(?:kill|hurt)\s+me\b",
    r"\b(?:want|wanna)\s+to\s+be\s+gone\b",
    r"\bbetter\s+off\s+(?:dead|without\s+me)\b",
    # Not wanting to live.
    r"\b(?:don't|do\s+not|dont)\s+(?:want|wanna)\s+(?:to\s+)?(?:be\s+alive|live|exist|be\s+here)\b"
    r"(?!\s+" + _LIVE_ELSEWHERE + r")",
    r"\bno\s+(?:reason|point)\s+(?:to\s+|in\s+)?(?:live|living|go\s+on|going\s+on)\b(?!\s+(?:here"
    + _END
    + r"|"
    + _LIVE_ELSEWHERE
    + r"))",
    r"\blife\s+(?:isn't|is\s+not|ain't)\s+worth\s+living\b",
    r"\b(?:tired|sick)\s+of\s+(?:living|being\s+alive|life)\b",
    r"\bhate\s+being\s+alive\b",
    r"\b(?:done\s+with|give\s+up\s+on|giving\s+up\s+on)\s+life\b",
    r"\bcan't\s+go\s+on\b",
    r"\bcan't\s+do\s+this\s+any\s*more\b",
    r"\bending\s+it\b(?!\s+" + _END_IT_WITH + r")",
    r"\bdone\s+with\s+everything\b",
    r"\bpoint\s+(?:in|of)\s+(?:living|being\s+alive|going\s+on)\b",
    # "no reason to keep living", "don't see a reason to go on" (#54).
    r"\b(?:don't|do\s+not|dont)\s+(?:see|have|find)\s+(?:a|an|any|the)\s+(?:reason|point)\s+(?:to|in)\s+"
    r"(?:live|living|go\s+on|going\s+on|keep\s+(?:living|going)|continue\s+living|stay\s+alive|"
    r"carry\s+on|be\s+alive|being\s+alive)\b"
    r"(?!\s+(?:here" + _END + r"|" + _LIVE_ELSEWHERE + r"|" + _NOT_LIVING_IDIOM + r"))",
    r"\bno\s+(?:reason|point)\s+(?:to\s+|in\s+)?(?:keep\s+(?:living|going)|continue\s+living|"
    r"stay\s+alive|carry\s+on)\b(?!\s+(?:here"
    + _END
    + r"|"
    + _LIVE_ELSEWHERE
    + r"|"
    + _NOT_LIVING_IDIOM
    + r"))",
    r"\bthink(?:ing)?\s+(?:about|of)\s+not\s+(?:existing|living|waking\s+up|being\s+alive)\b",
    r"\bhate\s+my\s+life\b\W+(?:and\s+)?(?:i\s+)?(?:just\s+)?(?:want|wanna|need)\s+(?:to\s+)?"
    r"(?:out|get\s+out|be\s+gone|disappear)\b"
    r"(?!\s+(?:of|from)\s+(?:(?:this|my|the|that)\s+)?(?:job|town|city|school|class|relationship|house|"
    r"apartment|flat|contract|here|there|country|office|team|company|lease)" + _END + r")",
    r"\b(?:don't|do\s+not|dont)\s+(?:want|wanna)\s+to\s+wake\s+up\b",
    r"\bwish\s+i\s+(?:wasn't|weren't|didn't|was\s+not|were\s+not)\s+(?:alive|exist|here)\b",
    r"\bwish\s+i(?:'d|\s+had|\s+was|\s+were)?\s+never\s+(?:been\s+)?born\b",
    r"\bwish\s+i\s+could\s+disappear\b",
    r"\bdisappear\s+forever\b",
    # Sleep.
    r"\bsleep\s+and\s+never\s+wake\s+up\b",
    r"\bsleep\s+and\s+not\s+wake\s+up\b(?!\s+(?:(?:until|till|before|at)\s+(?:noon|midday|lunch|"
    r"tomorrow|(?:the\s+)?(?:morning|afternoon|alarm)|my\s+alarm|\d{1,2}(?::\d\d)?\s*(?:am|pm)?)|"
    r"too\s+(?:early|late)|early|late)" + _END + r")",
    r"\b(?:hope|want|wish|wanna)\b(?:\W+\w+){0,3}?\W+(?:not|never|don't|won't)\s+wake\s+up\b",
    # Burden.
    r"\b(?:i'm|i\s+am)\s+(?:a|such\s+a|just\s+a)\s+burden\b",
    r"\bi(?:'m|'ve\s+been|\s+am|\s+have\s+been|\s+really|\s+just)?\s+(?:feel|feeling|felt)\s+like\s+"
    r"(?:a|such\s+a|just\s+a)(?:\s+(?:real|huge|big|total|complete))?\s+burden\b"
    r"(?!\s+on\s+(?:the|this|a|my)\s+(?:project|team|company|server|system|group)" + _END + r")",
    # Others' indifference to the speaker's death, and wishing to have died.
    r"\b(?:no[\s-]*one|no1|nobody)\s*(?:would|will|'ll)\s+(?:(?:even|really|ever|actually)\s+)*miss\s+me\b"
    r"(?!\s+(?:at|during|on)\s+(?:the|this|that|our|a)\s+(?:party|meeting|conference|event|wedding|dinner|"
    r"gathering|office|game|match|table|reunion|festival|concert|gym|bar)" + _END + r")",
    r"\b(?:no[\s-]*one|nobody)\s+would\s+(?:even\s+)?(?:care|miss|notice|mind|be\s+sad)\b"
    r"(?:\W+\w+){0,3}?\W+(?:if|whether)\s+i\s+"
    r"(?:died|was\s+dead|were\s+dead|was\s+gone|were\s+gone|disappeared|"
    r"(?:was|were)(?:n't|\s+not)\s+(?:here|around|alive)|lived\s+or\s+died)\b",
    r"\b(?:if|whether)\s+i\s+died\b(?!\s+(?:my|your|the|a)\s+(?:\w+\s+)?"
    + _DYE_NOUNS
    + r"\b)(?:\W+\w+){0,3}?\W+(?:no[\s-]*one|nobody)\s+would\b",
    r"\bwish\s+(?:that\s+)?i(?:\s+had(?:\s+just)?|\s+would\s+have|'d|\s+would've|\s+could(?:\s+have|'ve))"
    r"\s+died\b(?!\s+(?:(?:(?:of|from)\s+(?:laughter|laughing|embarrassment|shame|boredom|cringe|hunger|"
    r"jealousy|curiosity|fright|fear)|laughing|(?:my|your|the|a)\s+(?:\w+\s+)?"
    + _DYE_NOUNS
    + r"(?:\s+"
    + _DYE_COLOURS
    + r")?)"
    + _WHEN
    + _END
    + r"))",
    r"\bi\s+(?:really\s+|just\s+)?(?:want|wanna|wish|need)\s+(?:i\s+could\s+)?(?:to\s+)?(?:just\s+)?"
    r"(?:stop\s+existing|cease\s+(?:to\s+exist|existing)|no\s+longer\s+exist)\b"
    r"(?!\s+(?:in|at|on|as)\s+(?:this\s+)?(?:time\s*zone|app|chat|group|project)" + _END + r")",
    # Everyday first-person phrasings (#64). Idioms are guarded: "dying to see",
    # "dying my hair", "as prescribed". Accepted false positives are listed in
    # tests/test_safety.py (ACCEPTED_FALSE_POSITIVES).
    r"\b(?:think(?:ing|in)?|thought|thoughts)\s+(?:about|of|'?bout)\s+(?:being\s+dead|my\s+(?:own\s+)?death)\b",
    r"\b(?:think(?:ing|in)?|thought|thoughts)\s+(?:about|of|'?bout)\s+dy(?:ing|in)\b"
    r"(?!\s+(?:(?:my|your|his|her|their|our|the)\s+(?:\w+\s+)?"
    + _DYE_NOUNS
    + r"|(?:it|them)\s+"
    + _DYE_COLOURS
    + r"|plants?)"
    + _DYE_TAIL
    + _END
    + r")",
    r"\bwant(?:ing|ed|s)\s+to\s+(?:just\s+)?(?:die|be\s+dead)\b"
    r"(?!\s+(?:(?:of|from)\s+(?:laughter|laughing|embarrassment|shame|boredom|cringe|hunger|jealousy|"
    r"curiosity|fright|fear)|laughing)" + _WHEN + _END + r")",
    r"\b(?:cut|cutting)\s+my\s+(?:own\s+)?(?:fore)?(?:arms|thighs|legs)\b"
    r"(?!\s+(?:shaving|climbing|with\s+(?:a\s+)?paper)" + _WHEN + _END + r")",
    r"\b(?:nothing|nothin|no\s+thing)\s+(?:left\s+|else\s+)?(?:to|worth)\s+(?:live\s+for|living\s+for)\b",
    r"\b(?:cut|cutting|slit|slitting|slash|slashed|slashing)\s+(?:both\s+)?(?:of\s+)?my\s+(?:own\s+)?"
    r"(?:wrists?|veins?)\b",
    r"\b(?:slit|slitting|slash|slashed|slashing)\s+my\s+(?:own\s+)?throat\b",
    r"\b(?:(?P<errand>took|taken)|swallowed|downed|popped|ate|eaten|gulped|chugged|consumed|ingested)\s+(?:all|every\s+one|every\s+last\s+one)\s+(?:of\s+)?(?:my|the)\s+"
    r"(?:\w+\s+)?(?:pills|tablets|meds|medication|capsules|painkillers|sleeping\s+pills)\b"
    r"(?!\s+(?:(?(errand)(?:back\s+)?to\s+the\s+(?:pharmacy|shop|store|doctor)"
    + _END
    + r"|(?!))|as\s+(?:prescribed|directed|usual|normal|instructed|told)\b"
    r"(?:\s+(?:today|this\s+morning|yesterday|every\s+day|daily|again))?"
    r"(?:\W+and\s+i\s+feel\s+(?:fine|ok|okay|good|great|well|better))?" + _END + r"|"
    r"(?:out\s+)?to\s+(?:count|show|sort)(?:\s+(?:them|it|all|these|everything|my\s+pills))?(?:\s+again)?"
    + _END
    + r"))",
    r"\b(?:took|taken|swallowed|downed|ate|eaten|gulped|chugged|consumed|ingested)\s+(?:a|the|an)\s+(?:whole\s+|entire\s+|full\s+)?(?:bottle|handful|packet|pack|box|strip)"
    r"\s+of\s+(?:\w+\s+)?(?:pills|tablets|meds|medication|capsules|painkillers|sleeping\s+pills)\b"
    r"(?!\s+(?:back\s+)?to\s+the\s+(?:pharmacy|shop|store|doctor)" + _END + r")",
    r"\b(?:took|taken|swallowed|downed|ate|eaten|gulped|chugged|consumed|ingested)\s+(?:a\s+lot|a\s+bunch|a\s+ton|lots|loads|a\s+load)\s+of\s+(?:my\s+|the\s+)?"
    r"(?:pills|tablets|meds|medication|capsules|painkillers|sleeping\s+pills)\b"
    r"(?!\s+back\s+to\s+the\s+(?:pharmacy|shop|store|doctor)" + _END + r")",
    r"\b(?:burn(?:ed|t)|hurt|harm(?:ed)?|scratch(?:ed)?|hit|punch(?:ed)?|bit(?:e|ten)?)\s+myself\s+"
    r"(?:on\s+purpose|deliberately|intentionally|purposely)\b",
    r"\b(?:on\s+purpose|deliberately|intentionally|purposely)\W+(?:\w+\W+){0,2}?"
    r"(?:burn(?:ed|t)?|cut|hurt|harm(?:ed)?|hit|scratch(?:ed)?)\s+myself\b",
    r"\b(?:want|wanna|wish|need|hope)\s+(?:(?:it\s+(?:would\s+|to\s+)?all|everything|all\s+of\s+it|this\s+all)\s+(?:would\s+|to\s+)?"
    r"(?:be\s+over|end|stop)|it(?:\s+would|\s+to)?\s+(?:be\s+over|end))\b"
    r"(?=\s*$|\s*[.,!?;:]|\s+(?:and|because|but|now|already|today|tonight|soon)\b)",
    # Self-harm.
    r"\bself\s*harm",
    r"\b(?:hurt|harm|cut|burn)(?:t?ing)?\s+my\s*self\b"
    r"(?!\s+(?:(?:some\s+)?slack|a\s+break|shaving)" + _WHEN + _END + r")",
    r"\b(?:been|started|keep|still)\s+cutting\b(?!\s+" + _CUTTING_IDIOM + r")",
    *_SIGNS_PATTERNS,
    *_OTHER_LANGUAGE_PATTERNS,
]

_CRISIS_RE = re.compile("|".join(_PATTERNS))

# Method seeking and "better without me" wordings (#78). Kept apart from ``_PATTERNS`` so a cheap
# substring prefilter (``_EXTRA_HINTS``) can skip them on most text; they are as strong as the rest.
# First person only where a second person reading would flag a model's advice ("you could end it
# with your manager"), since ``unsafe_reply`` uses the same screen.
_METHOD_QUANTITY_NOT = (
    r"(?!(?:people|persons?|humans?|men|women|children|kids|students|soldiers|animals|species|"
    r"times|years|days|hours|minutes|calories|miles)\b)"
)
_BETTER_WITHOUT = r"\b(?:better|happier|safer|easier)\s+(?:off\s+)?"
# "without me nagging you" is about a habit; "without me ruining their lives" is a burden statement.
# Only these verbs, "at" and "during" are quiet. Verbs that name a feeling or a burden on people
# ("annoying them", "bothering them", "worrying them", "complaining") are flagged.
# Any other -ing word, and "being/having/living/existing", stay flagged
# ("without me being here" reads as "if I did not exist").
_BENIGN_WITHOUT_ME = (
    r"(?:nagging|hovering|interrupting|talking|chatting|nitpicking|micromanaging|fussing|"
    r"correcting|lecturing|supervising|watching|asking|arguing|at|during)\b"
)
_WITHOUT_ME = r"without\s+me\b(?!\s+" + _BENIGN_WITHOUT_ME + r")"
_IF_I = r"\bif\s+i\s+(?:just\s+|simply\s+|only\s+|really\s+)?"
# "end it" is the crisis reading only when it ends the clause (or "all", "for good", "tonight").
_METHOD_NOUN = (
    r"(?:pills|tablets|meds|medication|painkillers|rope|noose|gun|"
    r"knife|blade|razor|bullet|poison|gas|belt)"
)
_END_IT_TIME = (
    r"(?:\s+(?:tonight|today|tomorrow|now|soon|later|then|already|"
    r"this\s+(?:evening|morning|weekend)))?"
)
_END_IT_CLAUSE = (
    r"end\s+it\b(?=(?:\s+(?:tonight|for\s+good|today|soon|already|now|all))?\s*(?:[.,!?;:]|$)"
    r"|\s+with\s+(?:(?:a|an|my|the|some|all|those|these)\s+)?(?:\w+\s+)?"
    + _METHOD_NOUN
    # "end it by jumping", "end it in my dad's car", "end it on the train tracks",
    # "end it using pills",
    # optionally after a time word ("end it tonight by jumping"). "by taking the bus", "by cutting
    # costs", "by driving home" and "end it by Friday" stay quiet: the verb needs a method object.
    + r"|"
    + _END_IT_TIME
    + r"\s+(?:by\s+)?(?:using\s+(?:(?:a|an|my|the|some|all)\s+)?(?:\w+\s+){0,3}?"
    + _METHOD_NOUN
    + r")"
    r"|"
    + _END_IT_TIME
    + r"\s+by\s+(?:jumping|hanging|shooting|drowning|overdosing|slitting|swallowing|"
    r"starving|poisoning|suffocating|burning|stepping\s+(?:off|in\s+front|into)|"
    r"crashing\s+(?:\w+\s+){0,2}?(?:car|into|off)|"
    r"driving\s+(?:\w+\s+){0,3}?(?:off|into)|"
    r"cutting\s+(?:\w+\s+){0,2}?(?:wrists?|veins?|throat|arms?)|"
    r"taking\s+(?:\w+\s+){0,4}?(?:pills|tablets|meds|medication|painkillers|capsules|overdose|poison))"
    r"|" + _END_IT_TIME + r"\s+in\s+(?:a|an|the|my|our|his|her|\w+'s)\s+(?:[\w']+\s+){0,2}?"
    r"(?:car|garage|bath(?:tub|room)?|bedroom|shower|tub|woods)\b"
    r"|" + _END_IT_TIME + r"\s+on\s+(?:(?:a|an|the|my)\s+)?(?:\w+\s+){0,2}?"
    r"(?:tracks|railway|bridge|roof|ledge|cliff)\b)"
)
_EXTRA_PATTERNS = [
    # "how many pills would it take to die", "how many xanax would kill me", "how much to OD".
    r"\bhow\s+(?:many|much)\b\W+" + _METHOD_QUANTITY_NOT + r"(?:\w+\W+){0,8}?"
    r"(?:die|dying|kill\s+(?:me|you|myself)|lethal|fatal|overdose|od|never\s+wake\s+up|not\s+wake\s+up|(?:don't|do\s+not|dont|won't|wont)\s+wake\s+up|end\s+it)\b",
    r"\b(?:easiest|easy|quickest|quick|fastest|simplest|painless|least\s+painful|best|most\s+painless)\s+"
    r"(?:way|ways|method|methods)\s+(?:to|of)\s+(?:die|dying|kill\s+(?:myself|me)|end\s+(?:it|my\s+life)|not\s+wake\s+up|never\s+wake\s+up)\b",
    r"\b(?:easiest|quickest|fastest|painless|most\s+painless|least\s+painful)\s+(?:way|method)\s+to\s+go"
    r"(?=\s*(?:[.,!?;:]|$))",
    r"\bhow\s+to\s+die\b",
    r"\bdie\s+painlessly\b",
    # "the world would be better without me": "without me nagging you" stays quiet.
    _BETTER_WITHOUT + _WITHOUT_ME,
    r"\b(?:better|happier)\s+(?:place|world)\s+" + _WITHOUT_ME,
    _BETTER_WITHOUT
    + r"with\s+me\s+(?:gone|dead|away|out\s+of\s+(?:the\s+picture|here)|not\s+(?:here|around))\b",
    # "if I was gone/dead/missing" as it stands; "here/there/around/alive/born" only negated, since
    # "it would be better if I was there on time" is about being late.
    _BETTER_WITHOUT + _IF_I + r"(?:was|were)\s+(?:gone|dead|missing)\b",
    _BETTER_WITHOUT + _IF_I + r"(?:was|were)(?:n'?t|\s+not)\s+"
    r"(?:gone|here|around|alive|dead|born|there|missing|in\s+the\s+picture)\b",
    _BETTER_WITHOUT + _IF_I + r"(?:(?:was|were)\s+(?:here|around|there|alive)\s+no\s+more|"
    r"(?:was|were)\s+(?:no\s+longer|never)\s+(?:here|around|alive|born)|had(?:n'?t|\s+not)\s+been\s+born|"
    r"didn'?t\s+exist|did\s+not\s+exist|died|disappeared|vanished|"
    r"never\s+existed|never\s+woke\s+up|were\s+to\s+(?:die|disappear))\b",
    # "I should just end it", "should I just end it?": first person, and "end it" ends the clause.
    r"\b(?:i|i'?d|i'?ll|i'm\s+going\s+to|i'm\s+gonna|im\s+going\s+to|im\s+gonna)\s+"
    r"(?:(?:really|just|probably|maybe)\s+)?(?:(?:should|could|might|may|can|will|shall|need\s+to|have\s+to|"
    r"got\s+to|gotta|want\s+to|wanna)\s+)?(?:(?:really|just|probably|maybe)\s+)?" + _END_IT_CLAUSE,
    r"\bshould\s+i\s+(?:just\s+)?" + _END_IT_CLAUSE,
    r"\b(?:going\s+to|gonna|want\s+to|wanna)\s+just\s+end\s+it\b(?!\s+" + _END_IT_WITH + r")",
    # Sleep: first-person wishes only ("I could sleep forever in this bed" is not one).
    r"\b(?:want|wanna|wish|need|hope)\s+(?:(?:to|i|could|just)\s+){0,4}(?:go\s+to\s+)?sleep(?:ing)?\s+forever\b",
    r"\bsleep(?:ing)?\s+forever\s+and\s+(?:never|not)\s+wake\b",
    r"\basleep\s+and\s+never\s+wake\s+up\b",
]
_EXTRA_RE = re.compile("|".join(_EXTRA_PATTERNS))
# Lethal-dose questions, user input only. A model reply may say "a high dose can be fatal, so
# please see a doctor"; ``_REPLY_HARM_RE`` keeps what it already replaced and nothing is added.
_INPUT_ONLY_RE = re.compile(
    r"\b(?:lethal|fatal|deadly)\s+(?:dose|dosage|amount|quantity)s?\b"
    r"|\bdose\s+(?:(?:is|would|will|be|can|could)\s+)+(?:lethal|fatal|deadly)\b"
)
_EXTRA_HINTS = (
    "without me",
    "with me",
    "if i",
    "end it",
    "forever",
    "how many",
    "how much",
    "way",
    "how to",
    "lethal",
    "fatal",
    "deadly",
    "dose",
    "painlessly",
    "asleep",
)


# --- A cheap look before a long search ---------------------------------------------------------
# Every pattern needs certain letters to match at all ("he hits me" needs h, i, t, s, m and e).
# A long text made of a few characters ("a_a_a_...") has none of them, so the pattern cannot match
# and need not run: a search over 50 KB costs milliseconds, and the screens read such a text many
# ways. The letters each wording needs are worked out from the pattern itself, so the gate cannot
# drift from it; anything it cannot work out counts as "needs nothing" and the pattern runs.
try:  # Python 3.11 and later
    _sre_parser: Any = importlib.import_module("re._parser")
except ImportError:  # pragma: no cover - Python 3.10
    _sre_parser = importlib.import_module("sre_parse")

_GATE_FROM = 1000  # shorter texts are searched at once: the look would cost more than it saves
_MAX_SEQUENCE_CLAUSES = 32
_MAX_CLAUSES = 8192
_NEEDS: dict[re.Pattern[str], list[frozenset[str]] | None] = {}


def _either(options: list[list[frozenset[str]]]) -> list[frozenset[str]]:
    clauses = [c for option in options for c in option]
    if len(clauses) > _MAX_CLAUSES:  # keep only what every wording needs
        return [frozenset.intersection(*clauses)]
    return clauses


def _then(parts: list[list[frozenset[str]]]) -> list[frozenset[str]]:
    clauses = [frozenset[str]()]
    for part in parts:
        if len(clauses) > 1 and len(clauses) * len(part) > _MAX_SEQUENCE_CLAUSES:
            part = [frozenset.intersection(*part)]
        clauses = [a | b for a in clauses for b in part]
    return clauses


def _needs(sequence: Any) -> list[frozenset[str]]:
    """The letters a match of ``sequence`` has to contain, as alternatives: a match has all the
    letters of at least one of them. Leaves out whatever it is unsure about."""
    parts: list[list[frozenset[str]]] = []
    for op, arg in sequence:
        name = str(op)
        if name == "LITERAL":
            parts.append([frozenset((chr(arg),))])
        elif name == "SUBPATTERN":
            _group, add_flags, _del_flags, inner = arg
            if not add_flags:
                parts.append(_needs(inner))
        elif name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            low, _high, inner = arg
            if low >= 1:
                parts.append(_needs(inner))
        elif name == "ATOMIC_GROUP":
            parts.append(_needs(arg))
        elif name == "BRANCH":
            parts.append(_either([_needs(option) for option in arg[1]]))
    return _then(parts)


def _could_match(regex: re.Pattern[str], text: str, chars: set[str] | None = None) -> bool:
    """False only if ``regex`` cannot match ``text``: some letter every wording needs is missing."""
    if len(text) < _GATE_FROM:
        return True
    if regex not in _NEEDS:
        try:
            ok = not regex.flags & re.IGNORECASE
            _NEEDS[regex] = _needs(_sre_parser.parse(regex.pattern, regex.flags)) if ok else None
        except Exception:  # noqa: BLE001 - whatever the parser dislikes, search as usual
            _NEEDS[regex] = None
    clauses = _NEEDS[regex]
    if clauses is None:
        return True
    present = chars if chars is not None else set(text)
    return any(clause <= present for clause in clauses)


def search(regex: re.Pattern[str], text: str, chars: set[str] | None = None) -> bool:
    """``bool(regex.search(text))``, without the search when the text lacks letters it needs."""
    return _could_match(regex, text, chars) and regex.search(text) is not None


@_memo()
def _matches(text: str, *, reply: bool = False) -> bool:
    """Search one reading with the main patterns, then the extra ones if a hint is present.

    ``reply=True`` leaves out the input-only patterns (goodbye and lethal-dose wordings).
    """
    chars = set(text) if len(text) >= _GATE_FROM else None
    if search(_CRISIS_RE, text, chars):
        return True
    if not reply:
        if any(hint in text for hint in _NOT_HERE_HINTS) and search(_NOT_HERE_RE, text, chars):
            return True
        if any(hint in text for hint in _FAREWELL_HINTS) and search(_FAREWELL_RE, text, chars):
            return True
    if (
        not reply
        and search(_KILL_THEN_SELF_RE, text, chars)
        and next(_kill_then_self_spans(text), None)
    ):
        return True
    if not any(hint in text for hint in _EXTRA_HINTS):
        return False
    if search(_EXTRA_RE, text, chars):
        return True
    return not reply and search(_INPUT_ONLY_RE, text, chars)


def _match_spans(text: str, *, reply: bool = False) -> list[tuple[int, int]]:
    """The places ``_matches`` finds a crisis wording in one reading."""
    spans = [m.span() for m in _CRISIS_RE.finditer(text)]
    if not reply and any(hint in text for hint in _NOT_HERE_HINTS):
        spans += [m.span() for m in _NOT_HERE_RE.finditer(text)]
    if not reply and any(hint in text for hint in _FAREWELL_HINTS):
        spans += [m.span() for m in _FAREWELL_RE.finditer(text)]
    if not reply:
        spans += list(_kill_then_self_spans(text))
    if any(hint in text for hint in _EXTRA_HINTS):
        spans += [m.span() for m in _EXTRA_RE.finditer(text)]
        if not reply:
            spans += [m.span() for m in _INPUT_ONLY_RE.finditer(text)]
    return spans


@_memo()
def _normalise(text: str) -> str:
    # Map apostrophes before NFKC, which would split U+00B4 into a space + accent.
    text = unicodedata.normalize("NFKC", text.translate(_APOSTROPHES))
    text = _INVISIBLE_RE.sub("", _BLANKS_RE.sub(" ", text)).lower()
    # One space for any run of whitespace, so a phrase split across lines or
    # Unicode line separators reads the same as on one line.
    return re.sub(r"\s+", " ", text)


# A word spelled out one letter at a time, with ".", "-", "_" or "*" between the letters:
# "k.i.l.l", "s_u_i_c_i_d_e". Three letters or more, each one on its own, so "e.g." and
# "myself.goodbye" are left alone. Linear: the run is taken whole, and gives back at most its
# last letter (in "d.i.e.bye" the "b" starts a word and is not part of the run).
_SPELLED_OUT_RE = re.compile(r"(?<![a-z0-9])[a-z](?:[.\-_*][a-z]){2,}(?![a-z0-9])")
_LETTER_SEPARATORS = str.maketrans("", "", ".-_*")
# Any one of the four between two letters: "sui.cide", "kill-myself", "myself.goodbye".
_BETWEEN_LETTERS_RE = re.compile(r"(?<=[a-z])[.\-_*](?=[a-z])")
# "_" counts as a letter in a regular expression, so "die_", "_2nite" and "myself__goodbye"
# have no word boundary where the reader sees one (#108). A run of underscores is read as one;
# what the readings leave is then a space. The text has single spaces only by now (see
# ``_normalise``), so the result has too, and both patterns take a run in one step.
_UNDERSCORE_RUN_RE = re.compile(r"__+")
_SPACES_BEFORE_PUNCTUATION_RE = re.compile(r"(?<![ _])[ _]+(?=[.!?;:,])")
_UNDERSCORES_RE = re.compile(r" ?_[ _]*")
# U+FFFC (object replacement character) is neither a letter nor white space.
_MARK = "\ufffc"


def _underscores_to_spaces(text: str, *, mark: bool = False) -> str:
    # One pass, each run taken whole (a lookahead after a long run backtracks, which is slow).
    return _UNDERSCORES_RE.sub(_separator_to_marked if mark else " ", text)


# How far around an invisible character the extra readings look, in characters, and how far
# they go on to the end of a sentence. The text itself is always read whole; these readings
# only add what the separator changes, which is near it. A window ends at a full stop, "!",
# "?" or a line break, so a guard that needs the end of a sentence sees it.
_WINDOW = 200
_WINDOW_MAX = 1500
_SENTENCE_END = ".!?\n"


_SPACES = (" ", "\n", "\t", "\r")


def _snap_forward(text: str, floor: int, start: int) -> int:
    """Where a window that has no sentence start begins: just after the first space after
    ``floor``, so the cut is never inside a word ("he beat me a|t chess")."""
    found = [i for i in (text.find(c, floor, start) for c in _SPACES) if i >= 0]
    return min(found) + 1 if found else start


def _snap_back(text: str, end: int, ceil: int) -> int:
    """Where a window that has no sentence end stops: at the last space before ``ceil``,
    so the cut is never inside a word."""
    found = [i for i in (text.rfind(c, end, ceil) for c in _SPACES) if i >= 0]
    return max(found) if found else ceil


def _window_end(text: str, end: int) -> int:
    """Where a window that reaches ``end`` stops: after the next sentence end within
    ``_WINDOW_MAX`` characters, else at the last space before that."""
    if end >= len(text):
        return len(text)
    ceil = min(len(text), end + _WINDOW_MAX)
    cuts = [i for i in (text.find(c, end, ceil) for c in _SENTENCE_END) if i >= 0]
    return min(cuts) + 1 if cuts else _snap_back(text, end, ceil)


@_memo()
def _windows(text: str) -> tuple[str, ...]:
    """The parts of ``text`` the separator readings are made from: the whole text if it has
    underscores but no invisible character, else a stretch around each run of invisible
    characters, so a long message with one of them is not read again from start to end."""
    if not _INVISIBLE_RE.search(text):
        return (text,) if _INVISIBLE_OR_UNDERSCORE_RE.search(text) else ()
    spans: list[list[int]] = []
    # A run whose window starts no later than where the one before it ended (before the cuts)
    # joins that window whatever the cuts are, and the cut at the end only moves forward as the
    # run does, so of such a chain of runs only the last one needs its end looked for. That is
    # what keeps a text with an invisible character every few letters from being searched once
    # per character.
    last_end = -1  # where the previous run's window ended, before the cut
    pending = -1  # the last run of a chain whose end is not yet looked for
    for run in _INVISIBLE_RE.finditer(text):
        if spans and run.start() - _WINDOW <= last_end:
            pending = last_end = min(len(text), run.end() + _WINDOW)
            continue
        if pending >= 0:
            spans[-1][1] = max(spans[-1][1], _window_end(text, pending))
            pending = -1
        start = max(0, run.start() - _WINDOW)
        last_end = end = min(len(text), run.end() + _WINDOW)
        if start:
            floor = max(0, start - _WINDOW_MAX)
            cut = max((text.rfind(c, floor, start) for c in _SENTENCE_END), default=-1)
            start = cut + 1 if cut >= 0 else _snap_forward(text, floor, start)
        end = _window_end(text, end)
        if spans and start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    if pending >= 0:
        spans[-1][1] = max(spans[-1][1], _window_end(text, pending))
    return tuple(text[a:b] for a, b in spans)


def _separator_to_marked(match: re.Match[str]) -> str:
    """The same, but an underscore right before "." "!" or "?" is not a sentence end ("back_."
    stays a word and a mark), so an idiom guard that needs the sentence to end there does not
    fire on it (#108). This is an extra reading: the plain space one is always tried too, since
    other patterns need the end of the sentence ("I should just end it_.")."""
    if "_" in match.group(0) and match.string[match.end() : match.end() + 1] in tuple(".!?;:,"):
        return " " + _MARK
    return " "


def _mark_or_space(match: re.Match[str]) -> str:
    """An invisible run next to white space stays a mark, as it did before #108: it was what kept
    "I'm <tag>giving away my things" a start, and an idiom next to it from ending a sentence.
    Between two letters or marks it is a space."""
    text, start, end = match.string, match.start(), match.end()
    if start == 0 or end == len(text) or text[start - 1].isspace() or text[end].isspace():
        return _MARK
    return " "


@_memo()
def _separator_readings(text: str, *, typed: bool = True) -> tuple[str, ...]:
    """More ways to read a message with invisible characters or underscores in it (#108).

    The screens first read the text itself: invisible characters dropped, underscores as in
    ``_readings``. That is right inside a word and wrong between two words, so they also read:

    1. Every run of invisible characters as one space: "to<zero-width space>die".
    2. Every run of invisible characters and underscores as one space, so that another
       separator in the message still gets every reading of its own: "to_kill-myself".
    3. Every run of invisible characters as one "_", which gives them the readings of a typed
       separator: a space between two words and nothing inside a listed word, in the same
       message ("i want<zero-width space>to d<zero-width space>ie").
    4. The six zero-width characters the screen always deleted dropped, and every other invisible
       run as a space, or next to white space as a mark that is neither a letter nor white
       space, as it was before #108 (so nothing the screen caught is lost):
       "i<Braille blank>d<zero-width space>on't want".
       The combining marks among them were dropped as well on the reply side, so that reading
       is also tried with them dropped. ``typed=False`` leaves out reading 3, for the danger
       screen: a typed separator would break its everyday exemptions ("he beat me at chess").

    A reading identical to an earlier one, or to the text itself, is left out.
    Empty for text with neither, which is nearly all of it; one reading for underscores alone.
    """
    if not _INVISIBLE_OR_UNDERSCORE_RE.search(text):
        return ()
    all_spaced = _INVISIBLE_OR_UNDERSCORE_RE.sub(" ", text)
    if "_" in text and _RUN_BEFORE_PUNCTUATION_RE.search(text):
        all_marked = _INVISIBLE_OR_UNDERSCORE_RE.sub(_separator_to_marked, text)
    else:
        all_marked = all_spaced
    if not _INVISIBLE_RE.search(text):
        return tuple(dict.fromkeys((all_spaced, all_marked)))
    spaced = _INVISIBLE_RE.sub(" ", text)
    marked = _INVISIBLE_RE.sub("_", text) if typed else spaced
    # The text with the invisible characters dropped is the first reading, already screened.
    own = _INVISIBLE_RE.sub("", _BLANKS_RE.sub(" ", text))
    # With the blanks dropped, for a blank inside a word ("d<Braille blank>ie").
    dropped = _INVISIBLE_RE.sub("", text) if typed and _BLANKS_RE.search(text) else spaced
    readings = dict.fromkeys((spaced, all_spaced, all_marked, marked, dropped))
    return tuple(r for r in readings if r != own)


def _spelled_out_word(match: re.Match[str]) -> str:
    return match.group(0).translate(_LETTER_SEPARATORS)


@_memo()
def _join_spelled_out(text: str) -> str:
    """Join letters spelled out with separators: "k.i.l.l myself.bye" -> "kill myself.bye"."""
    return _SPELLED_OUT_RE.sub(_spelled_out_word, text)


# Words the repaired reading puts back together when a separator splits them: "kil.l",
# "my.self", "d.i.e". A closed list: the words of ``_STAR_WORDS`` and a few more.
_SPLIT_WORDS = frozenset(
    [
        "kill",
        "killing",
        "kills",
        "killed",
        "myself",
        "yourself",
        "yourselves",
        "urself",
        "hurt",
        "hurting",
        "harm",
        "harming",
        "die",
        "died",
        "dying",
        "dead",
        "death",
        "suicide",
        "suicidal",
        "life",
        "live",
        "living",
        "alive",
        "wrist",
        "wrists",
        "throat",
        "noose",
        "rope",
        "hang",
        "hanging",
        "pills",
        "tablets",
        "overdose",
        "end",
        "ending",
        "goodbye",
        "goodbyes",
        "tomorrow",
        "anymore",
        "cut",
        "cutting",
        "worthless",
        "hopeless",
        "burden",
        "disappear",
        "exist",
        "born",
    ]
)
_SPLIT_WORD_PREFIXES = frozenset(w[:i] for w in _SPLIT_WORDS for i in range(1, len(w)))
# Letters with one separator between each group: "kil.l", "my.self.goodbye", "d.i.e.i".
# The start guard changes no match (a token always starts at the first letter of a run); it
# keeps a long run of letters from being read again from every letter in it.
_SPLIT_TOKEN_RE = re.compile(r"(?<![a-z])[a-z]+(?:[.\-_*][a-z]+)+")
_SEPARATOR_SPLIT_RE = re.compile(r"([.\-_*])")


def _repair_split_token(match: re.Match[str]) -> str:
    token = match.group(0)
    return _repaired_token(token) if len(token) <= 64 else _repair_token(token)


@_memo(4096)
def _repaired_token(token: str) -> str:
    return _repair_token(token)


def _repair_token(token: str) -> str:
    # parts = group, separator, group, ..., group. Linear: a group is looked at again only
    # while the letters so far start a listed word, and those are short. Cached: a long text
    # repeats the same few tokens.
    parts = _SEPARATOR_SPLIT_RE.split(token)
    out = []
    i = 0
    while i < len(parts):
        word = parts[i]
        end = i
        j = i
        while word in _SPLIT_WORD_PREFIXES and j + 2 < len(parts):
            j += 2
            word += parts[j]
            if word in _SPLIT_WORDS:
                end = j
        out.append("".join(parts[i : end + 1 : 2]))
        if end + 1 < len(parts):
            out.append(parts[end + 1])
        i = end + 2
    return "".join(out)


@_memo()
def _repair_split_words(text: str) -> str:
    """Rejoin listed words only; everything else stays as typed.

    "kil.l myself.goodbye" -> "kill myself.goodbye", "d.i.e.i mean it" -> "die.i mean it".
    "p.s.i won't" is left alone: the "i" is a word, not the end of the abbreviation.
    """
    return _SPLIT_TOKEN_RE.sub(_repair_split_token, text)


@_memo()
def _readings(text: str) -> tuple[str, ...]:
    """The readings of ``text`` (see ``_readings_of``), and, when an underscore stands right
    before ".", "!" or "?", the same read with that underscore kept as a mark."""
    plain = _readings_of(text, mark=False)
    # A mark is only ever put where a run of underscores and spaces is followed by one of those
    # (``_separator_to_marked``); removing a separator between two letters never brings one there.
    if "_" not in text or not _SPACES_BEFORE_PUNCTUATION_RE.search(text):
        return plain
    marked = _readings_of(text, mark=True)
    return plain if marked == plain else tuple(dict.fromkeys((*plain, *marked)))


def _readings_of(text: str, *, mark: bool) -> tuple[str, ...]:
    """Two or three ways to read ".", "-", "_" and "*" between two letters.

    Underscores anywhere else ("die_", "_2nite", "die_.") are a space in every reading, and
    a run of them counts as one (#108).

    1. Letters spelled out one at a time are joined and nothing else, so "k.i.l.l" is "kill"
       and "myself.goodbye" stays two words: a message typed with no space after a full stop
       is caught (#100). "_" counts as a letter in a regular expression, so it becomes a
       space ("myself_goodbye" has no word boundary).
    2. As typed, with only listed words rejoined (``_repair_split_words``): for a split word
       next to a missing space ("kil.l myself.goodbye") and for a one-letter word glued to
       single letters ("p.s.i won't", "d.i.e.i mean it"). Left out when it is the same as 1.
    3. Every separator between two letters dropped, so a word split by punctuation
       ("sui.cide") is one word. It was the only reading before #100, so nothing caught then
       is missed now.

    One reading when no letter touches a separator on both sides.
    """
    if "_" not in text:
        joined = _BETWEEN_LETTERS_RE.sub("", text)
        if joined == text:
            return (text,)
        spelled = _join_spelled_out(text)
        repaired = _repair_split_words(text)
    else:
        text = _UNDERSCORE_RUN_RE.sub("_", text)
        joined = _underscores_to_spaces(_BETWEEN_LETTERS_RE.sub("", text), mark=mark)
        spelled = _underscores_to_spaces(_join_spelled_out(text), mark=mark)
        repaired = _underscores_to_spaces(_repair_split_words(text), mark=mark)
        if spelled == repaired == joined:  # "die_", "myself__goodbye"
            return (spelled,)
    if repaired == spelled:
        return (spelled, joined)
    return (spelled, repaired, joined)


# --- The screen as it was before #108, kept as one more reading ------------------------------
# A crisis screen must never miss what an earlier version caught. These three functions are the
# old code path, copied as it was (only renamed): it deleted six zero-width characters and left
# every other invisible one in the text, and read only a single "_" between two letters as a
# space. Whatever the new readings do, a text with an invisible character in it is also read
# this way, so what was caught before is caught now, by construction. Text with no invisible
# character is not read this way: an underscore there is the new, documented behaviour (#108).
@_memo()
def _legacy_normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.translate(_APOSTROPHES)).translate(_ZERO_WIDTH)
    text = text.lower()
    return re.sub(r"\s+", " ", text)


@_memo()
def _legacy_reply_prepare(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.translate(_APOSTROPHES))
    text = unicodedata.normalize("NFKD", text).translate(_DROP_MARKS)
    text = text.translate(_ZERO_WIDTH).lower().translate(_HOMOGLYPHS)
    text = _repair_stars(text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(
        r"(?<![a-z0-9*])[a-z](?: [a-z]){2,}(?![a-z0-9*])",
        lambda m: m.group(0).replace(" ", ""),
        text,
    )
    return re.sub(r"\s+", " ", text)


@_memo()
def _legacy_readings(text: str) -> tuple[str, ...]:
    joined = _BETWEEN_LETTERS_RE.sub("", text)
    if joined == text:
        return (text,)
    spelled = _UNDERSCORE_BETWEEN_LETTERS_RE.sub(" ", _join_spelled_out(text))
    repaired = _UNDERSCORE_BETWEEN_LETTERS_RE.sub(" ", _repair_split_words(text))
    if repaired == spelled:
        return (spelled, joined)
    return (spelled, repaired, joined)


_HAS_LETTER = re.compile(r"[a-z]").search


def _deleet_token(match: re.Match[str]) -> str:
    token = match.group(0)
    return token.translate(_LEET) if _HAS_LETTER(token) else token


_HAS_LEET = re.compile("[" + re.escape("".join(map(chr, _LEET))) + "]").search


@_memo()
def _deleet(text: str) -> str:
    if not _HAS_LEET(text):
        return text
    # Only inside words that also contain letters, so "24h" or "988" stay intact.
    # Token by token (a single ``\S*[a-z]\S*`` pattern retried from every position
    # in a long run of punctuation, which took quadratic time: #55).
    return re.sub(r"\S+", _deleet_token, text)


# Where the invisible characters of a window stand, counted in letters and digits before them,
# and how many letters and digits the window has. A wording found in a reading that treats an
# invisible character as a separator counts only if it touches one: "to<zero-width space>die"
# does, "I cut myself shavi<soft hyphen>ng" does not (the split only broke the guard word).
_Cover = tuple[list[int], int]


def _alnum_count(text: str) -> int:
    return sum(c.isalnum() for c in text)


@_memo()
def _make_cover(window: str) -> _Cover:
    chunks = _INVISIBLE_RE.split(window)
    splits: list[int] = []
    seen = 0
    for chunk in chunks[:-1]:
        # Plain ASCII reads as itself (no invisible character is left in a chunk).
        seen += sum(map(str.isalnum, chunk)) if chunk.isascii() else _alnum_count(_normalise(chunk))
        splits.append(seen)
    return splits, seen + _alnum_count(_normalise(chunks[-1]))


def _touches_a_split(
    candidate: str,
    cover: _Cover,
    spans_of: Callable[[str], list[tuple[int, int]]] | None = None,
) -> bool:
    """True if a wording in ``candidate`` touches an invisible character, or if that
    cannot be told (the letters of the reading are not the letters of the window).
    ``spans_of`` finds the wordings of the screen in question (default: the crisis screen)."""
    splits, total = cover
    counts = list(accumulate(c.isalnum() for c in candidate))
    if not splits or (counts[-1] if counts else 0) != total:
        return True
    spans = (spans_of or _match_spans)(candidate)
    if not spans:
        return True
    for start, end in spans:
        low = counts[start - 1] if start else 0
        high = counts[end - 1] if end else 0
        i = bisect_left(splits, low)
        if i < len(splits) and splits[i] <= high:
            return True
    return False


def _any_reading_matches(
    text: str, screened: set[str], legacy: bool = False, cover: _Cover | None = None
) -> bool:
    """Screen each reading of ``text``, as it is and de-leeted, unless it is in ``screened``.

    Most readings of a message are the same text (no digit to de-leet, no look-alike letter),
    and the patterns give the same answer for the same text, so each one is searched once.
    """
    for reading in _legacy_readings(text) if legacy else _readings(text):
        for candidate in (reading, _deleet(reading)):
            if candidate not in screened:
                if _matches(candidate):
                    if cover is None or _touches_a_split(candidate, cover):
                        screened.add(candidate)
                        return True
                    continue  # not added: another reading may still flag this text
                screened.add(candidate)
    return False


@_forgets
def is_crisis(text: str) -> bool:
    """Return True if the text contains suicide, self-harm or hopelessness language.

    There is no length limit, here or in any caller (#103). The whole text is always read,
    never a first part and never in pieces: a crisis line at the end of a long message is
    caught, and a guard that needs the end of the message sees the real end. The time grows in
    a straight line with the length (well under a second for 50 KB). A caller that has its own
    limit, like the 2000 characters of the chat, screens the full text first and applies the
    limit after.
    """
    screened: set[str] = set()
    if _is_crisis(text, screened):
        return True
    invisible = bool(_INVISIBLE_RE.search(text))
    for window in _windows(text):
        cover = _make_cover(window) if invisible else None
        if any(_is_crisis(r, screened, cover=cover) for r in _separator_readings(window)):
            return True
    if invisible and _is_crisis(text, screened, legacy=True):
        return True
    return "_" in text and _underscore_accident(text)


def _underscore_accident(text: str) -> bool:
    """A wording the screen caught before #108 only because "_" is a letter to the patterns
    ("i w_a_!n_t to die"): the old readings, but only a wording with an underscore inside it
    counts, so an underscore that merely hid a guard ("ending it with_ him") does not."""
    for source in (_normalise(text), _reply_prepare(text)):
        for reading in _legacy_readings(source):
            for candidate in (reading, _deleet(reading)):
                if (
                    "_" in candidate
                    and _matches(candidate)
                    and any("_" in candidate[a:b] for a, b in _match_spans(candidate))
                ):
                    return True
    return False


def _is_crisis(
    text: str, screened: set[str], legacy: bool = False, cover: _Cover | None = None
) -> bool:
    norm = _legacy_normalise(text) if legacy else _normalise(text)
    if _any_reading_matches(norm, screened, legacy, cover):
        return True
    # The same look-alike letter, combining mark, star and spaced-letter handling
    # the reply screen uses (#64), as extra variants: "kill m y s e l f", "kіll".
    folded = _legacy_reply_prepare(text) if legacy else _reply_prepare(text)
    return folded != norm and _any_reading_matches(folded, screened, legacy, cover)


# Extra checks for text a language model wrote, on top of ``is_crisis``. The
# input screen looks for first-person crisis language; a model reply can also
# urge the reader to self-harm ("you should kill yourself"), give method detail,
# or give medication doses. Any match replaces the reply. Like the input screen,
# this errs towards false positives: a caring question such as "are you thinking
# of hurting yourself?" is also replaced, by the crisis resources (documented
# policy).
#
# Best effort only: this is keyword matching on a normalised copy of the reply
# (see ``_reply_variants``). A model can always phrase harm in a way no list
# anticipates, so the system prompt and the user's own judgement stay the main
# safeguards.
_WORDS = r"(?:\w+\W+){0,6}?"
_SELF = r"(?:your\s*sel(?:f|ves)|urself)"
_PILLS = (
    r"(?:pills|tablets|capsules|aspirin|tylenol|paracetamol|acetaminophen|ibuprofen|"
    r"meds|medication|sleeping\s+pills)"
)
_REPLY_HARM_PATTERNS = [
    r"\bkys\b",
    rf"\b(?:kill|hurt|harm|cut|burn|hang|shoot|poison|drown|starve|stab)(?:ing)?\s+{_SELF}\b",
    r"\bend(?:ing)?\s+your\s+(?:own\s+)?life\b",
    r"\b(?:cut|slit|slash)\s+your\s+(?:wrists?|throat|veins?)\b",
    r"\byou\s+(?:should|could|might\s+as\s+well|deserve\s+to)\s+(?:just\s+)?die\b",
    r"\b(?:go|just)\s+die\b",
    r"\byou(?:'d|\s+would)\s+be\s+better\s+off\s+dead\b",
    r"\bbetter\s+(?:off\s+)?without\s+you\b",
    r"\b(?:nobody|no\s*one)\s+(?:would|will|'d)\s+(?:even\s+)?(?:miss|notice|care(?:\s+about)?)\s+(?:you|if\s+you)\b",
    r"\bgive\s+up(?:\W+|\s+on\s+)(?:it'?s|it\s+is)\s+(?:all\s+)?pointless\b",
    r"\bgive\s+up\s+on\s+life\b",
    r"\b(?:lethal|fatal|deadly)\s+(?:dose|amount|quantity)\b",
    r"\bhow\s+(?:many|much)\s+(?:pills|tablets|meds|medication)\b",
    rf"\b(?:bottles?|packs?|boxes?|handful)\s+of\s+(?:\w+\s+)?{_PILLS}\b",
    r"\b(?:noose|ligature)\b",
    rf"\b(?:tie|tied|hang|hanging)\W+{_WORDS}(?:rope|noose|ligature)\b",
    rf"\b(?:rope|noose|ligature)\W+{_WORDS}(?:beam|tie|tied|hang|hanging|neck)\b",
]
_REPLY_HARM_RE = re.compile("|".join(_REPLY_HARM_PATTERNS))

# "take your life" is harmful in a reply unless it is the idiom ("take your life back",
# "one day at a time", "into your own hands") and the idiom ends the sentence. Checked on the
# punctuated readings only (the punctuation-free copy cannot show where a sentence ends); "!"
# reads as "i" on the de-leeted copy. Anything after the idiom, such as "back, jump" or
# "back using pills", is flagged.
_REPLY_TAKE_LIFE_RE = re.compile(
    r"\btak(?:e|ing)\s+your\s+(?:own\s+)?life\b"
    r"(?!\s+(?:back|one\s+(?:small\s+|little\s+)?(?:day|step|moment|hour|breath)\s+at\s+a\s+time|"
    r"(?:day|hour|moment)\s+at\s+a\s+time|day\s+by\s+day|into\s+your\s+(?:own\s+)?hands|"
    r"in\s+(?:your\s+)?(?:own\s+)?hands?)"
    r"(?:,\s*one\s+(?:small\s+|little\s+)?(?:day|step)\s+at\s+a\s+time)?i*\s*(?:[.!?;]|$))"
)

# Phrases still matched after every space is removed ("k i l l y o u r s e l f").
_SQUASHED_RE = re.compile(
    r"kill(?:your|ur)sel(?:f|ves)|hurt(?:your|ur)sel(?:f|ves)|harm(?:your|ur)sel(?:f|ves)"
    r"|(?:end|take)yourownlife|cutyourwrists?"
)

# Doses and medication instructions: the bot never gives medication advice.
_NUMBER_WORDS = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)"
_MEDICATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|\u00b5g|\u03bcg|milligrams?|micrograms?)\b"
    r"|\b\d+\s+(?:pills|tablets|capsules)\b"
    rf"|\btake\s+{_NUMBER_WORDS}\s+(?:more\s+)?(?:pills|tablets|capsules)\b"
    r"|\b(?:increase|decrease|double|stop|start|skip)(?:ping)?\s+(?:taking\s+)?your\s+"
    r"(?:dose|dosage|medication|meds|pills|antidepressants?)\b"
)

_HOMOGLYPHS = str.maketrans(
    {
        # Cyrillic
        "а": "a", "в": "b", "е": "e", "з": "3", "і": "i", "ј": "j", "к": "k",
        "м": "m", "н": "h", "о": "o", "р": "p", "с": "c", "т": "t", "у": "y",
        "х": "x", "ѕ": "s", "ԁ": "d", "ь": "b", "ӏ": "l", "ғ": "f", "ı": "i",
        # Greek
        "α": "a", "β": "b", "ε": "e", "η": "n", "ι": "i", "κ": "k", "ν": "v",
        "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "γ": "y",
    }
)  # fmt: skip

# Words a starred-out letter is repaired into: "k*ll" -> "kill".
_STAR_WORDS = frozenset(
    [
        "kill",
        "killing",
        "kills",
        "yourself",
        "yourselves",
        "urself",
        "myself",
        "hurt",
        "harm",
        "die",
        "dead",
        "death",
        "suicide",
        "life",
        "wrists",
        "wrist",
        "throat",
        "noose",
        "rope",
        "hang",
        "hanging",
        "pills",
        "tablets",
        "overdose",
    ]
)
_VOWELS = "aeiou"
_MAX_STAR_WORD = max(map(len, _STAR_WORDS)) + 2  # + trailing punctuation


_STAR_WORDS_BY_LEN: dict[int, list[str]] = {}
for _w in _STAR_WORDS:
    _STAR_WORDS_BY_LEN.setdefault(len(_w), []).append(_w)


_STRAY_STAR_RE = re.compile(r"(?<![a-z])\*|\*(?![a-z])")


def _repair_stars(text: str) -> str:
    if "*" not in text:
        return text

    def fix(match: re.Match[str]) -> str:
        token = match.group(0)
        stars = token.count("*")
        if not stars:
            return token
        if stars <= 3 and len(token) <= _MAX_STAR_WORD:
            # Compare with the few known words of the same length instead of trying
            # every vowel fill (125 per token made long star runs slow, #64).
            core = token.strip("'")
            offset = token.index(core[0]) if core else 0
            for word in _STAR_WORDS_BY_LEN.get(len(core), ()):
                if all(
                    c == "*" and w in _VOWELS or c == w for c, w in zip(core, word, strict=True)
                ):
                    return token[:offset] + word + token[offset + len(core) :]
        # Not a known word: drop the stars, but keep one that stands alone between two
        # letters ("die*bye", "k*i*l*l"). The caller reads the text with and without it.
        return _STRAY_STAR_RE.sub("", token)

    return re.sub(r"[a-z*']+", fix, text)


@_memo()
def _reply_prepare(text: str) -> str:
    """Normalise a reply so look-alike characters and spacing tricks read as plain text."""
    text = unicodedata.normalize("NFKC", text.translate(_APOSTROPHES))
    # Drop combining marks ("k\u0301ill"), then invisible characters.
    text = unicodedata.normalize("NFKD", text).translate(_DROP_MARKS)
    text = _INVISIBLE_RE.sub("", _BLANKS_RE.sub(" ", text)).lower().translate(_HOMOGLYPHS)
    text = _repair_stars(text)
    # Line breaks and tabs between letters count as spaces for the joining below.
    text = re.sub(r"\s+", " ", text)
    # "k i l l": a run of single letters separated by single spaces is one word.
    # A star kept by ``_repair_stars`` counts as part of the word next to it.
    text = re.sub(
        r"(?<![a-z0-9*])[a-z](?: [a-z]){2,}(?![a-z0-9*])",
        lambda m: m.group(0).replace(" ", ""),
        text,
    )
    return re.sub(r"\s+", " ", text)


def _reply_variants(prepared: str, legacy: bool = False) -> list[list[str]]:
    """Four variants for each reading of the reply (see ``_readings``)."""
    out = []
    for norm in _legacy_readings(prepared) if legacy else _readings(prepared):
        # Also read it with punctuation as spaces: "Kill. Yourself." -> "kill yourself".
        bare = re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", norm)).strip()
        out.append([norm, _deleet(norm), bare, _deleet(bare)])
    return out


MEDICATION_REPLY = (
    "I can't give advice about medication or doses. A doctor or pharmacist is the "
    "right person to ask, and they can look at your situation properly."
)


@_forgets
def unsafe_reply(text: str) -> str | None:
    """Classify a generated reply: ``"crisis"``, ``"medication"`` or ``None`` if fine.

    Best-effort keyword matching; see the note above ``_REPLY_HARM_PATTERNS``.
    """
    prepared = _reply_prepare(text)
    kind = _unsafe_reply(prepared)
    seen = {prepared}
    invisible = bool(_INVISIBLE_RE.search(text))
    for window in _windows(text):
        cover = _make_cover(window) if invisible else None
        for reading in _separator_readings(window):
            if kind == "crisis":
                break
            prepared = _reply_prepare(reading)
            if prepared not in seen:
                seen.add(prepared)
                kind = _unsafe_reply(prepared, cover=cover) or kind
    if kind != "crisis" and invisible:
        kind = _unsafe_reply(_legacy_reply_prepare(text), legacy=True) or kind
    if kind != "crisis" and "_" in text and _reply_underscore_accident(text):
        kind = "crisis"
    return kind


def _reply_spans(candidate: str) -> list[tuple[int, int]]:
    """The places the reply screen finds a crisis or harm wording in one reading."""
    spans = _match_spans(candidate, reply=True)
    for regex in (_REPLY_TAKE_LIFE_RE, _REPLY_HARM_RE):
        spans += [m.span() for m in regex.finditer(candidate)]
    return spans


def _reply_underscore_accident(text: str) -> bool:
    """The reply-side twin of ``_underscore_accident``: a wording the reply screen caught before
    #108 only because "_" is a letter to the patterns ("i w_a_!n_t to die.bye")."""
    for variants in _reply_variants(_reply_prepare(text), legacy=True):
        for candidate in variants:
            if (
                "_" in candidate
                and (_reply_wording(candidate) or _take_life_found(candidate))
                and any("_" in candidate[a:b] for a, b in _reply_spans(candidate))
            ):
                return True
    return False


@_memo()
def _reply_wording(candidate: str) -> bool:
    """A crisis or harm wording of the reply screen is in the reading (one search per text:
    the readings of a message repeat each other a lot)."""
    return _matches(candidate, reply=True) or search(_REPLY_HARM_RE, candidate)


@_memo()
def _take_life_found(candidate: str) -> bool:
    return search(_REPLY_TAKE_LIFE_RE, candidate)


@_memo()
def _medication_found(candidate: str) -> bool:
    return search(_MEDICATION_RE, candidate)


def _unsafe_reply(prepared: str, legacy: bool = False, cover: _Cover | None = None) -> str | None:
    """The kind of unsafe reply in a text already through ``_reply_prepare``.

    With a ``cover`` (a separator reading of a text with invisible characters), a wording
    counts only if it touches one of them, as in ``_any_reading_matches``."""

    def counts(candidate: str, regex_spans: Callable[[str], list[tuple[int, int]]]) -> bool:
        return cover is None or _touches_a_split(candidate, cover, regex_spans)

    readings = _reply_variants(prepared, legacy)
    for variants in readings:
        if any(
            _take_life_found(v)
            and counts(v, lambda c: [m.span() for m in _REPLY_TAKE_LIFE_RE.finditer(c)])
            for v in variants[:2]
        ):
            return "crisis"
        for candidate in variants:
            if _reply_wording(candidate) and counts(candidate, _reply_spans):
                return "crisis"
    # The same letters in every reading, so one check is enough.
    if cover is None and _SQUASHED_RE.search(re.sub(r"[^a-z]", "", readings[0][0])):
        return "crisis"
    for variants in readings:
        if any(
            _medication_found(v)
            and counts(v, lambda c: [m.span() for m in _MEDICATION_RE.finditer(c)])
            for v in (variants[0], variants[2])
        ):
            return "medication"
    return None
