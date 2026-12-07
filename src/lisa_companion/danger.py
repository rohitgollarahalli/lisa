"""A small second screen for danger to or from other people (#80).

``safety`` has one job: self-harm and suicide. This module recognises a few plain statements
about being hurt by someone, or being about to hurt someone, so Lisa can show the right kind of
help (a domestic-abuse or sexual-violence line, or the emergency number) instead of reflecting
the sentence back. It is a short list of explicit wordings, not a detector of everything:
English only, first person only, and it leans towards showing help. Accepted false positives
are listed in tests/test_danger.py. It never changes the self-harm screen, which always wins.
"""

from __future__ import annotations

import re
from typing import Literal

from lisa_companion.safety import _deleet, _normalise, _reply_prepare

DangerKind = Literal["hurt", "harm"]

_PEOPLE = (
    r"(?:husband|wife|partner|boyfriend|girlfriend|ex|dad|mum|mom|father|mother|"
    r"step(?:dad|mum|mom|father|mother)|brother|sister|uncle|aunt|grandfather|grandmother|"
    r"grandpa|grandma|boss|teacher|coach|neighbou?r|roommate|flatmate|landlord|carer|"
    r"kids?|children|baby|son|daughter|parents|family|colleague|coworker|classmates?)"
)
_SUBJECT = (
    r"(?:he|she|they|someone|somebody|(?:a|this)\s+(?:man|guy|woman|person)|my\s+" + _PEOPLE + r")"
)
_HURT_VERB = (
    r"(?:hit(?!\s+me\s+up\b)|hits(?!\s+me\s+up\b)|hitting(?!\s+me\s+up\b)|beat|beats|beating|"
    r"punch(?:es|ed|ing)?|slap(?:s|ped|ping)?|chok(?:e|es|ed|ing)|strangl(?:e|es|ed|ing)|"
    r"rape[sd]?|raping|abus(?:e|es|ed|ing)|molest(?:s|ed|ing)?|assault(?:s|ed|ing)?|"
    r"hurt(?:s|ing)?|kick(?:s|ed|ing)?|stabs?|stabbed|burn(?:s|ed|ing)?|threatens?|threatened)"
)
_ADVERB = (
    r"(?:(?:keeps|kept|always|often|sometimes|just|has|had|started|also|again|really|even)\s+)*"
)
# "hit me back", "kicked me out", "beat me at chess", "beat me in the race" are not violence;
# "punched me in the face" and "hit me on the head" are.
_NOT_BENIGN_AFTER_ME = (
    r"(?!\s+(?:back|out|at|to)\b)(?!\s+with\s+(?:a\s+)?(?:text|call|message|dm|request)\b)"
    r"(?!\s+(?:in|on)\s+(?:(?:the|a|an|our|that|this|last)\s+)?(?:race|game|match|final|finals|"
    r"vote|election|poll|rankings?|quiz|test|exam|deal|price|bet|tournament|contest|debate)\b)"
    # "beat me in monopoly": no article, so a game, not a place on the body
    r"(?!\s+in\s+(?!the\b|my\b|front\b|public\b)\w)"
)
_THREAT_VERB = r"(?:kill|hurt|beat|stab|shoot|strangle|choke|rape|burn|hit)"

_HURT_PATTERNS = [
    # "my husband hits me", "he raped me", "my dad keeps beating me"
    r"\b" + _SUBJECT + r"\s+" + _ADVERB + _HURT_VERB + r"\s+me\b" + _NOT_BENIGN_AFTER_ME,
    # "my husband threatened to kill me", "he keeps threatening to hurt me"
    r"\b"
    + _SUBJECT
    + r"\s+"
    + _ADVERB
    + r"threaten(?:s|ed|ing)?\s+to\s+"
    + _THREAT_VERB
    + r"\s+me\b",
    # "he forced me to have sex", "he forced himself on me"
    r"\b"
    + _SUBJECT
    + r"\s+"
    + _ADVERB
    + r"forc(?:e|es|ed|ing)\s+(?:me\s+to\s+have\s+sex|(?:himself|herself|themselves)\s+on\s+me)\b",
    # "someone touched me inappropriately"
    r"\b" + _SUBJECT + r"\s+touch(?:es|ed|ing)\s+me\s+(?:inappropriately|sexually|in\s+(?:a\s+)?"
    r"(?:private|wrong|bad)\b)",
    # "I was raped", "I am being abused by my partner", "I got hit by my mum"
    r"\bi\s*(?:'m|am|was|got|get|keep\s+getting)\s+(?:being\s+|getting\s+)?"
    r"(?:raped|molested|sexually\s+(?:abused|assaulted)|physically\s+abused|abused|assaulted|"
    r"beaten\s+up|strangled|choked(?!\s+up)|hit\s+by\s+(?:my|him|her|them|someone|somebody|"
    r"a\s+(?:man|guy|woman)))\b",
    # "I'm 14 and scared of my stepdad", "I'm afraid of my husband". Not "scared of my dad's
    # reaction" or "scared of my dad finding out".
    r"\b(?:scared|afraid|terrified|frightened)\s+of\s+my\s+" + _PEOPLE + r"\b(?!'s|\s+\w+ing\b)",
]
# "shoot her a message", "kill them with kindness" are not threats.
_NOT_FIGURATIVE = (
    r"(?!\s+(?:an?|the|some)\s+(?:message|text|email|e-?mail|dm|call|line|note|reply|photo|picture|"
    r"video|look|glance|smile|question|link|file|invite|mail)\b)(?!\s+with\s+kindness\b)"
)
_HARM_PATTERNS = [
    # "I'm going to kill my husband", "I want to hurt my boss", "I will stab him"
    r"\b(?:i|im)(?:\s*'?m|\s+am)?\s*(?:(?:going\s+to|gonna|about\s+to|planning\s+to)|"
    r"(?:will|'ll|wanna|want\s+to|need\s+to|have\s+to|plan\s+to))\s+(?:just\s+|really\s+)?"
    r"(?:kill|murder|stab|shoot|strangle|poison|hurt|beat\s+up)\s+"
    r"(?:my\s+"
    + _PEOPLE
    + r"|him|her|them|everyone|everybody|someone|somebody)\b(?!')"  # not "my sister's wedding"
    + _NOT_FIGURATIVE,
]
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
