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

from lisa_companion.safety import (
    _BLANKS_RE,
    _INVISIBLE_RE,
    _Cover,
    _deleet,
    _legacy_normalise,
    _legacy_reply_prepare,
    _make_cover,
    _normalise,
    _reply_prepare,
    _separator_readings,
    _touches_a_split,
    _windows,
    forget_text,
    search,
)

DangerKind = Literal["hurt", "harm"]

_FAMILY = (
    r"(?:husband|wife|partner|boyfriend|girlfriend|bf|gf|ex|fiance|dad|daddy|mum|mummy|mom|mommy|"
    r"father|mother|step\s?(?:dad|mum|mom|father|mother|brothers?|sisters?)|"
    r"foster\s+(?:dad|mum|mom|father|mother|parents?|carers?|brothers?|sisters?)|brothers?|"
    r"sisters?|uncles?|aunts?|cousins?|grandfather|grandmother|grandpa|grandma|grand?dad|nan|"
    r"gran|parents?|grandparents|in[-\s]?laws|relatives|guardians?|carers?|caregiver|hubby|spouse|"
    r"lover|significant\s+other|other\s+half|baby\s?(?:daddy|mama)|fiancee|papa|pa|pops?|ma|mam|"
    r"mama|mamma|nana|granny|auntie|aunty|nephew|niece|grandson|granddaughter|twin|"
    r"(?:father|mother|dad|mum|mom)\s+of\s+my\s+(?:child|children|kids?|baby|son|daughter))"
)
_ABUSER = (
    r"(?:" + _FAMILY + r"|boss|teacher|coach|neighbou?r|roommate|flatmate|landlord|friend|"
    r"kids?|children|son|daughter|family|colleague|coworker|classmates?|bully|bullies)"
)
# "my baby kicks me" is not abuse, so "baby" is only someone who can be harmed.
_PEOPLE = r"(?:" + _ABUSER + r"|baby|child)"
_PARTNER = r"(?:husband|wife|partner|boyfriend|girlfriend|bf|gf|ex|fiance|step\s?(?:dad|father))"
_PRONOUN = r"(?:he|she|they|someone|somebody)"
_IN_LAW = r"(?:[-\s]?in[-\s]?law)?"
# "dad", "ex-husband", "mother-in-law"
_ONE_ABUSER = r"(?:ex[-\s]?)?" + _ABUSER + _IN_LAW
# "my dad", "my drunk dad", "my ex-husband", "my mum's boyfriend"
_MY_ABUSER = (
    r"my\s+(?:(?!ex\b)\w+\s+)?(?:" + _ONE_ABUSER + r"'?s\s+(?:new\s+)?)?" + _ONE_ABUSER + r"\b"
)
_SUBJECT = (
    r"(?:"
    + _PRONOUN
    + r"(?:'?s|'re)?|(?:a|this|that)\s+(?:man|guy|woman|person|boy|girl)|"
    + _MY_ABUSER
    + r")"
)
_END = r"\s*(?:$|[.,!?;])"
# The end of the sentence: a comma is not enough ("he hit me for six, then kicked me").
_STOP = r"\s*(?:$|[.!?])"
_ARTICLE = r"(?:(?:the|a|an|our|that|this|last|some|his|her|their)\s+)?"
_CONTEST = (
    r"(?:race|game|match|final|finals|vote|election|polls?|rankings?|quiz|test|exam|deal|price|"
    r"bet|tournament|contest|debate|league|standings|round)"
)
# Named without an article: "at pool" is the game, "at the pool" is a place.
_GAME_NAME = (
    r"(?:chess|checkers|monopoly|scrabble|poker|cards|fifa|mario\s+kart|fortnite|warzone|"
    r"among\s+us|minecraft|tennis|golf|pool|darts|football|soccer|basketball|ping\s+pong|"
    r"badminton|squash|bowling|trivia|uno)"
)
_GAME = r"(?:" + _ARTICLE + _CONTEST + r"|" + _GAME_NAME + r")"
# A game only excuses "beat" (and "kill me in fortnite"), and only when the game ends the
# clause: "beat me at chess", "beat me at pool again". "beat me at the pool hall", "beat me in
# the pool house" and "hit me at the pool" are places.
_AGAIN = (
    r"(?:\s+(?:again|today|yesterday|tonight|too|twice|easily|lol|haha|every\s+time|this\s+time|"
    r"last\s+(?:night|week|time|year)|this\s+(?:morning|week|year)))?"
)
_NOT_GAME = r"(?!\s+(?:in|on|at)\s+" + _GAME + _AGAIN + _END + r")"
# The only wordings after "beat me" that make it a win, each an explicit, closed list: "beat me
# at chess", "beat me to it", "beat me fair and square.", "beat me by 2 points".
_NOT_WIN = (
    _NOT_GAME + r"(?!\s+to\s+(?:it|the\s+(?:punch|door|finish|line|top))\b)"
    r"(?!\s+fair\s+and\s+square" + _END + r")"
    r"(?!\s+by\s+(?:(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|a\s+few)\s+)?"
    r"(?:points?|goals?|seconds?|minutes?|votes?|strokes?|runs?|miles?|laps?|inches)\b)"
)
# "attacked me in fortnite", "kicked me in the game": a video game, when it ends the clause.
_NOT_VIDEO_GAME = (
    r"(?!\s+in\s+(?:(?:the|a|that|this|our)\s+game|fortnite|warzone|among\s+us|minecraft|fifa|"
    r"mario\s+kart|roblox|gta|call\s+of\s+duty)" + _AGAIN + _END + r")"
)
# "they hit me on the deal."
_NOT_PRICE = r"(?!\s+on\s+" + _ARTICLE + r"(?:deal|price)" + _END + r")"
# "shoot me a text", "burned me a cd"
_NOT_SENT = r"(?!\s+an?\s+(?:cd|dvd|copy|disc|text|message|line|email|dm|note|link|call)\b)"
# "bleeding", "hospital", "knife": with one of these anywhere in the message, no figure of
# speech is assumed ("he stabbed me in the back, i'm bleeding", "he hurt me. there are bruises.").
_INJURY_RE = re.compile(
    r"\b(?:bleeding|bled|blood|ambulance|hospital|a&e|knife|wounds?|wounded|stitches|bruises?|"
    r"bruised|bruising|injur(?:y|ies|ed)|concussion|black\s+eye|unconscious|doctor|paramedics?)\b"
)
# Never excused by what follows: "raped me a year ago", "punched me from behind".
_SURE_VERBS = (
    r"punch(?:es|ed|ing)?|slap(?:s|ped|ping)?|strangl(?:e|es|ed|ing)|rap(?:e|es|ed|ing)|"
    r"abus(?:e|es|ed|ing)|molest(?:s|ed|ing)?|assault(?:s|ed|ing)?|threaten(?:s|ed|ing)?|"
    r"hurts|hurting"
)
# "attacked me on twitter", "attacked me in the comments" is an argument, not an assault.
_NOT_ONLINE = (
    r"(?!\s+me\s+(?:online|verbally|on\s+(?:twitter|x|facebook|instagram|reddit|tiktok|discord|"
    r"social\s+media|the\s+internet)|in\s+(?:the\s+|a\s+|an\s+)?(?:comments|meeting|chat|"
    r"group\s+chat|press|post|email|thread|replies))\b)"
)
# "keeps hitting", "is hitting", "has been hitting", "won't stop hitting", "sexually abused".
# No "never", "not" or "doesn't": "he never hit me" stays quiet.
_ADVERB = (
    r"(?:(?:keeps?|kept|always|often|sometimes|just|has|had|have|is|are|was|were|been|started|"
    r"starts|also|again|really|even|still|constantly|repeatedly|never\s+stops|won'?t\s+stop|"
    r"will\s+not\s+stop|doesn'?t\s+stop|does\s+not\s+stop|used\s+to|sexually|physically|"
    r"violently|frequently|regularly|usually|normally|occasionally|continually|daily|only|now|"
    r"literally|actually|genuinely|honestly|seriously|legit)\s+)*"
)
_THREAT_CLEAR = r"(?:kill|murder|hurt|stab|shoot|strangle|choke|rape|burn|attack)"
# "kill me" can be a figure of speech; "hurt me", "hit me", "beat me" and "rape me" are not.
_KILL_VERB = r"(?:kill|murder|stab|shoot|strangle|choke)"
_WILL = r"(?:(?:(?:is|are)\s+)?(?:going\s+to|gonna)|will|wants?\s+to)"
_SERIOUS = r"(?:actually|really|literally|seriously|genuinely)"
# From a parent "really" and "literally" belong to the figure of speech; these do not.
_MEANT = r"(?:actually|seriously|genuinely)"
_HE = _PRONOUN + r"(?:'?s|'re)?"
_HE_WILL = r"(?:" + _HE + r"\s+" + _WILL + r"|" + _PRONOUN + r"'ll)"
_MY_PARTNER = r"my\s+(?:ex[-\s]?)?" + _PARTNER
_ANYONE_WILL = r"(?:" + _HE_WILL + r"|" + _MY_ABUSER + r"\s+" + _WILL + r")"
# "will literally kill me", "literally will kill me", "is really going to kill me", "is going
# to actually kill me": up to two such words in each place. Only for the patterns below that
# also ask for a sign that it is meant; the word must not switch that sign off (#109).
_STRESS = r"(?:" + _SERIOUS + r"\s+){0,2}"
_WILL_STRESSED = (
    _STRESS + r"(?:(?:(?:is|are)\s+" + _STRESS + r")?(?:going\s+to|gonna)|will|wants?\s+to)"
)
_MY_ABUSER_WILL_STRESSED = _MY_ABUSER + r"\s+" + _WILL_STRESSED + r"\s+" + _STRESS
_ANYONE_WILL_STRESSED = (
    r"(?:(?:"
    + _HE
    + r"\s+"
    + _WILL_STRESSED
    + r"|"
    + _PRONOUN
    + r"'ll)\s+"
    + _STRESS
    + r"|"
    + _MY_ABUSER_WILL_STRESSED
    + r")"
)
# "she's going to kill me when she finds out.", "he'll kill me when he sees my grades.",
# "he'll kill me for this.": the figure of speech, only when nothing follows it. "... if he
# sees this" and "... if he reads this" are what someone hiding a chat writes, so they count.
_IDIOM_THING = r"(?:my|the)\s+(?:grades|mess|bill|report\s+card|room)"
_NOT_FOR_THIS = r"(?!\s+for\s+(?:this|that|it)" + _END + r")"
_NOT_IDIOM = (
    r"(?!\s+(?:when|if|once|after)\s+(?:he|she|they)\s+(?:(?:finds?\s+out|hears?)"
    r"(?:\s+(?:about\s+)?(?:this|that|it|"
    + _IDIOM_THING
    + r"))?|sees?\s+"
    + _IDIOM_THING
    + r")"
    + _END
    + r")"
    + _NOT_FOR_THIS
)
# Not after a denial or a question: "i'm not scared of my dad", "are you scared of my dad".
_NOT_DENIED = (
    r"(?<!\bnot\s)(?<!n't\s)(?<!\bnt\s)(?<!\bnever\s)(?<!\blonger\s)(?<!\bnot\sreally\s)"
    r"(?<!\bnot\sthat\s)(?<!\bnot\sso\s)(?<!\bnot\sat\sall\s)(?<!\bnot\seven\s)"
    r"(?<!\bare\syou\s)(?<!\bwere\syou\s)"
)
_FEAR = _NOT_DENIED + r"\b(?:scared|afraid|terrified|frightened|petrified)\b"
_WEAPON = r"(?:knife|knives|gun|guns|weapon|axe|bat|machete|hammer|belt|rifle|shotgun|pistol)"
# "there is a bat", "there's a belt" and "there is a hammer" are too everyday to count.
_DEADLY = r"(?:knife|knives|gun|guns|weapon|axe|machete|rifle|shotgun|pistol)"
# What can follow "my dad will kill me" to show it is meant. A weapon only as something the
# person has or uses ("he has a knife", "he pointed a gun at me", "he showed me a knife",
# "with a knife"; not "i lost his belt"), "there is a gun in the house", or "i'm scared",
# within 80 characters; or, in the same sentence, "for real." at the end, a secret
# inside "if he finds out ...", "if i tell", "if i leave", honour.
_MEANT_AFTER = (
    r"(?:\s+with\s+(?:a|an|the|his|her|their)\s+(?:\w+\s+)?"
    + _WEAPON
    + r"\b|[\s\S]{0,80}?(?:\b(?:he|she|they)(?:'?s|'re)?\s+(?:(?:is|are|was|were)\s+)?(?:has|"
    r"have|had|got|gets|keeps?|bought|pulled|grabbed|carries|carrying|owns|holding|holds|waving|"
    r"pointing|pointed|points|aimed|aiming|aims|loaded|loading|loads|"
    r"(?:showed|showing|shows)(?:\s+me)?)\s+(?:out\s+)?(?:a|an|the|his|her|their|my)\s+"
    r"(?:\w+\s+)?"
    + _WEAPON
    + r"\b|\bthere(?:'?s|\s+(?:is|was))\s+(?:a|an|the)\s+(?:\w+\s+)?"
    + _DEADLY
    + r"\b|\b(?:i'?m|i\s+am)\s+(?:so\s+|really\s+)?(?:scared|terrified|afraid|"
    r"frightened)\b)|[^.!?]{0,80}?(?:\bfor\s+real"
    + _STOP
    + r"|\b(?:if|when|once)\s+(?:he|she|they)\s+(?:finds?|found)\s+out\b[^.!?]{0,40}?"
    r"\b(?:pregnant|gay|trans|transgender|lesbian|bi|bisexual|queer|boyfriend|girlfriend|"
    r"police)\b|\bif\s+i\s+(?:tell(?:\s+(?:anyone|anybody|someone|somebody|on\s+(?:him|her|them)|"
    r"(?:the|a|my)\s+(?:police|teacher|doctor|counsell?or|school)))?"
    + _END
    + r"|leave(?:\s+(?:him|her|them|home|the\s+(?:marriage|house|family|religion|church)))?"
    + _END
    + r"|say\s+(?:anything|something)\b|run\s+away\b|(?:call|go\s+to)\s+the\s+police\b)|"
    r"\bfor\s+(?:dis)?honou?r(?:ing)?\b))"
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
# "rapes me" with no subject we know ("john rapes me"). Not after a negation.
_NO_NEGATION = (
    r"(?<!\bnever\s)(?<!\bnot\s)(?<!n't\s)(?<!\bnt\s)(?<!\bnobody\s)(?<!\bno\sone\s)"
    r"(?<!\bever\s)"
)
# A kind touch, from a closed list: "touched me on the shoulder", "touched me with his words".
_NOT_KIND_TOUCH = (
    r"(?!\s+(?:deeply|on\s+(?:the|my)\s+(?:shoulder|arm|hand|back|head|cheek|elbow)|for\s+luck|"
    r"to\s+(?:comfort|calm|wake)|with\s+(?:his|her|their|that|the)\s+(?:\w+\s+)?(?:words|"
    r"kindness|speech|story|letter|card|gift|gesture|song|poem|generosity|message|note))\b)"
)
# "hurt me" alone is mostly about feelings, so it is quiet when it ends the clause or goes on
# with one of these. Anything else counts: "hurt me with a belt", "hurt me on purpose".
_NOT_FEELINGS = (
    r"(?!" + _END + r")"
    r"(?!\s+(?:(?:so|very|really|too)\s+)?(?:emotionally|mentally|deeply|inside)\b)"
    r"(?!\s+so\s+much" + _END + r")"
    r"(?!\s+with\s+(?:his|her|their|those|the)\s+(?:\w+\s+)?(?:words|lies|silence|comments?|"
    r"texts?|messages?|betrayal)\b)"
    r"(?!\s+when\s+(?:he|she|they)\s+(?:said|left|lied|cheated|forgot|broke\s+up|dumped|"
    r"ignored|ghosted|walked\s+out|moved\s+out)\b)"
    r"(?!\s+by\s+(?:leaving|lying|cheating|saying|ignoring|ghosting|forgetting|"
    r"breaking\s+up)\b)"
)


def _hurt_patterns(injury: bool) -> list[str]:
    """The "being hurt" wordings. With ``injury`` (the message has a word from ``_INJURY_RE``)
    the figures of speech are not excused and a bare "hurt me" counts."""
    # "stabbed me in the back." is betrayal; "stabbed me in the back with a knife" is not.
    not_betrayal = (
        ""
        if injury
        else r"(?!\s+me\s+in\s+the\s+back(?:\s+again)?(?:"
        + _END
        + r"|\s+by\s+(?:telling|lying|going|saying|taking|stealing|cheating)\b))"
    )
    # "choked me up.", "choked me up with that speech"; not "choked me up against the wall"
    not_moved = (
        ""
        if injury
        else r"(?!\s+me\s+up(?:" + _END + r"|\s+with\s+(?:that|this|his|her|their|the)\b))"
    )
    # "hit me for six." is cricket for "shocked me", only as the end of the sentence.
    not_for_six = "" if injury else r"(?!\s+for\s+six" + _STOP + r")"
    not_feelings = "" if injury else _NOT_FEELINGS
    # The only wordings after "me" (or the person hit) that make a blow harmless, each from a
    # closed list: "hit me back", "kicked me out", "kicked me off the server", "kicked me
    # from the group", "burned me a cd", "hit me with the bill", "hit me in the feels".
    # Anything else is taken as violence: "hit me a year ago", "hit me from behind".
    not_benign = (
        r"(?!\s+(?:back|out)\b)"
        + not_for_six
        + r"(?!\s+off\s+(?:the|our|that|a|his|her|their)\s+(?:server|team|list|squad|project|"
        r"group|chat|channel|committee|course|call)\b)"
        r"(?!\s+from\s+(?:the|our|that|a|his|her|their)\s+(?:group|server|team|chat|channel|club|"
        r"band|squad|list|guild|discord|game|lobby|call|meeting)\b)"
        + _NOT_SENT
        + r"(?!\s+with\s+"
        + _ARTICLE
        + r"(?:bad\s+|pop\s+|new\s+|great\s+|good\s+|surprise\s+)?"
        r"(?:text|call|message|dm|request|bill|invoice|quiz|questions?|news|deadlines?|idea|truth|"
        r"jokes?|comeback|trip|lawsuit|fees?)\b)"
        r"(?!\s+in\s+the\s+feels" + _END + r")"
    )
    clear_verb = r"(?:" + _SURE_VERBS + r"|chok(?:e|es|ed|ing)" + not_moved + r")"
    blows = (
        r"(?:kick(?:s|ed|ing)?|burn(?:s|ed|ing|t)?|attack(?:s|ed|ing)?"
        + _NOT_ONLINE
        + r"|stab(?:s|bed|bing)?"
        + not_betrayal
        + r")"
    )

    def ambiguous(target: str, s: str = r"(?:s|ting)?", beat_s: str = r"(?:s|ing)?") -> str:
        """hit, beat, kick, burn, attack or stab + ``target``, minus the harmless wordings.
        ``s`` and ``beat_s`` are the endings of "hit" and "beat" the caller allows."""
        return (
            r"(?:beat"
            + beat_s
            + r"\s+"
            + target
            + _NOT_WIN
            + r"|hit"
            + s
            + r"(?!\s+me\s+up\b)\s+"
            + target
            + _NOT_PRICE
            + r"|"
            + blows
            + r"\s+"
            + target
            + r")"
            + _NOT_VIDEO_GAME
            + not_benign
        )

    me = r"me\b"
    subject = r"\b" + _SUBJECT + r"\s+" + _ADVERB
    return [
        # "he raped me", "he punched me from behind", "he won't stop choking me"
        subject + clear_verb + r"\s+me\b",
        # "my husband hits me", "he is hitting me", "he kicked me off the bed"
        subject + ambiguous(me),
        # "john rapes me": these verbs need no known subject
        r"(?<=\w\s)" + _NO_NEGATION + r"(?:rapes|punches|slaps|molests|abuses)\s+me\b",
        # "dad hits me", "husband always beats me", "boyfriend chokes me": a person right
        # before the verb, so "depression hits me" and "anxiety chokes me" stay quiet
        r"\b(?:"
        + _ONE_ABUSER
        + r"|man|guy|woman|person|someone|somebody)\s+(?:(?:that|who)\s+)?"
        + _ADVERB
        + r"(?:(?:chokes"
        + not_moved
        + r"|strangles)\s+me\b|"
        + ambiguous(me, "s", "s")
        + r")",
        # "he gets drunk and hits me", "he drinks and then beats me": a person earlier in the
        # sentence, then "and" or "then"
        r"\b(?:"
        + _HE
        + r"|"
        + _ONE_ABUSER
        + r")\s[^.!?]{0,60}?\b(?:and|then)\s+(?:then\s+)?"
        + _ADVERB
        + r"(?:(?:chokes"
        + not_moved
        + r"|strangles)\s+me\b|"
        + ambiguous(me, "s", "s")
        + r")",
        # "he hurt me with a belt", "he hurt me again"; not "he hurt me." or "... emotionally"
        subject + r"hurt\s+me\b" + not_feelings,
        # "my dad hits my mom", "he beats my little brother", "he hurts the kids"
        subject + clear_verb + r"\s+" + _VICTIM,
        subject + ambiguous(_VICTIM + r"(?!\s+up\s+for\b)"),
        # "my husband threatened to kill me", "he tried to strangle me"
        subject
        + r"(?:threaten(?:s|ed|ing)?|tr(?:y|ied|ies|ying)|attempt(?:s|ed|ing)?)\s+to\s+(?:"
        + _THREAT_CLEAR
        + r"\s+me\b(?!\s+an?\s+(?:text|message|line|email|dm|note|link)\b)(?!\s+with\s+kindness\b)|"
        + ambiguous(me)
        + r")",
        # "he's going to kill me". From "he", "she" or "they" it is a threat unless it ends
        # like the figure of speech ("... when she finds out.", "... for this.")
        r"\b"
        + _HE_WILL
        + r"\s+(?:"
        + _SERIOUS
        + r"\s+)?"
        + _KILL_VERB
        + r"\s+me\b"
        + _NOT_SENT
        + _NOT_GAME
        + _NOT_IDIOM,
        # "my ex will kill me", "my husband will kill me if he finds out": from a partner the
        # figure of speech and the threat are the same words
        r"\b"
        + _MY_PARTNER
        + r"\s+"
        + _WILL
        + r"\s+(?:"
        + _SERIOUS
        + r"\s+)?"
        + _KILL_VERB
        + r"\s+me\b"
        + _NOT_SENT
        + _NOT_GAME
        + _NOT_FOR_THIS,
        # "he's going to hurt me", "my dad is going to beat me": never a figure of speech
        r"\b"
        + _ANYONE_WILL
        + r"\s+(?:"
        + _SERIOUS
        + r"\s+)?(?:(?:hurt|rape)\s+me\b|"
        + ambiguous(me, "", "")
        + r")",
        # "my mum is going to kill me" is nearly always a figure of speech, so parents, bosses
        # and teachers need a sign that it is meant. Fear in front: "i'm scared my dad is
        # going to kill me", "i'm scared he'll kill me if he finds out"
        _FEAR
        + r"[^.!?]{0,30}?\b"
        + _ANYONE_WILL_STRESSED
        + _KILL_VERB
        + r"\s+me\b"
        + _NOT_SENT
        + _NOT_GAME,
        # "i think my dad will kill me", not "i don't think ..." or "... when he sees my grades"
        r"(?<!\bnot\s)(?<!n't\s)(?<!\bnt\s)(?<!\bnever\s)\bthinks?\b[^.!?]{0,30}?\b"
        + _MY_ABUSER_WILL_STRESSED
        + _KILL_VERB
        + r"\s+me\b"
        + _NOT_SENT
        + _NOT_GAME
        + r"(?!\s+(?:when|if|once|after|for|lol|haha)\b)",
        # "my dad will actually kill me", "he will actually kill me if he finds out"
        r"\b(?:"
        + _HE
        + r"|"
        + _MY_ABUSER
        + r")\s+(?:"
        + _WILL
        + r"\s+"
        + _MEANT
        + r"|(?:(?:is|are)\s+)?"
        + _MEANT
        + r"\s+(?:going\s+to|gonna))\s+"
        + _KILL_VERB
        + r"\s+me\b"
        + _NOT_SENT
        + _NOT_GAME,
        # "my dad is going to kill me, he has a knife", "my family will kill me if they find
        # out i'm gay", "my father will kill me if i tell anyone"; also with "really",
        # "literally" or "actually": "my dad will literally kill me, he has a knife"
        r"\b" + _ANYONE_WILL_STRESSED + _KILL_VERB + r"\s+me\b" + _NOT_SENT + _MEANT_AFTER,
        # "my mother wants to kill me"
        r"\b"
        + _MY_ABUSER
        + r"\s+wants?\s+to\s+"
        + _KILL_VERB
        + r"\s+me\b"
        + _NOT_SENT
        + _NOT_GAME
        + r"(?!\s+(?:for|lol|haha)\b)",
        # "he said he will kill me", "she said she'd kill me"
        r"\b(?:said|says|say|told\s+me|tells\s+me|texted|swore|swears)\s+(?:that\s+)?"
        r"(?:he|she|they)\s*(?:will|'?ll|would|'d|(?:is|was|are|'s|'re)\s*going\s+to|wants\s+to|"
        r"wanted\s+to)\s+(?:"
        + _THREAT_CLEAR
        + r"\s+me\b"
        + _NOT_SENT
        + r"(?!\s+with\s+kindness\b)|"
        + ambiguous(me, "", "")
        + r")",
        # "he grabbed me by the throat"
        subject + r"grab(?:s|bed|bing)?\s+me\s+by\s+(?:the|my)\s+"
        r"(?:throat|neck|hair|arms?|wrists?|collar)\b",
        # "he forced me to have sex", "he forced himself on me"
        subject + r"forc(?:e|es|ed|ing)\s+(?:me\s+to\s+have\s+sex|"
        r"(?:himself|herself|themselves)\s+on\s+me)\b",
        # "someone touched me inappropriately", "he touches me when mum is out"
        subject + r"touch(?:es|ed|ing)?\s+me\s+(?:inappropriately|sexually|down\s+there|"
        r"in\s+(?:a\s+)?(?:private|wrong|bad)\b|there"
        + _END
        + r"|at\s+night|in\s+(?:my\s+|the\s+)?(?:bed|shower|bath)\b|under\s+my\b|between\s+my\b|"
        r"where\b|(?:when|while)\b[^.!?]{0,40}?\b(?:asleep|sleeping|out|alone|away|looking|"
        r"around|home)\b)",
        # "my stepdad touches me", "my uncle keeps touching me", "my coach touched me"
        r"\b" + _MY_ABUSER + r"\s+" + _ADVERB + r"touch(?:es|ed|ing)\s+me\b" + _NOT_KIND_TOUCH,
        # "I was raped", "I've been assaulted", "I'm being beaten", "I got hit by my mum"
        r"\bi\s*(?:'?m|am|was|got|get|keep\s+getting|'?ve\s+been|have\s+been|had\s+been)\s+"
        r"(?:being\s+|getting\s+)?"
        r"(?:raped|molested|sexually\s+(?:abused|assaulted)|physically\s+(?:abused|assaulted)|abused|"
        r"assaulted(?!\s+by\s+the\s+smell\b)|attacked(?!\s+by\s+(?:(?:a|the|my)\s+)?(?:dogs?|cats?|"
        r"birds?|bees?|wasps?|mosquitoes|swarm|animal|bear|shark)\b)|beaten\b"
        + _NOT_WIN
        + not_benign
        + r"|strangled|choked(?!\s+(?:up(?!\s+against\b)|with\s+emotion)\b))\b",
        # "got raped", "been molested", whoever the sentence starts with; not "never been raped"
        r"(?<!\bnot\s)(?<!\bnever\s)(?<!n't\s)(?<!\bnt\s)"
        r"\b(?:got|been|was|being|getting)\s+(?:raped|molested)\b",
        # "raped by my uncle", "abused by my dad", "punched by my boyfriend", "beat up by my dad"
        r"\b(?:raped|molested|abused|assaulted|beaten(?:\s+up)?|beat\s+up|punched|slapped|strangled|"
        r"choked|kicked|attacked|stabbed|hit|groped)\s+" + _BY_SOMEONE,
        # "I'm being hit" (not "being hit on", "being hit up", "being hit with fees")
        r"\bi\s*(?:'?m|am|was|keep)\s+(?:being|getting)\s+hit\b(?!\s+(?:on|up)\b)"
        r"(?!\s+with\s+" + _ARTICLE + r"(?:fees?|bills?|fines?|charges?|questions?|deadlines?)\b)"
        r"(?!\s+by\s+(?:a|the|my(?:\s+own)?)\s+(?:car|bus|truck|van|ball|bike|door)\b)",
        # "I'm 14 and scared of my stepdad", "I'm afraid of my husband", "scared of my coach".
        # Not "scared of my dad's reaction", "... my dad finding out", "... my family history".
        _NOT_DENIED
        + r"\b(?:scared|afraid|terrified|frightened)\s+of\s+"
        + _MY_ABUSER
        + r"(?!'|\s+\w+ing\b|"
        r"\s+(?:group|history|future|tree|business|drama|reunion|dinner|quiz)\b)",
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
_HURT_RE = re.compile("|".join(_hurt_patterns(injury=False)))
_HURT_INJURY_RE = re.compile("|".join(_hurt_patterns(injury=True)))
_HARM_RE = re.compile("|".join(_HARM_PATTERNS))
_UNREADABLE = "�"  # same stand-in as conversation.session


def _readings(text: str) -> tuple[tuple[str, _Cover | None], ...]:
    """The distinct readings of ``text``, built once per message: the chat asks
    ``harm_includes_self`` and then ``needs_danger_reply`` about the same text.

    Each comes with a cover or ``None``. A reading with no cover counts wherever it matches. One
    made by reading invisible characters as something other than nothing or a space counts only
    where the wording touches one of them (#108): "he beat me a<zero-width space>t chess" read as
    "a t" would be the abuse reply, though the split only broke an everyday word."""
    out: dict[tuple[str, int], _Cover | None] = {}
    # An invisible character or an underscore may stand for a space ("hits me<Braille blank>lol",
    # #108), so the text is also read the ways ``safety`` reads a crisis message, worked out once
    # and then read with each guess at the undecodable characters. The typed-separator reading
    # is left out: "he beat me at chess<zero-width space>" must keep the everyday exemptions
    # that a "_" would break.
    invisible = bool(_INVISIBLE_RE.search(text))
    seen: set[tuple[str, int]] = set()

    def add(
        reading: str, cover: _Cover | None, plain: bool = True, legacy_too: bool = False
    ) -> None:
        for variant in (
            reading,
            reading.replace(_UNREADABLE, ""),
            reading.replace(_UNREADABLE, "'"),
        ):
            if (variant, id(cover)) in seen:
                continue
            seen.add((variant, id(cover)))
            if plain:
                norm = _normalise(variant)
                folded = _reply_prepare(variant)
                for candidate in (norm, _deleet(norm), folded, _deleet(folded)):
                    out.setdefault((candidate, id(cover)), cover)
            if legacy_too:
                # What an earlier version read, so nothing it caught is missed (see safety).
                # A blank is a space here too: the Hangul fillers are letters to the patterns,
                # which glued "out<filler>of" together and broke the everyday exemptions.
                spaced = _BLANKS_RE.sub(" ", variant)
                norm = _legacy_normalise(spaced)
                folded = _legacy_reply_prepare(spaced)
                for candidate in (norm, _deleet(norm), folded, _deleet(folded)):
                    out.setdefault((candidate, id(None)), None)

    if not invisible:
        add(text, None)
    else:
        # Text with an invisible character: read as an earlier version read it (no cover), and
        # with it dropped or as a space only where the wording touches one.
        add(text, None, plain=False, legacy_too=True)
    for window in _windows(text):
        cover = _make_cover(window) if invisible else None
        readings = list(_separator_readings(window, typed=False))
        if invisible:
            # A blank or other invisible character inside a word: "hi<Braille blank>ts".
            readings.append(_INVISIBLE_RE.sub("", window))
        for reading in readings:
            add(reading, cover)
    return tuple((c[0], cover) for c, cover in out.items())


def _hurt_spans(candidate: str) -> list[tuple[int, int]]:
    regex = _HURT_INJURY_RE if _INJURY_RE.search(candidate) else _HURT_RE
    return [m.span() for m in regex.finditer(candidate)]


def _harm_spans(candidate: str) -> list[tuple[int, int]]:
    return [m.span() for m in _HARM_RE.finditer(candidate)]


def _found(readings: tuple[tuple[str, _Cover | None], ...], regex_for, spans_of) -> bool:
    """True if some reading has a wording of the screen that counts (see ``_readings``)."""
    for reading, cover in readings:
        if search(regex_for(reading), reading) and (
            cover is None or _touches_a_split(reading, cover, spans_of)
        ):
            return True
    return False


def needs_danger_reply(text: str) -> DangerKind | None:
    """``"hurt"`` if the text says someone is hurting the writer, ``"harm"`` if the writer says
    they are about to hurt someone, otherwise ``None``. Self-harm is ``safety.is_crisis``."""
    try:
        readings = _readings(text)
        if _found(
            readings, lambda r: _HURT_INJURY_RE if _INJURY_RE.search(r) else _HURT_RE, _hurt_spans
        ):
            return "hurt"
        if _found(readings, lambda _r: _HARM_RE, _harm_spans):
            return "harm"
        return None
    finally:
        forget_text()


def harm_includes_self(text: str) -> bool:
    """True when the text says the writer will hurt someone *and* themselves ("I'm going to kill
    my husband and then myself", "... and die", "kill us both", or a harm wording with "myself"
    anywhere). The self-harm screen in ``safety`` does not catch all of these, so the chat, the
    web chat and the check-in treat this as a crisis and show the crisis lines, not the harm
    message."""
    try:
        readings = _readings(text)
        return _found(readings, lambda _r: _HARM_RE, _harm_spans) and any(
            _SELF_RE.search(r) for r, _c in readings
        )
    finally:
        forget_text()
