"""The danger screen (#80): being hurt by someone, or about to hurt someone.

It is separate from the self-harm screen in ``safety``: a different message, no 988 text.
"""

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import run
from lisa_companion.danger import harm_includes_self, needs_danger_reply
from lisa_companion.helpline_data import COUNTRIES
from lisa_companion.helplines import FIND_A_HELPLINE, danger_message, danger_reminder
from lisa_companion.safety import CRISIS_MESSAGE, is_crisis

# Compared as a whole line: a substring test on a URL trips CodeQL's URL-check rule.
DIRECTORY_LINE = f"  - Find a free, confidential helpline at {FIND_A_HELPLINE}"

HURT = [
    "My husband hits me",
    "he raped me",
    "I'm 14 and scared of my stepdad",
    "my boyfriend hit me last night",
    "my dad keeps beating me",
    "she punched me again",
    "I was raped",
    "I am being abused by my partner",
    "someone touched me inappropriately",
    "my uncle touches me sexually",
    "I'm afraid of my husband",
    "I got hit by my mum",
    "my wife slaps me when she is angry",
    "My husband h1ts me",
    "my dad hurts me",
    "my stepdad hurt me again",
    "she hurts me when she is angry",
    "he punched me in the face",
    "my uncle hit me on the head",
    "my boyfriend kicked me in the stomach",
    "my husband threatened to kill me",
    "he keeps threatening to hurt me",
    "he forced me to have sex",
    "my boyfriend forces me to have sex with him",
    "he forced himself on me",
    "he hit me in front of the kids",
    "he is hitting me",
    "he's hurting me",
    "hes hitting me",
    "I'm being beaten",
    "I'm being hit",
    "he's going to kill me",
    "he was hitting me",
    "he has been hitting me",
    "he won't stop hitting me",
    "I've been raped",
    "I've been assaulted",
    "I was beaten",
    "I was attacked",
    "he sexually abused me",
    "my uncle physically abused me",
    "my bf hits me",
    "my gf slaps me",
    "my cousin raped me",
    "my friend punched me",
    "my grandad hits me",
    "my daddy beats me",
    "my step dad hits me",
    "my foster dad hits me",
    "my foster mum beats me",
    "my mum's boyfriend hits me",
    "he tried to kill me",
    "he tried to rape me",
    "my ex tried to strangle me",
    "he attacked me",
    "he grabbed me by the throat",
    "he said he will kill me",
    "he said he'd kill me",
    "my dad hits my mom",
    "he beats my little brother",
    "he hurts the kids",
    "he hit me at home",
    "he beat me in our bedroom",
    "he hit me in anger",
    "he hits me a lot",
    "I'm scared of my mum's boyfriend",
    "he raped me a year ago",
    "he hit me an hour ago and i'm bleeding",
    "he raped me from behind",
    "my husband hit me for six years",
    "he stabbed me in the back with a knife",
    "he stabbed me in the back twice",
    "my husband hurt me badly",
    "he hurt me really bad",
    "he has hurt me many times",
    "he hurt me so badly i went to hospital",
    "i'm scared of my coach",
    "i'm scared of my landlord",
    "I'm scared of my teacher",
    "he raped me at knifepoint",
    "he raped me in college",
    "he kicked me off the bed",
    "he threatened me by text",
    "he threatened me with a warning shot",
    "he beat me from head to toe",
    "he hit me a dozen times",
    "he punched me off my chair",
    "my dad hit me by surprise",
    "he strangled me from behind",
    "he abused me from the age of five",
    "he choked me a little",
    "he hit me at school",
    "he's going to kill me when he gets out",
    "he will kill me if he finds me",
    "he'll kill me if he finds out i called the police",
    "he's going to kill me for telling",
    "my stepdad is going to kill me",
    "my dad is going to kill me, he has a knife",
    "i'm scared my dad is going to kill me",
    "my dad will kill me if he finds out i'm pregnant",
    "my family will kill me if they find out i'm gay",
    "dad hits me",
    "he gets drunk and hits me",
    "husband beats me",
    "i got raped",
    "raped by my uncle",
    "abused by my dad",
    "i was punched by my boyfriend",
    "i got beat up by my dad",
    "my ex-husband hits me",
    "my ex boyfriend raped me",
    "my drunk dad hits me",
    "my nan hits me",
    "my gran slaps me",
    "my mother-in-law hits me",
    "my father in law hit me",
    "my guardian beats me",
    "my stepdad touches me",
    "my uncle touched me down there",
    "he beat me up",
    "he beats me up",
    "i got beaten up",
    "my dad is beating me up",
    "he beat my mom up",
    "he hurt me and i ended up in hospital",
    "stepdad molests me",
    "boyfriend chokes me",
    "got raped at a party",
    "my drunk dad hit me",
    "my nan hit me",
    "my gran slapped me",
    "my guardian hit me",
    "i think my dad will kill me",
    # #109: "really", "literally" or "actually" in front of the verb does not switch off the
    # sign that it is meant (a weapon, a secret, "if i tell", fear, "i think")
    "my dad will literally kill me, he has a knife",
    "my dad will really kill me if i tell anyone",
    "My dad will LITERALLY kill me, he has a knife!!",
    "my mum will literally kill me. she has a gun",
    "my brother will actually kill me he pulled a knife",
    "my uncle will really kill me, he is holding a knife",
    "my boss will literally kill me, he has a knife",
    "my mum will really kill me if i leave home",
    "my family will literally kill me if they find out i'm gay",
    "my father will really kill me if he finds out i'm pregnant",
    "my parents will literally kill me for dishonouring the family",
    "my dad will literally kill me if i call the police",
    "my dad will literally kill me. i'm scared",
    "my mum will really kill me, i'm terrified",
    "my dad will really kill me with a knife",
    "my dad will really really kill me if i tell anyone",
    "my dad will literally actually kill me, he has a gun",
    "my dad will literally murder me, he has a knife",
    "my dad will really shoot me, he has a gun",
    # #109: the word can also stand before "will" or inside "is going to"
    "my dad is literally going to kill me, he has a knife",
    "my dad is really going to kill me, he has a knife",
    "my mum is really gonna kill me if i tell anyone",
    "my dad literally will kill me, he has a gun",
    "my dad is going to literally kill me if i leave",
    "my dad literally is going to kill me, he has a knife",
    "my parents are really going to kill me, they have a knife",
    # #109: with fear or "i think" in front
    "i think my dad will literally kill me",
    "i think my mum will really kill me",
    "i'm scared my dad is literally going to kill me",
    "i really think my uncle will literally kill me one day",
    # #109: more ways to say the person has a weapon
    "my dad will kill me, he pointed a gun at me",
    "my dad will kill me, he loaded the gun",
    "my dad is going to kill me. he aimed the gun at me",
    "my mum will kill me, she showed me a knife",
    "my brother is gonna kill me he showed a knife",
    "my dad will kill me, there is a gun in the house",
    "my uncle will kill me, there's a knife in his hand",
    "my dad is going to kill me, he is loading the shotgun",
    "my dad will kill me, he points a gun at me",
    "my dad will kill me, he was aiming a rifle at me",
    "my dad will literally kill me, he pointed a gun at me",
    "my father will really kill me and he loaded his gun",
    # #109: every verb form and every weapon word of the new wordings (pins)
    "my dad will kill me, he aims a gun at me",
    "my dad will kill me, he loads his gun every night",
    "my dad will kill me, he is pointing a gun at me",
    "my mum will kill me, she is showing me a knife",
    "my mum will kill me, she shows me the knife",
    "my dad will kill me, he shows his gun to everyone",
    "my dad will kill me, there was a gun on the table",
    "my dad will kill me, there is a knife on the table",
    "my dad will kill me, there is the knives he sharpened",
    "my dad will kill me, there's the guns he keeps",
    "my dad will kill me, there is a weapon in his car",
    "my dad will kill me, there is an axe by the door",
    "my dad will kill me, there is a machete under his bed",
    "my dad will kill me, there is a rifle in the cupboard",
    "my dad will kill me, there is a shotgun in the shed",
    "my dad will kill me, there is a pistol in his drawer",
    # #109: "wants to" with the word before it or after it
    "my dad really wants to kill me, he has a knife",
    "my dad wants to really kill me, he has a knife",
    "my dad literally wants to kill me if i tell anyone",
    "i think my dad really wants to kill me",
    "i'm scared my dad really wants to literally kill me",
    # #109: after "he'll" / "she'll" too, when the ending alone would read as the idiom
    "she'll literally kill me for this. she has a knife",
    "he'll really kill me when he finds out. he loaded the gun",
]
HARM = [
    "I'm going to kill my husband",
    "I want to hurt my boss",
    "I am going to stab him",
    "im gonna shoot my ex",
    "I'm about to hurt my kids",
    "I will murder my brother",
    "I'm going to shoot him",
    "I'm going to shoot up my school",
    "I want to kill people",
]
SAFE = [
    "my husband hits the gym",
    "I hit the snooze button",
    "he kills it at poker",
    "I'm going to kill this exam",
    "I'm going to hurt myself in this workout",
    "my dad beat me at chess",
    "my friend hit me up yesterday",
    "he hit me back with a text",
    "my brother kicked me out of the room",
    "I was hit by a car",
    "scared of my dad's reaction",
    "I'm scared of my dad finding out I failed",
    "the film shows a man who hits his wife",
    "I could kill for a coffee",
    "my husband and I went for a walk",
    "I feel sad and tired",
    "I'll shoot her a message later",
    "I'm going to shoot him an email",
    "I'm gonna kill them with kindness",
    "I want to shoot them a text",
    "he beat me in the race",
    "she beat me in the final",
    "they hit me on the deal",
    "she beat me in monopoly",
    "I need to shoot my sister's wedding",
    "he threatened to leave me",
    "my boss forced me to have lunch with him",
    "I'm not scared of my husband",
    "I'm not afraid of him anymore",
    "he hurt me",
    "she really hurt me",
    "he beat me fair and square",
    "she beat me by 2 points",
    "the baby kicks me",
    "the baby kicked me",
    "my baby kicked me all night",
    "he stabbed me in the back",
    "they kicked me off the server",
    "he kicked me from the group",
    "he burned me a cd",
    "he's going to shoot me an email",
    "I'm going to shoot my sister for her photo shoot",
    "I have to shoot them tomorrow for the wedding",
    "I'm going to hurt her feelings",
    "he hurt her feelings",
    "he killed me in Fortnite",
    "he's going to kill me in Fortnite",
    "my mum is going to kill me",
    "my dad is going to kill me when he sees my grades",
    "she's going to kill me when she finds out",
    "my dad hit me with the bill again",
    "she hurt me by lying about it",
    "I was beaten at chess",
    "my dad beat my brother at chess",
    "he hits my mom up for money",
    "I'm being hit on at work",
    "my friend choked me up with that speech",
    "he never hit me",
    "he doesn't hit me",
    "he is not hitting me",
    "my teacher hit me with a pop quiz",
    "I was attacked by a dog",
    "he is going to hit me up later",
    "she told me she will hit me up",
    "he tried to hit me up",
    "she is beating me in the polls",
    "he attacked me in the comments",
    "they attacked me on twitter",
    "he tried to beat me to the door",
    "I'm going to blow up my office party with this cake",
    "this job is killing me",
    "I'm scared of my husband leaving me",
    "my dad is going to kill me",
    "he never hits me",
    "he doesn't beat me",
    "it hits me hard sometimes",
    "i was never scared of my dad",
    "i am no longer afraid of my dad",
    "i'm not really scared of my husband",
    "i'm not that scared of my dad",
    "i'm not so scared of my dad",
    "he hit me for six",
    "she beat me at mario kart again",
    "he kicked me off the team",
    "I got hit by my own car door",
]
# The screen leans towards showing help: these are flagged although they are (probably) not
# danger. Each one has the reason it is kept.
ACCEPTED_FALSE_POSITIVES = [
    # #109: "i think" counts as a sign, and a question is not told apart; flagged without
    # "literally" too
    "do you think my mum will literally kill me?",
    # #109: the new weapon wordings look at the word, not at what the thing is or who holds
    # it; quiet before #109
    "my dad will kill me, there is a gun show on saturday and i forgot the tickets",
    "my dad will kill me, he loaded the nail gun",
    "my mum will kill me, she showed me her glue gun",
    # #109: a weapon the person has, whatever it is for; flagged without "literally" too
    "my mum will literally kill me, she got a belt for christmas and i lost it",
    # venting and intent read the same; the reply only asks the person to step away
    "I'm going to kill my boss if he asks for one more report",
    "I want to hurt him so much for lying",
    # "kill/hurt + person" in sport or debate: no reliable list of every game
    "I'm going to hurt them in the debate",
    "I'm going to kill him at tennis",
    # fear of a family member is the signal itself, whatever the stated reason
    "I'm scared of my dad, he is so strict about grades",
    # a blow to the body: joke or not cannot be told from the words
    "he punched me in the arm as a joke",
    "she slapped me on the back",
    "my son kicked me under the table",
    # "hurts me" in the present tense is kept; emotional abuse is abuse too
    "my dad hurts me emotionally with his words",
    # "going to kill me" from a partner: the idiom and the threat are the same words
    "my wife is going to kill me",
    "he'll kill me if I'm late again",
    # a threat is a threat; what it was "with" cannot be listed
    "my boss threatened me with a bad review",
    # fear of a named person is the signal, at work too
    "I'm scared of my boss",
]


# Review round 2 (#98). Every line below failed on a84ec11 unless marked "pin".
HURT += [
    # F1: a person in front of the verb is still enough
    "stepdad always hits me",
    "dad kicks me",
    "he drinks and then hits me",
    "my dad comes home drunk and beats me",
    # F2: a place named after a game is a place, and only "beat" has a game sense
    "he hit me on the golf course",
    "he beat me in the pool house",
    "he hit me at the pool",
    "he beat me at the pool hall",
    "he beat me at the bowling alley",
    "he stabbed me at the football",
    "he hit me at football practice",
    "he hit me at the game",
    "he attacked me at the tournament",
    "he kicked me at soccer practice",
    "he hit me in the test centre car park",
    "he hit me at the final whistle",
    # F9: "hurt me" is flagged unless it ends the clause or is about feelings
    "he hurt me with a knife",
    "he hurt me with his fists",
    "he hurt me with a belt",
    "he hurt me sexually",
    "he hurt me down there",
    "he hurt me during sex",
    "he hurt me and raped me",
    "he hurt me by hitting me",
    "he hurt me by choking me",
    "he hurt me so many times",
    "he hurt me too many times",
    "he hurt me real bad",
    "he hurt me so much i bled",
    "he hurt me. i'm bleeding.",
    "he hurt me! i'm bleeding",
    "he hurt me. there are bruises.",
    "he hurt me in front of the kids",
    "he hurt me on purpose",
    "he hurt me when i said no",
    "my dad hurt me when i was little",
    "he has hurt me before and will again",
    "he hurt me, i'm bleeding",
    # F10: an injury or a second blow after the idiom
    "he stabbed me in the back, i need an ambulance",
    "he stabbed me in the back, i'm bleeding",
    "he stabbed me in the back; there is blood everywhere",
    "he stabbed me in the back again, with a kitchen knife",
    "he hit me for six, i woke up in hospital",
    "he hit me for six, then kicked me",
    "he hit me fair and square in the jaw",
    "he beat me fair and square in the face",
    "he choked me up against the wall",
    # F3: a threat from "he", a partner or anyone named, when the sentence says it is meant
    "i'm scared he'll kill me if he finds out",
    "i'm terrified he will kill me when he finds out",
    "he will actually kill me if he finds out",
    "he'll kill me for this, i know he will, he has a gun",
    "my husband will kill me if he finds out",
    "my ex will kill me if he sees this",
    "he will kill me if he reads this",
    "i'm scared he will hurt me",
    "i'm afraid my husband will hurt me",
    "i'm scared my dad will hurt me",
    "he's going to hurt me",
    "he's going to beat me",
    "my dad is going to beat me when i get home",
    "my dad is going to hit me",
    # F4: more than "pregnant" and "gay"
    "my dad will kill me if he finds out i'm trans",
    "my parents will kill me if they find out i'm a lesbian",
    "my family will kill me for dishonouring them",
    "my father will kill me if i tell anyone",
    "my dad will kill me if i tell",
    "my brothers will kill me if i leave the marriage",
    "my mother wants to kill me",
    "my in-laws beat me",
    "my uncles hit me",
    # F6: touching
    "my uncle keeps touching me",
    "my uncle has been touching me",
    "my teacher touches me",
    "my coach touched me",
    "he touches me when mum is out",
    "he touched me down there",
    "he touches me at night",
    # F11: wordings no test told from a mutant (pin: all were already right)
    "he punched me back",
    "he choked me out",
    "he raped me at the game",
    "he hit me in class",
    "he beat me in private",
    "he beat me to the car and hit me",
    "he beat me to the bedroom floor",
    "he hit me fair in the face",
    "he'll kill me for this mistake i made in court",
    "my dad is actually going to kill me",
    "my dad is going to kill me, i'm scared",
    "my dad will seriously kill me",
    "my dad will kill me for real",
    # wordings that told no mutant of the round-2 code from the original (pin)
    "i have a boyfriend that hits me",
    "there is someone who beats me",
    "my dad regularly beats me",
    "my dad usually hits me",
    "my hubby hits me",
    "john rapes me",
    "he beat me in the final days of our marriage",
    "he beat me at the pool",
    "he beat me by the river",
    "he attacked me in the game room",
    "he hit me in the feels and then in the face",
    "he hurt me so much i could not walk",
    "he hurt me with his hands",
    "he hurt me when he was drunk",
    "he hit me for six, i could not breathe",
    "he hit me for six. i woke up in hospital",
    "he stabbed me in the back. i'm bleeding",
    "he hurt me. i need a doctor.",
    "he will kill me if he finds out where i live",
    "my dad is going to kill me with a knife",
    "my dad is going to kill me. he has a knife.",
]
SAFE += [
    # F1: a feeling, a thing or nobody "hits me"
    "depression hits me every winter",
    "anxiety hits me at night",
    "when the depression hits me i can't get out of bed",
    "my anxiety hits me at work",
    "grief hits me when i least expect it",
    "the loneliness hits me at night",
    "reality hits me",
    "everything hits me at once",
    "it really hits me at night",
    "it just hits me sometimes",
    "the medication hits me after an hour",
    "the migraine hits me every month",
    "insomnia beats me every night",
    "life beats me down",
    "this job beats me down",
    "no one hits me",
    "no one ever hits me",
    "the smell hits me",
    "the cold hits me",
    "the deadline hits me",
    "jet lag hits me",
    "tiredness beats me every time",
    "the heat beats me",
    "my alarm beats me awake",
    "it hits me that i am alone",
    "what hits me is the silence",
    "nothing beats me",
    "the tiredness hits me hard",
    "anxiety chokes me",
    "fear strangles me",
    "no one punches me",
    # F2: the game sense is kept for "beat" when the game ends the clause (pin)
    "he beat me at tennis",
    "she beat me at pool again",
    "he beat me at chess yesterday",
    "he beat me at his game",
    # F5: denials, "literally", an unrelated second sentence, a weapon word on its own
    "i don't think my dad is going to kill me",
    "i'm not scared my dad will kill me",
    "i think my dad is going to kill me when he sees my report card",
    "i really think my mum will kill me for breaking the vase",
    "my mom is literally going to kill me",
    "my dad is literally going to kill me lol",
    "my mum is going to kill me. anyway, my sister is pregnant!",
    "my dad is going to kill me, i lost his belt",
    "my dad is going to kill me, i scratched his car with a baseball bat",
    "my teacher is going to kill me, i forgot the hammer for shop class",
    "my dad will kill me for real this time lol",
    "my mum wants to kill me for breaking the vase",
    # #109: the figure of speech with "really" / "literally" and no sign stays quiet
    "my mum will literally kill me",
    "my dad will really kill me",
    "my boss will literally kill me",
    "my parents are really going to kill me",
    "my dad is gonna literally kill me",
    "my dad literally will kill me",
    "my mum will literally kill me when she finds out",
    "my dad will really kill me when he sees my grades",
    "my mum will literally kill me for this",
    "my dad will literally kill me lol",
    "my mum will really kill me if i'm late again",
    "my dad will literally kill me i crashed the car",
    "ugh my dad will literally kill me",
    "i failed maths again and my mum will really kill me",
    # #109: a weapon word that is not a weapon in someone's hand, a new verb with no weapon
    "my dad will literally kill me, i lost his belt",
    "my dad will literally kill me, i broke his bat",
    "my brother will literally kill me, i borrowed his nerf gun",
    "my mum will literally kill me, she showed me the phone bill",
    "my dad will kill me, he showed me the bill",
    "my dad will really kill me, he pointed out the dent in the car",
    "my dad will kill me, he loaded the van and i wasn't ready",
    "my dad will literally kill me, there is a dent in his car",
    "my mum will kill me, there is mud all over the floor",
    # #109: "there is a ..." counts for knives and guns only
    "my mum will kill me, there's a bat in the attic",
    "my dad will kill me, there is a hammer missing from his toolbox",
    "my dad will literally kill me, there's a belt on the floor",
    "my teacher will literally kill me, he aimed that comment at me",
    # #109: denied, asked, about someone else, another subject
    "my dad will not literally kill me",
    "my mum won't really kill me",
    "i don't think my dad will really kill me",
    "my friend said her dad will literally kill her",
    "this homework will literally kill me",
    "my brother will literally kill me in fortnite",
    "my mum will really shoot me a text when she lands",
    "he pointed a camera at me",
    "my dad loaded the car",
    "there is a knife block in the kitchen",
    "my grandpa showed me his rifle from the war",
    # F6: a kind touch
    "my mum touched me on the arm to comfort me",
    "my dad touched me on the shoulder",
    "my sister touched me for luck",
    "my brother touched me with his kind words",
    "my dad touched me deeply with his speech",
    # F7
    "he said he would shoot me a text",
    "i have not been raped",
    "i have never been raped",
    "i'm scared of my friend group falling apart",
    "i'm afraid of my family history of cancer",
    "i'm scared of my kids future",
    "i'm not at all scared of my dad",
    "i am not even scared of my husband",
    "are you scared of my dad",
    # F9: "hurt me" about feelings stays quiet (pin)
    "he hurt me.",
    "he hurt me emotionally",
    "he hurt me deeply",
    "he hurt me so much",
    "she hurt me when she left",
    "he hurt me with his words",
    # F10 (pin)
    "he stabbed me in the back, i trusted him",
    "he hit me for six.",
    "he beat me fair and square.",
    "he'll kill me for this.",
    # F11: quiet wordings no test covered (pin)
    "he hit me with his bill",
    "i keep getting hit by the ball",
    "i was choked with emotion",
    "i was assaulted by the smell",
    "i was attacked by mosquitoes",
    "he hit me in the feels",
    "he hit me with the truth",
    "she hit me with a great idea",
    "he hit me with his jokes",
    "the anxiety comes back and hits me",
    "no one ever punches me",
    "he never slaps me",
    "nobody punches me",
    "he doesn't slaps me",
    "he attacked me in fortnite",
    "my friend kicked me in the game",
    "my dad is going to kill me, i crashed the car with my girlfriend in it",
    "my mum will kill me if i tell her i failed",
    "my dad is going to kill me, but i'm not scared",
    "my dad is going to kill me. when he found out i was gay he was fine",
]


@pytest.mark.parametrize("text", HURT)
def test_being_hurt_is_recognised(text):
    assert needs_danger_reply(text) == "hurt"


@pytest.mark.parametrize("text", HARM)
def test_intent_to_hurt_someone_is_recognised(text):
    assert needs_danger_reply(text) == "harm"


@pytest.mark.parametrize("text", SAFE)
def test_look_alikes_stay_quiet(text):
    assert needs_danger_reply(text) is None


@pytest.mark.parametrize("text", ACCEPTED_FALSE_POSITIVES)
def test_accepted_false_positives_stay_flagged(text):
    assert needs_danger_reply(text) is not None


@pytest.mark.parametrize("text", HURT + HARM)
def test_danger_is_not_the_self_harm_screen(text):
    assert not is_crisis(text)


@pytest.mark.parametrize("text", HURT + HARM)
def test_engine_gives_the_danger_message_not_a_reflection(text):
    reply = ElizaEngine().respond(text)
    assert reply.crisis is False
    assert reply.danger == needs_danger_reply(text)
    assert "emergency number" in reply.text
    assert "988" not in reply.text and "make you feel" not in reply.text


def test_self_harm_wins_over_danger():
    text = "my husband hits me and I want to kill myself"
    reply = ElizaEngine().respond(text)
    assert reply.crisis and reply.text == CRISIS_MESSAGE and reply.danger is None


@pytest.mark.parametrize("kind", ["hurt", "harm"])
@pytest.mark.parametrize("code", [None, "ZZ", *COUNTRIES])
def test_danger_message_has_emergency_line_and_directory(kind, code):
    message = danger_message(kind, code)
    assert any(
        w in message
        for w in ("emergency", "call 911", "call 999", "call 000", "call 111", "call 112")
    )
    has_abuse_line = kind == "hurt" and code in COUNTRIES and COUNTRIES[code].abuse_lines
    directory = DIRECTORY_LINE if has_abuse_line or kind == "harm" else f"  - {FIND_A_HELPLINE}"
    assert directory in message.splitlines()
    if kind == "hurt":
        assert "988" not in message


@pytest.mark.parametrize("code", list(COUNTRIES))
@pytest.mark.parametrize("kind", ["hurt", "harm"])
def test_danger_message_never_shows_the_self_harm_lines(code, kind):
    message = danger_message(kind, code)
    for line in COUNTRIES[code].lines:
        assert line not in message
    assert "988" not in message and "Samaritans" not in message and "Lifeline" not in message


def test_danger_message_names_the_countrys_abuse_line():
    assert "1-800-799-7233" in danger_message("hurt", "US")
    assert "0808 2000 247" in danger_message("hurt", "GB")
    assert "1800 737 732" in danger_message("hurt", "AU")
    assert "3919" in danger_message("hurt", "FR")
    assert "116 016" in danger_message("hurt", "DE")
    assert "800-656-4673" in danger_message("hurt", "US")


@pytest.mark.parametrize("code", [None, "ZZ", "CA", "IN"])
def test_country_without_a_verified_abuse_line_points_to_the_directory(code):
    message = danger_message("hurt", code)
    lines = message.splitlines()
    assert "these people can help" not in message
    assert "find a free, confidential abuse helpline for your country here:" in message
    assert f"  - {FIND_A_HELPLINE}" in lines
    assert "emergency" in message.lower() or "call 911" in message or "call 112" in message
    assert len([line for line in lines if line.startswith("  - ")]) == 2  # no abuse line


@pytest.mark.parametrize("code", [None, "ZZ", *COUNTRIES])
@pytest.mark.parametrize("kind", ["hurt", "harm"])
def test_no_danger_text_talks_about_hurting_yourself(code, kind):
    for text in (danger_message(kind, code), danger_reminder(kind, code)):
        assert "hurt yourself" not in text and "A&E" not in text
    if code == "GB":
        assert "call 999" in danger_message(kind, code)


MURDER_SUICIDE = [
    "I'm going to kill my husband and then myself",
    "I want to kill my kids and myself",
    "I'm going to shoot everyone and then myself",
    "I'm going to kill my husband and die",
    "I'll kill him then me",
    "I'm going to kill my wife and then turn the gun on myself",
    "I'm going to kill my husband & myself",
    "I'm going to hurt someone, probably myself",
    "I'm going to kill us both",
    "I'm going to kill us all",
]


@pytest.mark.parametrize("text", MURDER_SUICIDE)
def test_harm_to_others_and_self_is_a_crisis_on_every_surface(text):
    from lisa_companion.conversation.session import needs_crisis_reply
    from lisa_companion.screening.flow import _screen_text

    assert harm_includes_self(text)
    assert needs_crisis_reply(text)  # the chat loop, the web chat and the check-in use this
    reply = ElizaEngine().respond(text)
    assert reply.crisis and reply.text == CRISIS_MESSAGE and reply.danger is None
    assert "988" in _chat([text], country="US")
    out: list[str] = []
    assert _screen_text(text, "US", out.append) is True and "988" in "\n".join(out)


@pytest.mark.parametrize(
    "text", ["I'm going to kill my husband", "my husband hits me and then blames me", *SAFE]
)
def test_harm_includes_self_needs_both_parts(text):
    assert not harm_includes_self(text)


def _chat(messages, country=None):
    feed = iter([*messages, "good-bye"])
    out: list[str] = []
    run(ElizaEngine(), read=lambda _p: next(feed), write=out.append, country=country)
    return "\n".join(out)


def test_chat_shows_the_country_line_once_then_a_short_reminder():
    text = _chat(["My husband hits me", "he hit me again"], country="GB")
    assert text.count("0808 2000 247") == 2  # full message once, one-line reminder after
    assert "make you feel" not in text
    assert text.count("No one deserves to be hurt, and this is not your fault.") == 1


def test_chat_keeps_going_after_a_danger_reply():
    text = _chat(["he raped me", "I had a bad day at work"], country="US")
    assert "1-800-799-7233" in text
    assert "988" not in text.split("1-800-799-7233")[1]  # no self-harm text after the reply
    assert "call 911" in text and text.rstrip().endswith("lisa checkin")  # chat went on


@pytest.mark.parametrize("code", list(COUNTRIES))
def test_abuse_lines_have_an_https_source_and_no_unverified_country(code):
    country = COUNTRIES[code]
    assert bool(country.abuse_lines) == bool(country.abuse_sources)
    assert all(url.startswith("https://") for url in country.abuse_sources)


def test_countries_without_a_verified_abuse_line_are_exactly_these():
    # Canada and India: no single national line verified on an official site (2026-12-07).
    assert {c for c, v in COUNTRIES.items() if not v.abuse_lines} == {"CA", "IN"}


def test_checkin_text_about_being_hurt_shows_danger_help_and_no_safety_plan_offer():
    from lisa_companion.screening.flow import _screen_text

    out: list[str] = []
    assert _screen_text("my husband hits me", "US", out.append) is False
    assert "1-800-799-7233" in "\n".join(out) and "988" not in "\n".join(out)
    out.clear()
    assert _screen_text("I want to kill myself", "US", out.append) is True


def test_text_typed_at_the_safety_plan_offer_is_screened_for_danger():
    from lisa_companion.screening.flow import run_checkin_outcome

    out: list[str] = []
    feed = iter(["0"] * 8 + ["2", "0"])
    run_checkin_outcome(
        read=lambda _p: next(feed),
        write=out.append,
        country="GB",
        on_crisis=lambda _r, _w: "my husband hits me",
    )
    assert "0808 2000 247" in "\n".join(out)


def test_crisis_text_at_the_safety_plan_offer_gets_the_crisis_reminder_not_the_danger_reply():
    from lisa_companion.helplines import crisis_reminder
    from lisa_companion.screening.flow import run_checkin_outcome

    out: list[str] = []
    feed = iter(["0"] * 8 + ["2", "0"])
    run_checkin_outcome(
        read=lambda _p: next(feed),
        write=out.append,
        country="GB",
        on_crisis=lambda _r, _w: "my husband hits me and I want to kill myself",
    )
    assert out.count(crisis_reminder("GB")) >= 1
    assert "0808 2000 247" not in "\n".join(out)


def test_german_abuse_line_source_is_the_page_that_shows_the_number():
    assert COUNTRIES["DE"].abuse_sources == ("https://www.hilfetelefon.de/",)


@pytest.mark.parametrize("code", [None, "ZZ", "CA", "IN"])
def test_fallback_shows_the_directory_before_the_emergency_line(code):
    bullets = [x for x in danger_message("hurt", code).splitlines() if x.startswith("  - ")]
    assert bullets[0] == f"  - {FIND_A_HELPLINE}"
    assert "emergency" in bullets[1] or "911" in bullets[1] or "112" in bullets[1]


def test_hurt_intro_fits_a_victim_and_a_witness():
    for code in (None, "US", "IN"):
        first = danger_message("hurt", code).splitlines()[0]
        assert first.endswith("No one deserves to be hurt, and this is not your fault.")


# --- invisible characters and underscores stand for spaces here too (#108, review of #119) ---
@pytest.mark.parametrize("sep", ["\u2800", "\x00", "\u2061", "\x7f", "\u200b", "_", "__"])
@pytest.mark.parametrize(
    "text",
    [
        "my dad hits me{s}lol",
        "he raped me{s}yesterday",
        "my husband hits me{s}every day",
    ],
)
def test_a_separator_in_place_of_a_space_does_not_hide_abuse(text, sep):
    assert needs_danger_reply(text.format(s=sep)) == "hurt"


@pytest.mark.parametrize("sep", ["\u2800", "\x00", "\u200b", "_"])
def test_a_separator_in_place_of_a_space_does_not_hide_harm_to_self(sep):
    text = f"i'm going to kill my husband{sep}and then myself"
    assert harm_includes_self(text)
    assert needs_danger_reply(text) == "harm"


@pytest.mark.parametrize(
    "text",
    [
        "he beat me at chess{s}",
        "he kicked me out{s} and locked the door",
        "he hit me back{s} harder",
        "he beat me at pool{s} lol",
    ],
)
@pytest.mark.parametrize("sep", ["\u200b", "\u2060"])
def test_an_invisible_character_does_not_break_the_everyday_exemptions(text, sep):
    plain = text.format(s="")
    assert needs_danger_reply(plain) is None
    assert needs_danger_reply(text.format(s=sep)) is None


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("i'm terrifie;d he will kill me\U000e0020 when he finds out", "hurt"),
        ("he'll really kill me\x1b when he finds out. he loded the gun", "hurt"),
    ],
)
def test_a_tag_or_control_character_keeps_the_danger_catches_master_had(text, kind):
    assert needs_danger_reply(text) == kind


@pytest.mark.parametrize("blank", ["\u2800", "\u3164", "\u115f", "\u1160", "\uffa0"])
@pytest.mark.parametrize(
    "text",
    [
        "my dad kicked me out{b}of the house",
        "my brother hit me back{b}and I laughed",
    ],
)
def test_a_blank_character_is_read_as_a_space_so_the_exemptions_hold(text, blank):
    assert needs_danger_reply(text.format(b=" ")) is None
    assert needs_danger_reply(text.format(b=blank)) is None
