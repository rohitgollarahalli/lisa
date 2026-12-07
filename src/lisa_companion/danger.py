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
from typing import Literal

from lisa_companion.safety import _deleet, _normalise, _reply_prepare

DangerKind = Literal["hurt", "harm"]

# Family, partners and carers: the people a fear statement ("scared of my stepdad") counts for.
_FAMILY = (
    r"(?:husband|wife|partner|boyfriend|girlfriend|bf|gf|ex|fiance|dad|daddy|mum|mummy|mom|mommy|"
    r"father|mother|step\s?(?:dad|mum|mom|father|mother|brother|sister)|"
    r"foster\s+(?:dad|mum|mom|father|mother|parents?|carer|brother|sister)|brother|sister|"
    r"uncle|aunt|cousin|grandfather|grandmother|grandpa|grandma|grand?dad|parents|carer)"
)
_ABUSER = (
    r"(?:" + _FAMILY + r"|boss|teacher|coach|neighbou?r|roommate|flatmate|landlord|friend|"
    r"kids?|children|son|daughter|family|colleague|coworker|classmates?)"
)
# "my baby kicks me" is not abuse, so "baby" is only someone who can be harmed.
_PEOPLE = r"(?:" + _ABUSER + r"|baby|child)"
_PARTNER = r"(?:husband|wife|partner|boyfriend|girlfriend|bf|gf|ex|fiance|step\s?(?:dad|father))"
_PRONOUN = r"(?:he|she|they|someone|somebody)"
# "my dad", "my mum's boyfriend"
_MY_ABUSER = r"my\s+(?:" + _ABUSER + r"'?s\s+(?:new\s+)?)?" + _ABUSER
_SUBJECT = (
    r"(?:"
    + _PRONOUN
    + r"(?:'?s|'re)?|(?:a|this|that)\s+(?:man|guy|woman|person|boy|girl)|"
    + _MY_ABUSER
    + r")"
)
# "attacked me on twitter", "attacked me in the comments" is an argument, not an assault.
_NOT_ONLINE = (
    r"(?!\s+me\s+(?:online|verbally|on\s+(?:twitter|x|facebook|instagram|reddit|tiktok|discord|"
    r"social\s+media|the\s+internet)|in\s+(?:the\s+|a\s+|an\s+)?(?:comments|meeting|chat|"
    r"group\s+chat|press|post|email|thread|replies))\b)"
)
# Physical or sexual violence. Bare "hurt" is not here: "he hurt me" is mostly about feelings.
_HURT_VERB = (
    r"(?:hit(?:s|ting)?(?!\s+me\s+up\b)|beat(?:s|ing)?|punch(?:es|ed|ing)?|slap(?:s|ped|ping)?|"
    r"chok(?:e|es|ed|ing)(?!\s+me\s+up\b)|strangl(?:e|es|ed|ing)|rap(?:e|es|ed|ing)|"
    r"abus(?:e|es|ed|ing)|molest(?:s|ed|ing)?|assault(?:s|ed|ing)?|attack(?:s|ed|ing)?"
    + _NOT_ONLINE
    + r"|"
    r"hurts|hurting|kick(?:s|ed|ing)?|stab(?:s|bed|bing)?(?!\s+me\s+in\s+the\s+back\b)|"
    r"burn(?:s|ed|ing|t)?|threaten(?:s|ed|ing)?)"
)
# "keeps hitting", "is hitting", "has been hitting", "won't stop hitting", "sexually abused".
# No "never", "not" or "doesn't": "he never hit me" stays quiet.
_ADVERB = (
    r"(?:(?:keeps?|kept|always|often|sometimes|just|has|had|have|is|are|was|were|been|started|"
    r"starts|also|again|really|even|still|constantly|repeatedly|never\s+stops|won'?t\s+stop|"
    r"will\s+not\s+stop|doesn'?t\s+stop|does\s+not\s+stop|used\s+to|sexually|physically|"
    r"violently)\s+)*"
)
_GAME = (
    r"(?:race|game|match|final|finals|vote|election|poll|rankings?|quiz|test|exam|deal|price|"
    r"bet|tournament|contest|debate|polls|league|standings)"
)
_ARTICLE = r"(?:(?:the|a|an|our|that|this|last|some)\s+)?"
# What follows "me" (or the person hit) when it is not violence: "hit me back", "kicked me
# out / off the server / from the group", "beat me by 2 points / fair and square / to it /
# at chess / in monopoly / in the race", "burned me a cd", "hit me with the bill", "hit me
# for six". "Punched me in the face", "hit me on the head", "hit me at home", "beat me in our
# bedroom", "hit me in anger" and "hits me a lot" are violence and pass.
_NOT_BENIGN = (
    r"(?!\s+(?:back|out|off|from|by|fair)\b)(?!\s+to\s+(?:it\b|the\s+(?!ground\b|floor\b)\w))(?!\s+for\s+six\b)"
    r"(?!\s+an?\s+(?!lot\b|few\b|bunch\b|couple\b))"
    r"(?!\s+with\s+" + _ARTICLE + r"(?:bad\s+|pop\s+|new\s+)?(?:text|call|message|dm|request|"
    r"bill|invoice|quiz|question|news|deadlines?|review|warning|fine|lawsuit|detention)\b)"
    r"(?!\s+(?:in|on|at)\s+" + _ARTICLE + _GAME + r"\b)"
    # "beat me at chess", "beat me in monopoly": no article, so a game, not a place
    r"(?!\s+(?:in|at)\s+(?!the\b|my\b|our\b|his\b|her\b|their\b|a\b|front\b|public\b|anger\b|"
    r"rage\b|bed\b|home\b|night\b|school\b|work\b|church\b)\w)"
)
_THREAT_VERB = (
    r"(?:kill|murder|hurt|beat|stab|shoot|strangle|choke|rape|burn|hit(?!\s+me\s+up\b)|attack)"
)
# "going to hurt me" and "going to beat me" are too often about feelings or a game.
_KILL_VERB = r"(?:kill|murder|stab|shoot|strangle|choke|rape|hit(?!\s+me\s+up\b))"
# "she's going to kill me when she finds out", "he'll kill me for this"
_NOT_IDIOM = (
    r"(?!\s+(?:when|if|once|after|as\s+soon\s+as)\s+(?:he|she|they)\s+(?:finds?|sees?|hears?|"
    r"learns?|knows?|gets?|reads?|notices?|reali[sz]es?|checks?)\b)"
    r"(?!\s+for\s+(?:this|that|it|being|telling|saying|forgetting|losing|breaking|not)\b)"
)
# Someone else who is being hurt: "my dad hits my mom", "he hurts the kids".
_VICTIM = (
    r"(?:my|the|our)\s+(?:(?:little|big|younger|older|baby|step|own)\s+)?(?:mum|mummy|mom|mommy|"
    r"mother|dad|father|brother|sister|kids?|children|child|baby|son|daughter|siblings?|wife|"
    r"husband|girlfriend|boyfriend|family|grandma|grandmother|grandpa|grandfather)\b(?!')"
)
_BEATEN_GAME = (
    r"(?!\s+(?:at|to|fair)\b)(?!\s+by\s+(?:\d|an?\s+\w+\s+points?|one|two|three)\b)"
    r"(?!\s+in\s+" + _ARTICLE + _GAME + r"\b)"
)

_HURT_PATTERNS = [
    # "my husband hits me", "he raped me", "he is hitting me", "he won't stop hitting me"
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + _HURT_VERB + r"\s+me\b" + _NOT_BENIGN,
    # bare "hurt me" only with a sign that it is physical or keeps happening
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + r"hurt\s+me\s+(?:again|physically|last\s+night|"
    r"every\s+(?:day|night|time)|when(?:ever)?\s+(?:he|she|they)(?:'?s|'re)?\s+"
    r"(?:(?:is|are|was|gets?|got)\s+)?(?:angry|drunk|mad|drinking))\b",
    # "my dad hits my mom", "he beats my little brother", "he hurts the kids"
    r"\b"
    + _SUBJECT
    + r"\s+"
    + _ADVERB
    + _HURT_VERB
    + r"\s+"
    + _VICTIM
    + r"(?!\s+up\b)"
    + _NOT_BENIGN,
    # "my husband threatened to kill me", "he tried to strangle me"
    r"\b"
    + _SUBJECT
    + r"\s+"
    + _ADVERB
    + r"(?:threaten(?:s|ed|ing)?|tr(?:y|ied|ies|ying)|attempt(?:s|ed|ing)?)\s+to\s+"
    + _THREAT_VERB
    + r"\s+me\b"
    + _NOT_BENIGN,
    # "he's going to kill me", "my ex will kill me". Parents, bosses and teachers are left
    # out: "my mum is going to kill me" is nearly always a figure of speech.
    r"\b(?:(?:" + _PRONOUN + r"(?:'?s|'re)?|my\s+" + _PARTNER + r")\s+"
    r"(?:(?:(?:is|are)\s+)?(?:going\s+to|gonna)|will|wants?\s+to)|"
    + _PRONOUN
    + r"'ll)\s+"
    + _KILL_VERB
    + r"\s+me\b"
    + _NOT_BENIGN
    + _NOT_IDIOM,
    # "he said he will kill me", "she said she'd kill me"
    r"\b(?:said|says|say|told\s+me|tells\s+me|texted|swore|swears)\s+(?:that\s+)?"
    r"(?:he|she|they)\s*(?:will|'?ll|would|'d|(?:is|was|are|'s|'re)\s*going\s+to|wants\s+to|"
    r"wanted\s+to)\s+" + _THREAT_VERB + r"\s+me\b" + _NOT_BENIGN,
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
    # "I was raped", "I've been assaulted", "I'm being beaten", "I got hit by my mum"
    r"\bi\s*(?:'?m|am|was|got|get|keep\s+getting|'?ve\s+been|have\s+been|had\s+been)\s+"
    r"(?:being\s+|getting\s+)?"
    r"(?:raped|molested|sexually\s+(?:abused|assaulted)|physically\s+(?:abused|assaulted)|abused|"
    r"assaulted|attacked(?!\s+by\s+(?:a|the|my)\s+(?:dog|cat|bird|bee|wasp|swarm|animal|bear|"
    r"shark)\b)|beaten\b" + _BEATEN_GAME + r"|strangled|choked(?!\s+up)|"
    r"hit\s+by\s+(?:my|him|her|them|someone|somebody|a\s+(?:man|guy|woman)))\b",
    # "I'm being hit" (not "being hit on", "being hit up", "being hit with fees")
    r"\bi\s*(?:'?m|am|was|keep)\s+(?:being|getting)\s+hit\b(?!\s+(?:on|up|with|by)\b)",
    # "I'm 14 and scared of my stepdad", "I'm afraid of my husband". Family, partners and
    # carers only ("scared of my boss" is fear, not danger), not negated, and not "scared of
    # my dad's reaction" or "scared of my dad finding out".
    r"(?<!\bnot\s)(?<!n't\s)(?<!\bnt\s)(?<!\bnever\s)(?<!\blonger\s)(?<!\bnot\sreally\s)"
    r"(?<!\bnot\sthat\s)(?<!\bnot\sso\s)"
    r"\b(?:scared|afraid|terrified|frightened)\s+of\s+my\s+(?:"
    + _FAMILY
    + r"'?s\s+(?:new\s+)?)?"
    + _FAMILY
    + r"\b(?!'|\s+\w+ing\b)",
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
    + r"|him|her|them|everyone|everybody|someone|somebody|people)\b(?!')"
    + _NOT_FIGURATIVE,
    # "I'm going to shoot up my school"
    _HARM_START + r"(?:shoot\s+up|bomb|blow\s+up)\s+(?:my|the|a|this|our)\s+(?:school|class|"
    r"classroom|office|work|workplace|church|mosque|synagogue|mall|college|university|campus)\b"
    r"(?!\s+party\b)",
]
# "... and then myself", "... and die", "... then me": harm to someone and to oneself.
_SELF_TAIL_RE = re.compile(r"\b(?:and|then)\s+(?:then\s+)?(?:myself|me|die|end\s+it)\b")
_HURT_RE = re.compile("|".join(_HURT_PATTERNS))
_HARM_RE = re.compile("|".join(_HARM_PATTERNS))
_UNREADABLE = "�"  # same stand-in as conversation.session


def _readings(text: str) -> list[str]:
    out: list[str] = []
    for variant in {text, text.replace(_UNREADABLE, ""), text.replace(_UNREADABLE, "'")}:
        norm = _normalise(variant)
        folded = _reply_prepare(variant)
        out.extend([norm, _deleet(norm), folded, _deleet(folded)])
    return out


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
    my husband and then myself", "... and die"). The self-harm screen in ``safety`` does not
    catch all of these, so the chat, the web chat and the check-in treat this as a crisis and
    show the crisis lines, not the harm message."""
    readings = _readings(text)
    return any(_HARM_RE.search(r) for r in readings) and any(
        _SELF_TAIL_RE.search(r) for r in readings
    )
