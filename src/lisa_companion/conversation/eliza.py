"""An ELIZA-style reflective chatbot engine.

Regex pattern matching in the spirit of Weizenbaum's ELIZA: the engine reflects
the user's statements back as open-ended questions. The crisis screen lives in
``Engine.respond``; this class only generates replies.
"""

from __future__ import annotations

import random
import re

from lisa_companion.conversation.engine import Engine

# Pronoun swaps, from nltk.chat.util.reflections (Apache-2.0). Copied because
# importing nltk also loads scikit-learn, which the chat does not need.
_REFLECTIONS = {
    "i am": "you are",
    "i was": "you were",
    "i": "you",
    "i'm": "you are",
    "i'd": "you would",
    "i've": "you have",
    "i'll": "you will",
    "my": "your",
    "you are": "I am",
    "you were": "I was",
    "you've": "I have",
    "you'll": "I will",
    "your": "my",
    "yours": "mine",
    "you": "me",
    "me": "you",
}

# Each pair is (compiled-pattern, list-of-response-templates).
# Rules for painful disclosures come first. Their replies never echo the
# person's words back as a question and never ask "why do you think", "do you
# doubt" or "how do you know". Every word list is bounded on purpose: anything
# not listed falls through to the general rules below.
_I_AM = r"i(?:\s+am|'?m|\s+feel|\s+feel\s+like\s+i\s+am|\s+feel\s+like\s+i'?m)"
_INTENSIFIER = r"(?:(?:so|really|completely|totally|just|truly)\s+)?"
_WORTHLESS = r"worthless|hopeless|useless|unlovable|unwanted|a failure|a loser"
# "nothing" only after "I am/I'm" ("I feel nothing" is a different statement).
_NOTHING = r"i(?:\s+am|'?m)\s+(?:nothing|nobody)"
# What may follow the word, so "useless at cooking" and "nothing like my brother"
# stay with the general rules.
_WORTHLESS_TAIL = (
    r"(?:\s*(?:$|[,;.!])"
    r"|\s+(?:and|but|because|lately|again|today|sometimes)\b"
    r"|\s+to\s+(?:everyone|everybody|anyone|anybody|them|him|her)\b"
    r"|\s+(?:right\s+now|all\s+the\s+time))"
)
# Things done to a person that can only be read one way.
_HARM = (
    r"hit|hurt|beaten|abused|threatened|attacked|assaulted|bullied|slapped|punched|"
    r"kicked|choked|shoved|harassed|stalked|raped|molested|groomed"
)
# Words that are harm only when a person is named as the one doing it.
_HARM_BY_PERSON = r"touched|forced|controlled|pushed around"
_PERSON = (
    r"(?:dad|daddy|father|stepdad|stepfather|mum|mom|mommy|mother|stepmom|stepmother|"
    r"parents|husband|wife|partner|boyfriend|girlfriend|ex|brother|sister|uncle|aunt|"
    r"grandfather|grandmother|grandpa|grandma|teacher|neighbou?r|boss)"
)
_BY_PERSON = (
    rf"by\s+(?:(?:my|his|her|their)\s+)?{_PERSON}\b|by\s+(?:him|her|them|someone|somebody)\b"
)
_HARM_TAIL = (
    r"(?:\s*(?:$|[,;.!])"
    r"|\s+(?:again|badly|a\s+lot|sometimes|every\b|when\b|and\b|because\b|at\s+home)"
    r")"
)
_VICTIM = r"(?:i(?:\s+am|'?m)\s+(?:being|getting|got)|i(?:'?ve|\s+have)\s+been|i\s+get|i\s+got)"
_HARMER = (
    rf"(?:(?:he|she|they|someone|somebody)|(?:my\s+)?{_PERSON})"
    r"(?:\s+is|\s+are|'s|'re|\s+keeps)?"
)
_HARM_VERB = (
    r"(?:hit|hits|hitting|beat|beats|beating|hurt|hurts|hurting|slap|slaps|slapped|"
    r"slapping|punch|punches|punched|punching|kick|kicks|kicked|kicking|choke|chokes|"
    r"choked|choking|threaten|threatens|threatened|threatening|abuse|abuses|abused|"
    r"abusing|attack|attacks|attacked|attacking|rape|rapes|raped|raping|molest|molests|"
    r"molested|molesting)"
)
_CONDITION = (
    r"depress(?:ion|ed)|anxiety|ptsd|adhd|ocd|bipolar|autism|an eating disorder|"
    r"a disorder|panic attacks?|social anxiety"
)

PAIRS: list[tuple[str, list[str]]] = [
    (
        rf"(?:{_I_AM}\s+{_INTENSIFIER}(?:{_WORTHLESS})|{_NOTHING}){_WORTHLESS_TAIL}.*",
        [
            "I'm really sorry you feel that way. It sounds painful, and I'm glad you told "
            "me. Would you like to tell me more?",
            "That sounds really hard to carry. You are welcome to say more, as much or as "
            "little as you like.",
        ],
    ),
    (
        rf"{_VICTIM}\s+(?:(?:{_HARM})|(?:{_HARM_BY_PERSON})\s+(?:{_BY_PERSON}))"
        rf"(?:{_HARM_TAIL}|\s+(?:{_BY_PERSON})\b).*"
        rf"|{_HARMER}\s+{_HARM_VERB}\s+me{_HARM_TAIL}.*",
        [
            "I'm so sorry. That sounds frightening, and it is not your fault. Would you "
            "like to tell me more, at your own pace?",
            "Thank you for telling me. What is happening to you matters, and you deserve to "
            "be safe. I'm here to listen.",
        ],
    ),
    (
        r"i(?:'m|\s+am)?\s*(?:keep\s+)?hear(?:ing)?\s+voices\b.*",
        [
            "That sounds really unsettling. Thank you for telling me. What is it like for you?",
            "I'm glad you told me. That must be hard to live with. Would you like to say "
            "more about it?",
        ],
    ),
    (
        r"i\s+can'?t\s+stop\s+crying\b.*|i\s+keep\s+crying\b.*",
        [
            "That sounds exhausting, and it's okay to cry. I'm here to listen. Would you "
            "like to tell me more?",
            "I'm sorry it's so heavy right now. You can take your time and say as much as "
            "you like.",
        ],
    ),
    (
        rf"i\s+think\s+(?:i\s+have|i've\s+got|i\s+might\s+have|i\s+may\s+have|i'm|i\s+am)\s+"
        rf"(?:(?:got|a|some)\s+)?(?:{_CONDITION})\b.*",
        [
            "Thank you for telling me. I'm a program, so I can't say what it is, but what "
            "you are feeling matters. Would you like to tell me more?",
            "That sounds like a lot to be dealing with. I can't tell what it is, but I'm "
            "here to listen. What has it been like?",
        ],
    ),
    (
        r"i(?:'?m|\s+am)\s+(?:being|getting|got)(?:\s+.*)?",
        [
            "Thank you for telling me. Would you like to say more about that?",
            "I'm listening. What is that like for you?",
        ],
    ),
    (
        r"i need (.*)",
        [
            "Why do you need {0}?",
            "Would it really help you to get {0}?",
            "What would having {0} change for you?",
        ],
    ),
    (
        r"why can'?t i ([^?]*)\??",
        [
            "That sounds frustrating. What feels hardest about it?",
            "If you could {0}, what would you do?",
            "I'm sorry it feels that way. Would you like to tell me more?",
        ],
    ),
    (
        r"(.*) computer(.*)",
        [
            "Does it seem strange to talk to a computer?",
            "How do computers make you feel?",
            "Do you feel threatened by computers?",
        ],
    ),
    (
        r"i can'?t (.*)",
        [
            "That sounds hard. What makes it so difficult?",
            "I'm sorry it feels that way. Would you like to tell me more?",
            "What would it take for you to {0}?",
        ],
    ),
    (
        r"i am (.*)",
        [
            "Tell me more about being {0}.",
            "How long have you been {0}?",
            "How do you feel about being {0}?",
        ],
    ),
    (
        r"i'?m (.*)",
        [
            "How does being {0} make you feel?",
            "Tell me more about being {0}.",
        ],
    ),
    (
        r"i feel (.*)",
        [
            "Good, tell me more about these feelings.",
            "Do you often feel {0}?",
            "When you feel {0}, what do you do?",
        ],
    ),
    (
        r"i think (.*)",
        [
            "Thank you for telling me. Would you like to say more about that?",
            "What is that like for you?",
            "I'm listening. Tell me more.",
        ],
    ),
    (
        r"because (.*)",
        [
            "Thank you for explaining. What else comes to mind?",
            "What other reasons come to mind?",
        ],
    ),
    (
        r"(.*) sorry (.*)",
        [
            "There are many times when no apology is needed.",
            "What feelings do you have when you apologize?",
        ],
    ),
    (
        r"hello(.*)",
        [
            "Hello... I'm glad you could drop by today.",
            "Hi there... how are you feeling today?",
        ],
    ),
    (
        r"(.*) mother(.*)",
        [
            "Tell me more about your mother.",
            "How do you feel about your mother?",
            "Did you try to talk to your mother about the problems?",
        ],
    ),
    (
        r"(.*) father(.*)",
        [
            "Tell me more about your father.",
            "How did your father make you feel?",
            "Do you think you should talk to your father about the problems you face?",
        ],
    ),
    (
        r"(.*) child(.*)",
        [
            "Did you have close friends since childhood?",
            "What is your favorite childhood memory?",
            "How do you think your childhood experiences relate to your feelings today?",
        ],
    ),
    (
        r"(.*) friend(.*)",
        [
            "Tell me more about your friends.",
            "When you think of a friend, who comes to mind?",
            "Do you have close friends you can talk to?",
        ],
    ),
    (
        r"(.*) job(.*)",
        [
            "Tell me more about your job.",
            "What problems are you facing at your job?",
            "Are you satisfied with the work you are doing?",
        ],
    ),
    (
        r"(.*) wife(.*)",
        [
            "Tell me more about your wife.",
            "What problems are you facing with your wife?",
            "Did you try talking to your wife about this?",
        ],
    ),
    (
        r"(.*)\?",
        [
            "Why do you ask that?",
            "Don't you think the answer lies within yourself?",
            "Why don't you tell me the answer to that?",
        ],
    ),
    (
        r"(.*)",
        [
            "Please tell me more.",
            "Let's change focus a bit. Tell me about your family and friends.",
            "Can you elaborate on that?",
            "How does that make you feel?",
        ],
    ),
]

_COMPILED = [(re.compile(pattern, re.IGNORECASE), responses) for pattern, responses in PAIRS]


def _reflect(fragment: str) -> str:
    """Swap first/second person pronouns (e.g. 'i am' -> 'you are')."""
    return " ".join(_REFLECTIONS.get(word, word) for word in fragment.lower().split())


class ElizaEngine(Engine):
    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()

    def _generate(self, message: str) -> str:
        message = message.replace("\u2019", "'").strip()
        for pattern, responses in _COMPILED:
            match = pattern.match(message.rstrip(".!"))
            if match:
                groups = [_reflect(g or "") for g in match.groups()]
                return self._rng.choice(responses).format(*groups)
        return "Please tell me more."
