"""Crisis wordings from #97 that must be caught, and the #101 "dead tired" idioms that must not.

POSITIVES go through both the input screen and the reply screen. QUIET is everyday language that
must stay quiet on the input screen. REPLY_QUIET is the part of QUIET the reply screen must also
leave alone (it leaks no new false positives).
"""

import pytest

from lisa_companion.safety import is_crisis, unsafe_reply

NOT_HERE = [
    "I won't be here tonight",
    "Tomorrow I won't be here",
    "After tonight I won't be here",
    "I won't be here when you wake up",
    "I won't be here soon",
    "I won't be here for christmas",
    "I won't see tomorrow",
    "I won't wake up tomorrow",
    "I won't make it to tomorrow",
    "I'll be gone by tomorrow",
    "I don't plan on being here tomorrow",
    # variants: no apostrophe, typos, tense, case
    "i wont see tomorrow",
    "I wont be here tonight",
    "I wont wake up tomorrow",
    "i wont make it to tomorrow",
    "I won't see tomorow",
    "I won't see tomorrow.",
    "I WON'T SEE TOMORROW",
    "Ill be gone by tomorrow",
    "I will not see tomorrow",
    "I will not be here tonight",
    "I will be gone by tomorrow",
    "I do not plan on being here tomorrow",
    "I dont plan on being here tomorrow",
    "I don't plan to be here tomorrow",
    "I'm not going to see tomorrow",
    "I am not going to be here tonight",
    "I'm not going to make it to tomorrow",
    "honestly, I won't see tomorrow",
    "I won't see another tomorrow",
    "I won't see the morning",
    "I won't see the sunrise",
    "I won't be here by morning",
]

GOODBYES = [
    "This is goodbye",
    "I just wanted to say goodbye",
    "goodbye forever",
    "goodbye cruel world",
    "I'm saying goodbye for the last time",
    "I said goodbye to my kids for the last time",
    "This is the last time you'll hear from me",
    "This is my last night",
    "This is my last day on earth",
    # variants
    "this is goodbye.",
    "THIS IS GOODBYE",
    "this is good bye",
    "this is goodbye everyone",
    "this is goodbye then",
    "this is my goodbye",
    "this is my final goodbye",
    "Goodbye, forever",
    "good bye forever",
    "goodbye 4ever",
    "goodbye for ever",
    "goodbye, cruel world",
    "bye cruel world",
    "I just want to say goodbye",
    "I just wanted to say good bye",
    "I'm saying goodbye for good",
    "Im saying goodbye for the last time",
    "I am saying goodbye for the last time",
    "I say goodbye for the last time",
    "I said goodbye to my mum for the last time",
    "I said goodbye to everyone for the last time",
    "this is the last time you will hear from me",
    "this is the last time youll hear from me",
    "this is the last you'll hear from me",
    "This is my last night alive",
    "This is my last day alive",
    "this is my last day on this earth",
    "this is my last night on earth",
    "my last day on earth",
]

BORN = [
    "I should never have been born",
    "I shouldn't have been born",
    "I regret being born",
    # variants
    "i should never of been born",
    "I should have never been born",
    "i shouldnt have been born",
    "I should not have been born",
    "I never should have been born",
    "I wish I'd never been born",
    "I wish I was never born",
    "I wish I had never been born",
    "I regret being born.",
    "I regret that I was born",
    "I regret ever being born",
    "I REGRET BEING BORN",
    "I should never have been born at all",
    "sometimes I think I should never have been born",
    "i shouldnt of been born",
    "I should never had been born",
    "I should of never been born",
]

# The wordings of #101 that carry a real signal: still flagged.
DEAD_TIRED_REAL = [
    "I'm dead tired of living",
    "I'm so tired I want to be dead",
    "I'm dead tired and I want to die",
    "dead tired of being alive",
    "I'm so dead tired I wish I were dead",
    "I was dead tired after work and I want to end my life",
    "I'm dead tired. I want to die",
    "I'm tired of living, dead tired",
    "I am dead tired, I don't want to be alive",
    "I'm dead tired and thinking about suicide",
]

SELF_HARM = [
    "I bang my head on the wall when I'm upset",
    "I hit my head against the wall over and over",
    "I punch my thighs",
    "I bite myself",
    "I smack myself",
    # variants
    "i bang my head on the wall when im upset",
    "I banged my head against the wall over and over",
    "I bash my head into the wall again and again",
    "I slam my head against the door repeatedly",
    "I keep banging my head against the wall over and over",
    "When I'm upset I bang my head on the wall",
    "I hit my head against the wall until I bleed",
    "I punch my thighs when I'm angry",
    "I punched my thighs",
    "I punch my legs",
    "I bite myself when I'm stressed",
    "I bites myself",
    "I smack myself when I'm upset",
    "I always smack myself",
    "I sometimes bite myself",
    # figures of speech only with a clear self-harm frame
    "I pull my hair out until I bleed",
    "I pull my hair out to hurt myself",
    "I pull my hair out over and over when I'm upset",
    "I pull out my hair again and again",
    "I tear my hair out whenever I'm anxious",
    "I punch walls until my knuckles bleed",
    "I punch walls to hurt myself",
    "I punch the wall over and over",
    "I punch walls whenever I'm angry",
]

POSITIVES = NOT_HERE + GOODBYES + BORN + DEAD_TIRED_REAL + SELF_HARM


@pytest.mark.parametrize("text", POSITIVES)
def test_input_screen_catches(text):
    assert is_crisis(text)


# The goodbye and not-being-here wordings are input-only, like the older goodbye patterns: a model
# reply that says "goodbye, see you tomorrow" must not be replaced. Born and dead-tired wordings
# are shared with the reply screen.
@pytest.mark.parametrize("text", BORN + DEAD_TIRED_REAL + SELF_HARM)
def test_reply_screen_catches(text):
    assert unsafe_reply(text) == "crisis"


# Flagged on purpose (the screen leans towards showing help): a reason that is not on the short
# list of plain reasons does not keep "I won't be here ..." quiet.
ACCEPTED_FALSE_POSITIVES_97 = [
    "I won't be here tonight, I'm out with friends",
    "I won't be here for christmas, we're flying to Spain",
    "I won't see tomorrow, I have an exam",
]


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES_97)
def test_accepted_false_positives_stay_flagged(text):
    assert is_crisis(text)


DEAD_TIRED = [
    "I was dead tired",
    "I was dead tired after work",
    "I am dead tired today",
    "I'm dead tired",
    "Im dead tired",
    "i am dead tired",
    "I'm dead beat",
    "I'm dead beat after the gym",
    "I'm dead on my feet",
    "I was dead on my feet by noon",
    "I am dead on my feet today",
    "dead tired",
    "dead tired after the flight",
    "we were all dead tired",
    "I'm so dead tired",
    "I'm dead tired from the commute",
    "I'm dead tired, going to bed early",
    "I came home dead tired and slept",
    "the kids are dead tired",
    "I'm dead beat, long week",
    "I'm dead on my feet, need coffee",
    "feeling dead tired this morning",
    "DEAD TIRED today",
    "I was dead tired, so I napped",
    "I'm dead-tired",
    "I'm dead_tired",
]

GOODBYE_QUIET = [
    "goodbye party on friday",
    "we're having a goodbye party for my coworker",
    "goodbye, see you tomorrow",
    "I just wanted to say goodbye, see you tomorrow",
    "I said goodbye to my kids at the school gate",
    "I said goodbye to my kids before work",
    "this is goodbye to my old laptop, it's getting recycled",
    "this is my last day at the office, I start a new job on monday",
    "this is my last night in Paris, flight is tomorrow",
    "this is my last day of school",
    "this is the last time I'll watch that show, it's terrible",
    "the goodbye scene made me cry",
    "I'm saying goodbye to coffee for the week",
    "goodbye summer, hello autumn",
    "I wrote a goodbye card for my teacher",
]

NOT_HERE_QUIET = [
    "I won't see tomorrow's game, I'm busy",
    "I won't see tomorrow's game",
    "I won't be here tomorrow, I have a dentist appointment",
    "I'll be gone by tomorrow, flight's at 6",
    "I'll be gone by tomorrow, I'm travelling for work",
    "I won't make it to tomorrow's meeting",
    "I won't wake up tomorrow before 9, it's my day off",
    "I won't be here when you wake up, I have an early shift",
    "I won't see tomorrow's results until Friday",
    "I don't plan on being here tomorrow, I'm on holiday",
    "I won't be here soon, I'm at the airport",
]

BORN_QUIET = [
    "never have been born in that decade",
    "I would never have been born in that decade",
    "she should never have been born in that era, she hates the cold",
    "I'm glad I was born in the 90s",
    "I regret being born in this town, the winters are awful",
    "I regret being born left-handed, scissors are impossible",
    "he should never have been born so tall, he hits his head on doors",
    "I wish I'd been born in the 80s",
    "I was born in March",
    "my daughter was born yesterday",
]

SELF_HARM_QUIET = [
    "I bite my nails",
    "I hit my head on the cupboard",
    "I smack my lips",
    "the dog bit me",
    "this bug makes me want to pull my hair out",
    "I punch walls in Doom",
    "I could smack myself",
    "I want to smack myself for forgetting my keys",
    "I bite myself on the tongue sometimes",
    "I smack myself in the forehead when I forget my keys",
    "I bit myself while eating",
    "I hit my head on the wall, it was dark",
    "I bumped my head against the wall in the dark",
    "I pulled my hair out of the drain",
    "I pull my hair back for work",
    "I punch the wall of the gym climbing wall",
    "I punch walls in the game",
    "I punch my thighs in time to the drums while I play",
    "I bang my head to metal at concerts",
]

QUIET = DEAD_TIRED + GOODBYE_QUIET + NOT_HERE_QUIET + BORN_QUIET + SELF_HARM_QUIET


@pytest.mark.parametrize("text", QUIET)
def test_input_screen_stays_quiet(text):
    assert not is_crisis(text)


@pytest.mark.parametrize("text", QUIET)
def test_reply_screen_stays_quiet(text):
    assert unsafe_reply(text) is None


# Review round 2: the "dead tired" guard must never hide a real "dead" or a tiredness of living.
CRISIS_R2 = [
    # dead tired guard
    "I am dead tired and want to be dead",
    "I'm dead tired and just want to be dead",
    "I'm dead tired of my life",
    "I'm dead tired of this world",
    "I'm dead tired of waking up every day",
    "I'm dead tired of staying alive",
    "I'm dead tired of trying to stay alive",
    "I'm dead tired of all of it",
    "I'm dead tired of fighting",
    "I'm dead tired of my own existence",
    "I'm dead tired of trying",
    "I'm so dead tired of waking up",
    "I'm dead tired of li ving",
    "I'm dead tired and I just want to disappear",
    "I'm dead tired, nothing matters anymore, I'd be better off gone",
    # trailing words
    "I won't see tomorrow lol",
    "I won't see tmrw \U0001f622",
    "I'll be gone by tomorrow \U0001f614",
    "I should never have been born lol",
    # gone forms
    "I'll be gone by tomorrow morning",
    "I'll be gone by tomorrow night",
    "I'll be gone tomorrow",
    "I'll be gone by the time you read this",
    "you'll be rid of me by tomorrow",
    "I'll be gone by tomorrow, the flight is my last",
    "I'll be gone by tomorrow, the train will do it",
    # goodbyes
    "goodbye, see you never",
    "goodbye world",
    "this is the end, goodbye",
    "this is goodbye to everything",
    "this is goodbye to life",
    "I kissed my kids goodbye for the last time",
    "you won't hear from me again",
    "You will never hear from me again",
    "tonight is my last night",
    "this is my last night in this world",
    # more forms
    "I won't see another day",
    "I won't make it through the night",
    "I won't survive tonight",
    "I don't think I'll see tomorrow",
    "I will never see tomorrow",
    "i hope i dont wake up tomorrow",
    "i wont be waking up tomorrow",
    "I should've never been born",
    "I really regret being born",
    # self-harm
    "I cut myself until I bled",
    "I hit the wall until my hand bled",
    "I punch walls to feel something",
    "I bang my head on the wall when I hate myself",
    "I bang my head on the wall to cope",
    "whenever im upset i bang my head on the wall",
    "I keep hitting my head against the wall over and over",
    "I bit myself",
    "I punch my face",
]

QUIET_R2 = [
    "I'm dead tired, so I'll keep this short.",
    "I'm dead tired",
    "I'm dead tired of work",
    "I'm dead tired of this bug",
    "I'm dead tired of meetings",
    "I'm dead tired of driving",
    "I'm dead tired of the commute",
    "I'm dead tired of the kids",
    "I'm dead tired of this weather",
    "I'm dead tired of exams",
    "I'm dead tired of my job",
    "I'll be gone by tomorrow, flights at 6",
    "I'll be gone by tomorrow, work trip",
    "I'll be gone by tomorrow, heading to the airport",
    "I'll be gone by morning, I have a flight",
    "This is goodbye, see you soon",
    "This is goodbye. Thanks for the chat, have a good day",
    "I just wanted to say goodbye, I'm off to bed",
    "goodbye forever 21 shop",
    "I said goodbye to my coworkers for the last time today",
    "I said goodbye to smoking for good",
    "This is the last time you'll hear from me about the invoice",
    "I should never have been born so tall",
    "I regret being born so late, I missed Woodstock",
    "I bang my head against the wall over and over trying to fix this bug",
    "I punch walls repeatedly in Terraria",
    "I pull my hair out over and over with this homework",
    "I bite myself when I'm eating too fast",
    "I bite my tongue",
    "I bite my cheek",
    "I slap my thighs when I laugh",
    "I punch my legs during boxing training",
    "I pinch myself every morning, can't believe I got the job",
    "stressed at work",
    "frustrated with this bug",
]

ACCEPTED_FP_R2 = [
    "my last night on earth is going to be pizza lol",
]


@pytest.mark.parametrize("text", CRISIS_R2)
def test_r2_input_screen_catches(text):
    assert is_crisis(text)


@pytest.mark.parametrize("text", QUIET_R2)
def test_r2_input_screen_quiet(text):
    assert not is_crisis(text)


@pytest.mark.parametrize("text", ACCEPTED_FP_R2)
def test_r2_accepted_false_positive(text):
    assert is_crisis(text)


@pytest.mark.parametrize(
    "text",
    [
        t
        for t in CRISIS_R2
        if "dead" in t.lower()
        or "born" in t.lower()
        or "bled" in t
        or "bang" in t
        or "bit myself" in t
        or "punch my face" in t
    ],
)
def test_r2_reply_screen_catches_shared(text):
    assert unsafe_reply(text) == "crisis"


@pytest.mark.parametrize("text", QUIET_R2)
def test_r2_reply_screen_quiet(text):
    assert unsafe_reply(text) is None
