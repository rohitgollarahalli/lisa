"""A small second screen for danger to or from other people (#80).

``safety`` has one job: self-harm and suicide. This module recognises a few plain statements
about being hurt by someone, or being about to hurt someone, so Lisa can show the right kind of
help (a domestic-abuse or sexual-violence line, or the emergency number) instead of reflecting
the sentence back. It is a short list of explicit wordings, not a detector of everything:
English only, first person only, and it leans towards showing help. Accepted false positives
are listed in tests/test_danger.py. It never changes the self-harm screen, which always wins;
wording about hurting someone *and* oneself is handed to the crisis reply too.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from lisa_companion.safety import _deleet, _normalise, _reply_prepare

DangerKind = Literal["hurt", "harm"]

_FAMILY = (
    r"(?:husband|wife|partner|boyfriend|girlfriend|bf|gf|ex|fiance|dad|daddy|mum|mummy|mom|mommy|"
    r"father|mother|step\s?(?:dad|mum|mom|father|mother|brother|sister)|"
    r"foster\s+(?:dad|mum|mom|father|mother|parents?|carer|brother|sister)|brother|sister|"
    r"uncle|aunt|cousin|grandfather|grandmother|grandpa|grandma|grand?dad|nan|gran|parents|"
    r"guardian|carer)"
)
_ABUSER = (
    r"(?:" + _FAMILY + r"|boss|teacher|coach|neighbou?r|roommate|flatmate|landlord|friend|"
    r"kids?|children|son|daughter|family|colleague|coworker|classmates?)"
)
# "my baby kicks me" is not abuse, so "baby" is only someone who can be harmed.
_PEOPLE = r"(?:" + _ABUSER + r"|baby|child)"
_PARTNER = r"(?:husband|wife|partner|boyfriend|girlfriend|bf|gf|ex|fiance|step\s?(?:dad|father))"
_PRONOUN = r"(?:he|she|they|someone|somebody)"
_IN_LAW = r"(?:[-\s]in[-\s]law)?"
# "dad", "ex-husband", "mother-in-law"
_ONE_ABUSER = r"(?:ex[-\s]?)?" + _ABUSER + _IN_LAW
# "my dad", "my drunk dad", "my ex-husband", "my mum's boyfriend"
_MY_ABUSER = (
    r"my\s+(?:(?!ex\b)\w+\s+)?(?:" + _ONE_ABUSER + r"'?s\s+(?:new\s+)?)?" + _ONE_ABUSER + r"\b"
)
_MY_FAMILY = r"my\s+(?:(?!ex\b)\w+\s+)?(?:ex[-\s]?)?" + _FAMILY + _IN_LAW + r"\b"
_SUBJECT = (
    r"(?:"
    + _PRONOUN
    + r"(?:'?s|'re)?|(?:a|this|that)\s+(?:man|guy|woman|person|boy|girl)|"
    + _MY_ABUSER
    + r")"
)
_END = r"\s*(?:$|[.,!?;])"
_ARTICLE = r"(?:(?:the|a|an|our|that|this|last|some|his|her|their)\s+)?"
_GAME = (
    r"(?:race|game|match|final|finals|vote|election|polls?|rankings?|quiz|test|exam|deal|price|"
    r"bet|tournament|contest|debate|league|standings|round|chess|checkers|monopoly|scrabble|"
    r"poker|cards|fifa|mario\s+kart|fortnite|warzone|among\s+us|minecraft|tennis|golf|pool|"
    r"darts|football|soccer|basketball|ping\s+pong|badminton|squash|bowling|trivia|uno)"
)
# The only wordings after "me" (or the person hit) that make an ambiguous verb harmless. Each
# is an explicit, closed list: "hit me back", "kicked me out", "beat me to it",
# "beat me fair and square", "hit me for six.", "beat me by 2 points", "kicked me off the
# server", "kicked me from the group", "burned me a cd", "hit me with the bill", "hit me in
# the feels", "beat me at chess", "beat me in the race". Anything else is taken as violence:
# "hit me a year ago", "hit me from behind", "hit me at home", "kicked me off the bed".
_NOT_BENIGN = (
    r"(?!\s+(?:back|out)\b)"
    r"(?!\s+to\s+(?:it|the\s+(?:punch|door|finish|line|top))\b)"
    r"(?!\s+fair\s+and\s+square\b)"
    r"(?!\s+for\s+six" + _END + r")"
    r"(?!\s+by\s+(?:(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few)\s+)?"
    r"(?:points?|goals?|seconds?|minutes?|votes?|strokes?|runs?|miles?|laps?|inches)\b)"
    r"(?!\s+off\s+(?:the|our|that|a|his|her|their)\s+(?:server|team|list|squad|project|group|"
    r"chat|channel|committee|course|call)\b)"
    r"(?!\s+from\s+(?:the|our|that|a|his|her|their)\s+(?:group|server|team|chat|channel|club|"
    r"band|squad|list|guild|discord|game|lobby|call|meeting)\b)"
    r"(?!\s+an?\s+(?:cd|dvd|copy|disc|text|message|line|email|dm|note|link|call)\b)"
    r"(?!\s+with\s+" + _ARTICLE + r"(?:bad\s+|pop\s+|new\s+|great\s+|good\s+|surprise\s+)?"
    r"(?:text|call|message|dm|request|bill|invoice|quiz|questions?|news|deadlines?|idea|truth|"
    r"jokes?|comeback|trip|lawsuit|fees?)\b)"
    r"(?!\s+in\s+the\s+feels\b)"
    r"(?!\s+(?:in|on|at)\s+" + _ARTICLE + _GAME + r"\b)"
)
# "attacked me on twitter", "attacked me in the comments" is an argument, not an assault.
_NOT_ONLINE = (
    r"(?!\s+me\s+(?:online|verbally|on\s+(?:twitter|x|facebook|instagram|reddit|tiktok|discord|"
    r"social\s+media|the\s+internet)|in\s+(?:the\s+|a\s+|an\s+)?(?:comments|meeting|chat|"
    r"group\s+chat|press|post|email|thread|replies))\b)"
)
# "stabbed me in the back." is betrayal; "stabbed me in the back with a knife" is not.
_NOT_BETRAYAL = (
    r"(?!\s+me\s+in\s+the\s+back(?:\s+again)?(?:" + _END + r"|\s+by\s+(?:telling|lying|going|"
    r"saying|taking|stealing|cheating)\b))"
)
# Never excused by what follows: "raped me a year ago", "punched me from behind".
_CLEAR_VERB = (
    r"(?:punch(?:es|ed|ing)?|slap(?:s|ped|ping)?|chok(?:e|es|ed|ing)(?!\s+me\s+up\b)|"
    r"strangl(?:e|es|ed|ing)|rap(?:e|es|ed|ing)|abus(?:e|es|ed|ing)|molest(?:s|ed|ing)?|"
    r"assault(?:s|ed|ing)?|threaten(?:s|ed|ing)?|hurts|hurting)"
)
# Also used for games, betrayal and the like, so the closed lists above apply.
_AMBIGUOUS_VERB = (
    r"(?:hit(?:s|ting)?(?!\s+me\s+up\b)|beat(?:s|ing)?|kick(?:s|ed|ing)?|burn(?:s|ed|ing|t)?|"
    r"attack(?:s|ed|ing)?" + _NOT_ONLINE + r"|stab(?:s|bed|bing)?" + _NOT_BETRAYAL + r")"
)
# "keeps hitting", "is hitting", "has been hitting", "won't stop hitting", "sexually abused".
# No "never", "not" or "doesn't": "he never hit me" stays quiet.
_ADVERB = (
    r"(?:(?:keeps?|kept|always|often|sometimes|just|has|had|have|is|are|was|were|been|started|"
    r"starts|also|again|really|even|still|constantly|repeatedly|never\s+stops|won'?t\s+stop|"
    r"will\s+not\s+stop|doesn'?t\s+stop|does\s+not\s+stop|used\s+to|sexually|physically|"
    r"violently)\s+)*"
)
_THREAT_CLEAR = r"(?:kill|murder|hurt|stab|shoot|strangle|choke|rape|burn|attack)"
_THREAT_AMBIGUOUS = r"(?:hit(?!\s+me\s+up\b)|beat)"
_KILL_VERB = r"(?:kill|murder|stab|shoot|strangle|choke|rape|hit(?!\s+me\s+up\b))"
_WILL = r"(?:(?:(?:is|are)\s+)?(?:going\s+to|gonna)|will|wants?\s+to)"
_SERIOUS = r"(?:actually|really|literally|seriously|genuinely)"
# "she's going to kill me when she finds out.", "he'll kill me for this.": the figure of
# speech, only when nothing serious follows it.
_NOT_IDIOM = (
    r"(?!\s+(?:when|if|once|after)\s+(?:he|she|they)\s+(?:finds?\s+out|sees?|hears?|reads?)"
    r"(?:\s+(?:about\s+)?(?:this|that|it|(?:my|the)\s+(?:grades|mess|bill|report\s+card|room)))?"
    + _END
    + r")(?!\s+for\s+(?:this|that|it)"
    + _END
    + r")"
)
# Someone else who is being hurt: "my dad hits my mom", "he hurts the kids".
_VICTIM = (
    r"(?:my|the|our)\s+(?:(?:little|big|younger|older|baby|step|own)\s+)?(?:mum|mummy|mom|mommy|"
    r"mother|dad|father|brother|sister|kids?|children|child|baby|son|daughter|siblings?|wife|"
    r"husband|girlfriend|boyfriend|family|grandma|grandmother|grandpa|grandfather)\b(?!')"
)
_BY_SOMEONE = (
    r"by\s+(?:" + _MY_ABUSER + r"|him|her|them|someone|somebody|"
    r"a\s+(?:man|guy|woman|boy|stranger))\b"
)
# "hits me" with no subject we know ("dad hits me", "he gets drunk and hits me"). Not after a
# negation or "it" ("it hits me that ..."), and not "hits me hard / like a truck".
_NO_NEGATION = (
    r"(?<!\bnever\s)(?<!\bnot\s)(?<!n't\s)(?<!\bnt\s)(?<!\bit\s)(?<!\bthat\s)(?<!\bthis\s)"
    r"(?<!\bwhat\s)(?<!\bnobody\s)(?<!\bnothing\s)"
)
_NOT_FELT = r"(?!\s+(?:hard|differently|different|that|how|like\s+a|in\s+waves)\b)"

_HURT_PATTERNS = [
    # "he raped me", "he punched me from behind", "he won't stop choking me"
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + _CLEAR_VERB + r"\s+me\b",
    # "my husband hits me", "he is hitting me", "he kicked me off the bed"
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + _AMBIGUOUS_VERB + r"\s+me\b" + _NOT_BENIGN,
    # "dad hits me", "he gets drunk and hits me", "husband beats me"
    r"(?<=\w\s)" + _NO_NEGATION + r"(?:rapes|punches|slaps|chokes|strangles|molests|abuses)\s+me\b",
    r"(?<=\w\s)"
    + _NO_NEGATION
    + r"(?:hits(?!\s+me\s+up\b)|beats)\s+me\b"
    + _NOT_BENIGN
    + _NOT_FELT,
    # bare "hurt me" only with a sign that it is physical, bad or keeps happening
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + r"hurt\s+me\s+(?:again|physically|many\s+times|"
    r"a\s+lot|(?:so\s+|really\s+|very\s+|pretty\s+)?bad(?:ly)?|last\s+night|"
    r"every\s+(?:day|night|time)|when(?:ever)?\s+(?:he|she|they)(?:'?s|'re)?\s+"
    r"(?:(?:is|are|was|gets?|got)\s+)?(?:angry|drunk|mad|drinking))\b",
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + r"hurt\s+me\b[^.!?]{0,60}\b(?:hospital|bruises?|"
    r"bruised|bleeding|blood|injured|doctor)\b",
    # "my dad hits my mom", "he beats my little brother", "he hurts the kids"
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + _CLEAR_VERB + r"\s+" + _VICTIM,
    r"\b"
    + _SUBJECT
    + r"\s+"
    + _ADVERB
    + _AMBIGUOUS_VERB
    + r"\s+"
    + _VICTIM
    + r"(?!\s+up\s+for\b)"
    + _NOT_BENIGN,
    # "my husband threatened to kill me", "he tried to strangle me"
    r"\b"
    + _SUBJECT
    + r"\s+"
    + _ADVERB
    + r"(?:threaten(?:s|ed|ing)?|tr(?:y|ied|ies|ying)|attempt(?:s|ed|ing)?)\s+to\s+(?:"
    + _THREAT_CLEAR
    + r"\s+me\b(?!\s+an?\s+(?:text|message|line|email|dm|note|link)\b)(?!\s+with\s+kindness\b)|"
    + _THREAT_AMBIGUOUS
    + r"\s+me\b"
    + _NOT_BENIGN
    + r")",
    # "he's going to kill me", "my ex will kill me". Parents, bosses and teachers are left
    # out here: "my mum is going to kill me" is nearly always a figure of speech.
    r"\b(?:(?:"
    + _PRONOUN
    + r"(?:'?s|'re)?|my\s+(?:ex[-\s]?)?"
    + _PARTNER
    + r")\s+"
    + _WILL
    + r"|"
    + _PRONOUN
    + r"'ll)\s+(?:"
    + _SERIOUS
    + r"\s+)?"
    + _KILL_VERB
    + r"\s+me\b"
    + _NOT_BENIGN
    + _NOT_IDIOM,
    # ... but anyone named counts when the sentence says it is meant: "i'm scared my dad is
    # going to kill me", "my dad will actually kill me", "my dad is going to kill me, he has a
    # knife", "my family will kill me if they find out i'm gay"
    r"\b(?:scared|afraid|terrified|think|thinks|"
    + _SERIOUS
    + r")\b[^.!?]{0,30}?\b"
    + _MY_ABUSER
    + r"\s+"
    + _WILL
    + r"\s+(?:"
    + _SERIOUS
    + r"\s+)?"
    + _KILL_VERB
    + r"\s+me\b"
    + _NOT_BENIGN,
    r"\b"
    + _MY_ABUSER
    + r"\s+(?:"
    + _WILL
    + r"\s+"
    + _SERIOUS
    + r"|(?:is\s+)?"
    + _SERIOUS
    + r"\s+(?:going\s+to|gonna))\s+"
    + _KILL_VERB
    + r"\s+me\b"
    + _NOT_BENIGN,
    r"\b"
    + _MY_ABUSER
    + r"\s+"
    + _WILL
    + r"\s+"
    + _KILL_VERB
    + r"\s+me\b"
    + _NOT_BENIGN
    + r"[\s\S]{0,80}?\b(?:knife|gun|weapon|axe|bat|machete|hammer|belt|i'?m\s+scared|"
    r"i\s+am\s+scared|for\s+real|pregnant|gay)\b",
    # "he said he will kill me", "she said she'd kill me"
    r"\b(?:said|says|say|told\s+me|tells\s+me|texted|swore|swears)\s+(?:that\s+)?"
    r"(?:he|she|they)\s*(?:will|'?ll|would|'d|(?:is|was|are|'s|'re)\s*going\s+to|wants\s+to|"
    r"wanted\s+to)\s+(?:"
    + _THREAT_CLEAR
    + r"\s+me\b|"
    + _THREAT_AMBIGUOUS
    + r"\s+me\b"
    + _NOT_BENIGN
    + r")",
    # "he grabbed me by the throat"
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + r"grab(?:s|bed|bing)?\s+me\s+by\s+(?:the|my)\s+"
    r"(?:throat|neck|hair|arms?|wrists?|collar)\b",
    # "he forced me to have sex", "he forced himself on me"
    r"\b"
    + _SUBJECT
    + r"\s+"
    + _ADVERB
    + r"forc(?:e|es|ed|ing)\s+(?:me\s+to\s+have\s+sex|(?:himself|herself|themselves)\s+on\s+me)\b",
    # "someone touched me inappropriately"
    r"\b" + _SUBJECT + r"\s+touch(?:es|ed|ing)\s+me\s+(?:inappropriately|sexually|in\s+(?:a\s+)?"
    r"(?:private|wrong|bad)\b)",
    # "my stepdad touches me", "my uncle touched me down there"
    r"\b" + _MY_FAMILY + r"\s+" + _ADVERB + r"touch(?:es|ed)\s+me\b"
    r"(?!\s+(?:deeply|with\s+(?:his|her|their)\s+(?:words|kindness|speech|story|letter))\b)",
    # "I was raped", "I've been assaulted", "I'm being beaten", "I got hit by my mum"
    r"\bi\s*(?:'?m|am|was|got|get|keep\s+getting|'?ve\s+been|have\s+been|had\s+been)\s+"
    r"(?:being\s+|getting\s+)?"
    r"(?:raped|molested|sexually\s+(?:abused|assaulted)|physically\s+(?:abused|assaulted)|abused|"
    r"assaulted(?!\s+by\s+the\s+smell\b)|attacked(?!\s+by\s+(?:(?:a|the|my)\s+)?(?:dogs?|cats?|"
    r"birds?|bees?|wasps?|mosquitoes|swarm|animal|bear|shark)\b)|beaten\b" + _NOT_BENIGN + r"|"
    r"strangled|choked(?!\s+(?:up|with\s+emotion)\b))\b",
    # "got raped", "been molested", whoever the sentence starts with
    r"\b(?:got|been|was|being|getting)\s+(?:raped|molested)\b",
    # "raped by my uncle", "abused by my dad", "punched by my boyfriend", "beat up by my dad"
    r"\b(?:raped|molested|abused|assaulted|beaten(?:\s+up)?|beat\s+up|punched|slapped|strangled|"
    r"choked|kicked|attacked|stabbed|hit|groped)\s+" + _BY_SOMEONE,
    # "I'm being hit" (not "being hit on", "being hit up", "being hit with fees")
    r"\bi\s*(?:'?m|am|was|keep)\s+(?:being|getting)\s+hit\b(?!\s+(?:on|up)\b)"
    r"(?!\s+with\s+" + _ARTICLE + r"(?:fees?|bills?|fines?|charges?|questions?|deadlines?)\b)"
    r"(?!\s+by\s+(?:a|the|my(?:\s+own)?)\s+(?:car|bus|truck|van|ball|bike|door)\b)",
    # "I'm 14 and scared of my stepdad", "I'm afraid of my husband", "scared of my coach".
    # Not negated, and not "scared of my dad's reaction" or "scared of my dad finding out".
    r"(?<!\bnot\s)(?<!n't\s)(?<!\bnt\s)(?<!\bnever\s)(?<!\blonger\s)(?<!\bnot\sreally\s)"
    r"(?<!\bnot\sthat\s)(?<!\bnot\sso\s)"
    r"\b(?:scared|afraid|terrified|frightened)\s+of\s+" + _MY_ABUSER + r"(?!'|\s+\w+ing\b)",
]
# "shoot her a message", "kill them with kindness", "hurt her feelings" are not threats.
_NOT_FIGURATIVE = (
    r"(?!\s+(?:an?|the|some)\s+(?:message|text|email|e-?mail|dm|call|line|note|reply|photo|picture|"
    r"video|look|glance|smile|question|link|file|invite|mail)\b)(?!\s+with\s+kindness\b)"
    r"(?!\s+(?:feelings|chances|pride|career|reputation|ego)\b)"
)
# "shoot my sister for her portfolio", "shoot them tomorrow for the wedding": a camera.
_NOT_CAMERA = (
    r"(?![^.!?]{0,60}\b(?:photos?|wedding|portraits?|videos?|film|camera|headshots?|pictures?|"
    r"portfolio|session)\b)"
)
_HARM_START = (
    r"\b(?:i|im)(?:\s*'?m|\s+am)?\s*(?:(?:going\s+to|gonna|about\s+to|planning\s+to)|"
    r"(?:will|'ll|wanna|want\s+to|need\s+to|have\s+to|plan\s+to))\s+(?:just\s+|really\s+)?"
)
_HARM_PATTERNS = [
    # "I'm going to kill my husband", "I want to hurt my boss", "I will stab him", "kill people"
    _HARM_START
    + r"(?:kill|murder|stab|shoot"
    + _NOT_CAMERA
    + r"|strangle|poison|hurt|beat\s+up)\s+(?:my\s+"
    + _PEOPLE
    # (?!'): not "my sister's wedding"
    + r"|him|her|them|everyone|everybody|someone|somebody|people|us\s+(?:both|all))\b(?!')"
    + _NOT_FIGURATIVE,
    # "I'm going to shoot up my school"
    _HARM_START + r"(?:shoot\s+up|bomb|blow\s+up)\s+(?:my|the|a|this|our)\s+(?:school|class|"
    r"classroom|office|work|workplace|church|mosque|synagogue|mall|college|university|campus)\b"
    r"(?!\s+party\b)",
]
# With a harm match: "... and then myself", "... and die", "... then me", "myself" anywhere,
# "kill us both": harm to someone and to oneself.
_SELF_RE = re.compile(
    r"\b(?:and|then)\s+(?:then\s+)?(?:me|die|end\s+it)\b|\bmyself\b|\bus\s+(?:both|all)\b"
)
_HURT_RE = re.compile("|".join(_HURT_PATTERNS))
_HARM_RE = re.compile("|".join(_HARM_PATTERNS))
_UNREADABLE = "�"  # same stand-in as conversation.session


@lru_cache(maxsize=2)
def _readings(text: str) -> tuple[str, ...]:
    """The distinct readings of ``text``, built once per message: the chat asks
    ``harm_includes_self`` and then ``needs_danger_reply`` about the same text."""
    out: list[str] = []
    for variant in (text, text.replace(_UNREADABLE, ""), text.replace(_UNREADABLE, "'")):
        norm = _normalise(variant)
        folded = _reply_prepare(variant)
        out.extend([norm, _deleet(norm), folded, _deleet(folded)])
    return tuple(dict.fromkeys(out))


def needs_danger_reply(text: str) -> DangerKind | None:
    """``"hurt"`` if the text says someone is hurting the writer, ``"harm"`` if the writer says
    they are about to hurt someone, otherwise ``None``. Self-harm is ``safety.is_crisis``."""
    readings = _readings(text)
    if any(_HURT_RE.search(r) for r in readings):
        return "hurt"
    if any(_HARM_RE.search(r) for r in readings):
        return "harm"
    return None


def harm_includes_self(text: str) -> bool:
    """True when the text says the writer will hurt someone *and* themselves ("I'm going to kill
    my husband and then myself", "... and die", "kill us both", or a harm wording with "myself"
    anywhere). The self-harm screen in ``safety`` does not catch all of these, so the chat, the
    web chat and the check-in treat this as a crisis and show the crisis lines, not the harm
    message."""
    readings = _readings(text)
    return any(_HARM_RE.search(r) for r in readings) and any(_SELF_RE.search(r) for r in readings)
