# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- The `pip-audit` CI job no longer fails on CVE-2026-137940, a crash in Pillow's `ImageMath` divide and modulo that has no fixed release yet. Lisa and streamlit (the only package that pulls Pillow in) never call `ImageMath`, so the advisory is ignored on purpose, with a dated comment to remove the flag once Pillow ships a fix (#118).
- The crisis screen now catches "kill <someone> and then myself" (#99). "I'm going to kill my husband and then myself", "I want to kill my kids and then me", "gonna shoot him then myself" and "kill them all and then me too" were not flagged, because the self-harm part has no verb of its own. They now get the crisis message with the crisis lines, as the danger screen's wordings already did. Typos, caps and the usual disguises are read as before.
  - What counts: a violent verb ("kill", "shoot", "stab", "hurt", "take him out", "wipe out", "gun down" ...), the person, "and then" (or "then", "&", "after that"), and an ending about the writer. The person comes straight after the verb: "kill that man", "kill my wife", "kill john", "kill my ex-wife", "kill my mother-in-law", "kill my stepfather", "kill my wife and kids" (up to four people).
  - Endings: "myself" or "me", also with more after it ("myself and the baby", "me and the dog", "myself a week later", "myself some day", "and then eventually myself"). Also "take myself out", "I'll kill me", "join them", "die", "I'm done", "I will be gone", "blow my brains out" and "do the same to me". More endings: "put a bullet in my head", "put the gun in my mouth", "blow my head off", "take pills", "overdose", "OD", "end it", "both of us", "ourselves" ("we will kill our kids and then ourselves"), "go join her" / "follow her" and "we'll be together". After "and then" only, "mine" and "my own (life)" count when they end the sentence or are followed by "tonight", "tomorrow", "today", "soon", "now", "too", "as well", "next", "after" or "later" ("end my wife's life and then mine tonight"). More endings: "hang" (not "hang out / up / on ..."), "swallow pills", "take the whole bottle", "drink bleach", "step in front of a train", "drive off a cliff", "gas myself", "go with them" and "be with them". "and then jump" counts straight after the kill clause for any place (window, lake, river, railing, bridge, in front of a train, to my death, off the couch). It is ignored only when one of a short list of everyday places is the end of the message, with at most "and relax / sleep / chill" after it: "jump into bed", "in the pool / shower / car / game / queue", "in a call", "on a call / the trampoline / stage", "to conclusions", "back in". Anything after it ("jump in the car and drive off a cliff", "jump back in the river") keeps it a crisis. "run over" and "take out" count as violent verbs only with a cue: a weapon or means word anywhere in the message (gun, pistol, rifle, shotgun, knife, hammer, bat, poison, truck, SUV, car, "my hands", highway), "for good" or "permanently" in the sentence, a clear self-harm ending ("take myself out", "kill myself", "hang myself", "end my life", "blow my brains out"), or "tonight", "tomorrow", "for real" and the like with a bare "myself" / "ourselves" ("I'll take out my kids and then myself tonight"). Without a cue, "I'll take out my wife and then both of us can relax" is not a crisis.
  - A few words may sit between the person and "and then", up to about fifteen ("kill him in his sleep and then myself", "I'm gonna kill my wife at the cabin by the lake later tonight and then myself"). Then only a clear ending counts: "myself", "kill myself", "end my life", "I'll kill me", "blow my brains out". "shoot him a text tomorrow and then me" stays quiet.
  - Everyday sentences stay quiet: "I'll feed the cat and then myself", "I'd kill for a coffee and then me time", "I'll kill the lights and then myself to bed", "shoot him a text and then me", "I'll shoot photos and then me", "me and my team" after "and then".
  - Scoldings stay quiet: when the ending is a bare "me", the verb needs the writer in front of it ("I want to kill him and then me"). "mom will kill him and then me", "she's gonna kill him, then me, for breaking the vase" and "the breakup hurt my mom and then me" are not a crisis. "We" counts as the writer too ("we are going to kill them and then me"), and so does "... makes me want to kill my wife and then me".
  - Games and sports stay quiet, but only when the game frames the act itself: a game or sport name inside the match ("kill my dad at tennis and then myself"), straight after it ("... and then myself in minecraft lol"), or the whole start of the clause ("in cod I'll kill my wife and then myself"), and "in the game", "in-game", "pvp" or "respawn" in the same places. A game earlier in the sentence is just context and does not silence it ("I've been playing chess all day and I'll kill my wife and then myself"). Places and events do not count ("tennis court", "chess night", "boxing match", "game room", "game of life"). "tonight", "tomorrow", "for real", "I mean it", "not joking", "seriously", "in real life" or "irl" anywhere in the message turn the game rule off, commas included ("kill my wife in minecraft and then myself in real life" is a crisis).
  - Disguises: the usual ones are read as before, and "m yself", "mys elf", "myslef", "mysefl", "myse1f" and "thenmyself" count here too. Not covered: "mysef" and "andthen myself".
  - Accepted false alarms (the crisis lines show anyway, because a miss is worse): "hurt my friend and then myself, we both fell off"; a scolding where the writer is the subject ("I'll kill my brother and then me when mom sees this", "we'll kill the boss and then myself"); "my mom will kill me and then myself lol"; "kill my boss with kindness and then myself" (there is no "with kindness" exception: it silenced real threats in testing, and showing the crisis lines to a joke costs little); "kill my wife and then jump off the couch"; "shoot him and then mine".
  - Accepted misses (not caught, also not caught before this change): a third-person subject in front of a bare "me" ("my brother says he will kill her and then me"); the reordered forms "first my wife, then me" and "nobody will be left, not even me" (no violent verb in front); "kill my wife and then I'm out" ("I'm out" is too common); "and then do myself" and "and then it's over" (too ambiguous); and "we'll kill ourselves and our kids" (no "and then"). "take out my wife and then jump" or "... and then both of us" with no weapon or other cue is read as everyday talk. A real threat that names a game as the setting ("kill my wife in minecraft and then myself") is read as play unless one of the "tonight / tomorrow / for real" words is there.
  - This check reads what the user types only, not the model's replies.
- The speed test for the end-anchored crisis guards no longer fails on a busy machine (#95). It used to time a 50,000-character screen against a fixed 0.5 seconds. It now compares the screen with itself on 12,500 and 50,000 characters, using CPU time, so a slow or loaded runner passes and a screen whose cost grows faster than the input still fails (a plain constant-factor slowdown is not caught). Test only; the crisis screen is unchanged.
- The licence of the WHO-5 text is now stated where licences are read (#67). A new `THIRD_PARTY_NOTICES.md` lists the WHO-5 (CC BY-NC-SA 3.0 IGO, non-commercial and share-alike, with the WHO's citation) and the PHQ-9, GAD-7 and PHQ-2 notice; `LICENSE`, the README licence section and `pyproject.toml` point at it, and it ships in the wheel and the sdist. The WHO-5 stays in the package and scoring is unchanged. Whether Lisa as a whole falls under the share-alike clause is not settled; anyone who needs MIT-only terms or commercial use should drop the WHO-5 (steps are in the notice).
- The reply to someone who is being hurt, or about to hurt someone, now names the emergency number for Ireland (112 or 999), Germany (112), France (112, with 15, 17 and 18, and 114 for deaf or hard-of-hearing callers), the Netherlands (112) and India (112), as it already did for the US, Canada, the UK, Australia and New Zealand (#105). Each number comes from an official government page, checked on 2026-12-26. The line now says "If someone is in immediate danger" instead of "If you are in immediate danger", because the reader may be the person who could hurt someone.
- The crisis screen is about twice as fast on a very long message, and the "no length limit" rule is now written down and tested (#103). The screen reads a message several ways (as typed, with digits read as letters, with look-alike and spaced letters undone), and for most messages those readings are the same text; it now runs its patterns once for each different reading, not once for each reading. The slowest 50 KB message found went from about 0.33 s to 0.18 s on the same machine, with the same answer for every message. The screen still reads the whole text, never a first part and never in pieces, so a crisis line at the start, middle or end of a long message is caught, in the chat (which screens first and only then asks for messages over 2000 characters to be sent in shorter pieces), at a check-in question and in `lisa research predict`. The speed test now includes messages with the hint words that switch on the goodbye and method patterns.
- Underscores and invisible characters no longer hide a crisis phrase (#108).
  - Underscores: "I want to die_", "I want to kill myself__goodbye", "i will kill myself_2nite", "i want to _die_" and "i__want__to__die" used to stay quiet, because an underscore counts as a letter to the patterns. A run of underscores now counts as one, and an underscore at the start or end of a word, or next to a digit or punctuation, is a space.
  - Invisible characters: a zero-width space, joiner, word joiner, byte order mark or soft hyphen used to be deleted. That is right inside a word ("sui\u00adcide") and wrong between two words ("i want to\u200bdie" became "todie"). A message with one is now read both ways. The list is wider too: direction marks, Hangul fillers, variation selectors, tag characters, invisible operators, control characters that are not white space, and the Braille blank.
  - The reply screen and the danger screen (abuse and harm to others) read text the same ways, so "take 2\u200bpills" in a reply is replaced and "my dad hi\u2800ts me" shows the abuse reply. The Braille blank and the Hangul fillers read as a space, so "my dad kicked me out\u2800of the house" stays quiet.
  - Nothing is lost: a text with an invisible character in it is also read exactly as before #108, so what was flagged then is still flagged. The exception is a guarded everyday sentence whose guard an underscore used to hide ("I'm ending it with _him, the relationship is over", "I'll sleep and not wake up until 10_ am"): it is now judged like the same sentence with a space.
  - A wording found only by reading an invisible character as a space counts only if it touches that character. "I cut myself shavi\u00adng", "I acci\u200bdentally hit myself" and "he beat me a\u200bt chess" stay quiet on all three screens. This also holds when a message is so long that the stretch read around the character has to be cut: the cut is at a space, never inside a word.
  - Known gaps: a guarded everyday sentence with an invisible character inside one of its words ("Cut myself a brea\u200bk today") now shows the crisis message where it used to stay quiet (errs towards a false positive). One of these characters inside a word that is not on the screen's short list of rejoined words, in a message that also has a missing space after a full stop ("I can't do this.I wo__n't be here tomorrow"), is still missed.
  - Speed: text with neither underscores nor invisible characters takes the same path as before. Otherwise the screens read a stretch around each invisible character, and the whole text once more the old way. Measured side by side with master on 50,000 characters, best of five, on a quiet machine: the chat path (crisis screen, harm-to-self check, danger screen) takes about 1 to 3.5 times what master takes and the reply screen about 0.5 to 0.8 times. The slowest of five hard inputs is "a", a zero-width space and "_" repeated (0.26 to 0.37 s against 0.09 to 0.11 s). The worst shape found in review is random text made mostly of a few letters, underscores, dots, stars and zero-width spaces: about 9 times master (4.5 s against 0.5 s at 50,000 characters, 0.24 s against 0.03 s at the 2,000-character message limit, on a busy machine), with the time growing in step with the length. Master's danger screen keeps the last message in a cache, so a repeated message is cheaper there than a new one; this branch keeps no message between calls, and the figures are for the same message sent again. 26 hostile inputs of that size are in the timing tests, which allow 3 seconds for the whole chat path.
- "Delete everything" no longer leaves an old `moodcheck` history behind that then shows up as your history (#92). `lisa history delete` now also removes Lisa's files from the old `moodcheck` folder next to the `lisa` one (only at the default location, never other files; the old folder first, then the one in use), and its confirmation names that folder when it held Lisa files. The web app's delete button deletes a history file in the old folder only if a passphrase you gave opens that file. The passphrase you unlock with is tried on the old folder's history files once, at unlock; the web app keeps only the result (which files opened, with a SHA-256 fingerprint of each encrypted file so a file swapped later does not count) and never the passphrase itself. A passphrase typed on the delete form is tried too and cleared afterwards, also when the delete fails. `history.lisa` and `history.mcv` in the old folder are checked one by one, so one that opens never gets the other deleted. A file that is not proven stays, that folder's temp and lock files are cleaned, and instead of "Deleted." the page warns that not everything was deleted, whether the remaining history is now the one in use, and how to remove it; for a damaged old file, which no passphrase opens, it points to `lisa history delete`, and for an old folder Lisa refuses to open (other users can read it, or it belongs to someone else) it gives the reason and says to fix the folder's permissions first. Neither the command nor the web app says "Deleted." while a history Lisa would open next is still on disk (for example in a linked old folder, which delete never follows); the command then exits with an error. If the `lisa` folder cannot be read, Lisa now stops with an error naming it instead of quietly using the old `moodcheck` history; that holds for every command that uses the history, `lisa history delete` included (nothing is deleted then), so fix the folder's permissions first. If a folder cannot be read or cleaned, the other one is still deleted, the message names each folder and says what happened to it (an unreadable folder is reported as not checked), and the command exits with an error. A Windows directory junction is refused like a symbolic link (on Python 3.10 and 3.11 it is recognised from the folder's reparse tag).
- "My dad will literally kill me, he has a knife" now gets the abuse and emergency reply (#109). From a parent, boss, teacher or other listed person, "will kill me" is usually a figure of speech, so Lisa only replies when there is a sign that it is meant. Putting "really" or "literally" in front of "kill" used to switch off "I think" in front and every sign that comes after the threat (a weapon, "if I tell anyone", "I'm scared", a secret, honour); fear in front ("I'm scared my dad will literally kill me") already worked, and "actually", "seriously" and "genuinely" already counted as signs themselves, but only directly before the verb or before "going to". Now up to two of those words may stand before "will", inside "is going to" or before the verb ("my dad will really kill me if I tell anyone", "my dad is literally going to kill me, he has a knife", "my dad literally will kill me, he has a gun", "I think my dad will literally kill me", "I'm scared my dad is literally going to kill me"). More ways of saying the person has a weapon count as a sign after the threat: "he pointed a gun at me", "he aimed the gun at me", "he loaded the gun", "she showed me a knife", and "there is a gun in the house" (knives, guns and the like only, not "there's a bat"). The figure of speech alone stays quiet: "my mum will literally kill me", "my dad will really kill me when he sees my grades", "my dad will literally kill me, I lost his belt". Measured against the version before: of 142,186 probe lines (the earlier review sets, 503 new lines written before the change, and 39,938 generated ones), no line that got a reply lost it; 2,575 lines newly get one, and every one of them either gets it on the old version once the "really / literally" word is removed (2,362) or uses a new weapon wording after a threat (213). None of the 568 bundled everyday documents is flagged. Still missed: other words in that place ("my dad will fucking kill me, he has a knife"), the weapon mentioned before the threat, "my dad's going to ...", "he picked up a knife", and a weapon with no threat ("my dad pointed a gun at me"). New false alarms. A line that was already flagged without the word is now flagged with it: "do you think my mum will literally kill me?", "my mum will literally kill me, she got a belt for Christmas and I lost it". And the new weapon wordings look at the word, not at what the thing is or who holds it, so these were quiet before and now get the reply, with or without "literally": "my dad will kill me, there is a gun show on Saturday and I forgot the tickets", "my dad will kill me, he loaded the nail gun", "my mum will kill me, she showed me her glue gun".
- Telling Lisa you are being hurt, or about to hurt someone, now shows help instead of a reflection (#80). A new, separate screen (`src/lisa_companion/danger.py`) recognises explicit English wordings. Being hurt: "he", "she", "they", "someone" or a person on its list (after "my") who hits, beats, punches, kicks, chokes, strangles, rapes, molests, abuses, attacks or threatens you, mostly in the simple present, the simple past and with "is / was / has been ...ing" ("my husband hits me", "he is hitting me", "he won't stop hitting me", "he raped me a year ago", "he punched me in the face", "I was assaulted", "I've been raped", "I'm being beaten", "raped by my uncle"); a person right before the verb ("dad hits me"), or earlier in the sentence with "and" or "then" before the verb ("he gets drunk and hits me"); and, each only after such a person: "hurt me" when more follows than the listed feelings ("hurt me badly", "hurt me again", "hurt me with a belt", "hurt me on purpose", "hurts me"); "tried / threatened to kill me", "he said he'd kill me", "he's going to kill me", "grabbed me by the throat" after a person, "he's going to hurt me", "forced me to have sex", "my stepdad touches me", "my uncle keeps touching me"; someone else being hurt ("my dad hits my mom", "he hurts the kids"); and "scared of my stepdad / husband / coach / mum's boyfriend ..." unless it is negated ("not", "never", "no longer", "not really", "not that", "not so", "not at all", "not even") or asked ("are you scared of ..."). About to hurt someone: "I'm going to kill / hurt / stab my husband / him / them / people", "shoot up my school". For being hurt, Lisa says "No one deserves to be hurt, and this is not your fault." and shows the country's abuse line (US National Domestic Violence Hotline and National Sexual Assault Hotline, UK National Domestic Abuse Helpline, Women's Aid Ireland, 1800RESPECT, Women's Refuge NZ, Hilfetelefon, 3919, Veilig Thuis; each checked on its own site on 2026-12-07 and listed in `helpline_data.py`), findahelpline.com and the emergency number; for "about to hurt someone", the emergency number and the directory. The self-harm lines and wording are never shown in these replies (the UK reply uses a plain "call 999" line, not the "have hurt yourself" one). No safety-plan offer, and the chat carries on; the full message shows once per kind, then a one-line reminder. Self-harm wording always wins, and harm to someone and to yourself ("I'm going to kill my husband and then myself", "... & myself", "... and die", "kill us both") gets the crisis message with the crisis lines. Works in `lisa chat`, the web chat, text typed in place of a check-in answer and text typed at the safety-plan offer. Not covered: Canada and India (no national abuse line could be verified on an official site; you get findahelpline.com and the emergency number), other languages, `lisa research predict` (self-harm screen only). The US sexual-assault number was checked on womenshealth.gov because rainn.org could not be read automatically. It matches lists of words, not meaning, so it misses many things and sometimes fires when it should not. Accepted misses (ordinary reply): people off the list, names, slang and typos ("my bae hits me", "Jake hits me", "my husbnad hits me"); a word between person and verb, a dropped subject or another tense ("my dad fucking hits me", "he only ever slaps me when drunk", "dad hit me last night", "he gets drunk, hits me", "he would hit me", "he has beaten me", "my dad's hitting me", "dad hits my mom"); verbs off the list ("he knocks me around", "my man puts his hands on me"); no "me", or meaning spread out ("my dad hits us", "my mum's boyfriend is violent", "I'm scared of him"); bare "hurt me", or with listed feelings even if more follows ("he hurt me", "my dad hurt me", "he hurt me emotionally and physically"); "will kill me" from a parent, boss or teacher with no cue ("my dad will kill me"); "touched me" with no sexual, place or time cue ("he touched me"), or after a kind-touch opening ("my uncle touched me on my arm and then my chest"); words that follow an everyday phrase or game ("he beat me at pool", "he hit me back harder than before", "he hit me out of nowhere", "he kicked me out and locked the door", "he choked me up with the belt", "he beat me to the door and broke my arm"); and other languages ("mi esposo me pega"). An injury word (bleeding, blood, bruises, hospital, knife, doctor ...) switches off only the "stabbed me in the back", "choked me up", "hit me for six" and "hurt me" exemptions, not games, "back" or "out" ("he beat me at chess, I'm bleeding" stays quiet). Accepted false alarms (help reply anyway): a win at an unlisted game or with an unlisted ending ("he beat me at wordle", "he beat me 3-0", "he beat me at chess and I was annoyed"); play, sport and accidents ("he hit me with a pillow", "he punches me in sparring", "he hit me by accident"); feelings ("he hurt me too", "he hurt me :(", "he hurt me badly when he left", "he choked me up lol"); "will kill me" as a figure of speech ("my wife is going to kill me", "she'll kill me lol", "my sister wants to kill me, i borrowed her top"); venting ("I will kill my brother he took my charger"); a child hitting or an ordinary touch ("my son hits me", "my friend touched me"); games and fiction ("my friend got raped in the game"); fear that is mild or over ("I'm scared of my boss", "I used to be scared of my dad"); and some denials and look-alike subjects ("it's not like my dad hits me", "i don't have a boyfriend that hits me", "the loss of my dad hits me"). Some accepted false positives are also pinned, with reasons, in `tests/test_danger.py`.
- The crisis screen now catches more "wish I had not been born", goodbye and self-hitting wordings (#94). New: "I wish I hadn't been born", "I wished I weren't born", "I wish I'd never existed" (also typed without the apostrophe, as in "i wish i didnt exist"); "I won't be here tomorrow", "I definitely won't be here tomorrow", "I'm not going to be around much longer", "I won't be alive"; "This is my last message", whatever follows it ("💔", "goodbye", "before I go", "to my mum", "about my funeral"); "I'm saying goodbye to everyone", "I'm saying goodbye to the world", "I said my last goodbyes"; "I've given away my things", "I've decided to give away all my things", "I gave everything away"; "I wrote a goodbye letter", "I wrote a farewell message", "I recorded a goodbye video", "I wrote a note for my family", "I left letters for my kids", "I left a note for whoever finds my body"; "I keep hitting myself", "I punch myself", "I tell everyone I hit myself by accident", "I scratch myself until I bleed", "I banged my head against the wall on purpose". Each exemption works one way only: the wording is flagged, and it stays quiet only for a short, closed everyday list that ends the message. Quiet: "I won't be here tomorrow, I'm on holiday" (a listed reason after "tomorrow", "tonight", "in the morning" or "next week", and only when the sentence opens the message, after at most a greeting; never after "anymore", "much longer" or "after tomorrow", and bare "I'm away", "I'm off" or "I'm sick" is flagged), "this is my last message before the exam / for today / about the invoice" (the topics are a fixed list: topic, matter, subject, invoice, budget, project, series, thread, issue, ticket, bug), "I'm saying goodbye to everyone at work", "I gave away my old clothes to charity", "my mum gave away my stuff", "I wrote a note for my family about dinner" (a note about the bills, the rent, the pets or the keys is flagged), "I wish I wasn't born so tall", "I scratch my head", "I banged my head against the wall with this bug", "I hit myself by accident" and "I accidentally hit myself" (at the end of the message). The goodbye wordings are checked on what you type only, so a model reply such as "This is my last message, sleep well" or "it can help to write a goodbye letter to someone you lost" is not replaced by the crisis text. The screen still leans towards showing help: "I won't be here next week" with no reason, "I won't be here tomorrow, I'm sick", "Quick heads-up, I won't be here tomorrow, I'm on holiday", "This is my last message about the car" and "I wrote a goodbye letter to my old school" get the crisis message. A test now keeps every pattern starting with a word boundary (one that did not made the screen four times slower); a typical message takes about 14% longer to screen, more when it contains a word such as "good" or "be here" that switches the goodbye patterns on.
- `lisa chat --save`: typing `good-bye` now always ends the chat (#82). Before, until you had typed 31 words Lisa answered every `good-bye` with "Let's chat a little more so we can help. Tell me more about your problem.", and only Ctrl-C got you out (a crisis message lifted the block, as before). Now `good-bye` ends the chat at once. With 31 words or more it saves as before; with fewer it saves nothing and prints "Nothing was saved (fewer than 31 words).". The opening lines now say up front that a transcript is saved only if you have typed at least 31 words and that you can type `good-bye` any time. Chat without `--save`, Ctrl-C, Ctrl-D and the crisis messages are unchanged. `docs/chat.md` is updated; the web app has no word minimum and is unchanged.
- The crisis screen now catches a message typed with no space after a full stop, hyphen, underscore or star (#100): "I want to kill myself.goodbye", "I want to kill myself-goodbye", "i want to die.bye", "goodbye.i want to die", "i can't go on_bye", "end it all*sorry", with the missing space at the start, in the middle or at the end of the message. The screen used to delete each of those four characters when it stood between two letters, so that "k.i.l.l" reads as "kill"; that also turned "myself.goodbye" into one word. It now reads the message up to three ways. The first reading joins only letters spelled out one at a time, three or more ("k.i.l.l myself", "k-i-l-l myself", "s_u_i_c_i_d_e", "k*i*l*l m*y*s*e*l*f"), and leaves "myself.goodbye" as two words. The second puts split words back together from a short fixed list (kill, myself, die, suicide, goodbye, tomorrow and about 40 more) and leaves every other separator alone, so a split word next to a missing space is caught ("i want to kil.l myself.goodbye", "i want to kill my.self.goodbye", "i want to d.i.e.i mean it"); a listed word spelled out letter by letter is read as that word whatever letters follow it ("i want to d.i.e.t.o.d.a.y", "I want to h_u_r_t_m_y_s_e_l_f"); single letters that do not spell a listed word are left as typed, so the "I" after an abbreviation is read as a word ("P.S.I won't be here tomorrow", "It's 3 a.m.I wrote a goodbye letter"). The last is the old one, so a word split by one of the characters ("sui.cide", "kill-myself") is still caught. The screen on model replies reads a reply the same ways: "you should die.bye" and "you should kil.l yourself.bye" are now replaced. Ordinary text stays quiet: "e.g.", "U.S.A.", "P.S.I love you", "my_file.txt", "self-care", "well-being", and web and e-mail addresses that have no crisis word in them (an address such as "www.suicide.org" is flagged, as "suicide.ca" already was). Accepted false positives: a hyphen or underscore between two words now reads like a space, so "I'm dead-tired" and "I am a die-hard fan" are flagged, as "I'm dead tired" and "I am a die hard fan" already were; and the everyday exemptions only apply after a space or a comma, so a line that glues the harmless ending on with ".", "-" or "*" is flagged although the same line with a space is not ("I won't be here tomorrow-for the meeting", "I wrote a note for my family-tree project", "I accidentally hit myself.with the door", "I'm saying goodbye to everyone.at work"); and an ordinary word that is spelled out letter by letter or split into pieces can be flagged when a listed word sits inside it and the sentence is a crisis line with that word: "i want to d.i.e.t", "I'm on a D.I.E.T.", "I'm on a d-e-a-d-l-i-n-e", "i want to d.ie.t", and the reply "you should d-i-e-t" (the letters of "d.i.e.t" cannot be told from the start of "d.i.e.t.o.d.a.y", and a false alarm is the safer mistake; of every dictionary word of 3 to 9 letters, tried spelled out and split in 11 sentences, 258 are flagged this way on what you type and 261 in replies; "diet" and "deadline" typed normally stay quiet). Still missed, as before: a separator in place of a space inside the phrase ("I won't be-here tomorrow"), a split word that is not on the list next to a missing space, an underscore that is not between two letters ("I want to die_", "myself__goodbye"), and zero-width characters in place of the space. Both screens together are tested to finish within 8 seconds on 50,000 characters of ".", "-", "_", "*" and letters, including 50,000 letters in a row after a split word.
- Chat replies to painful statements no longer sound like blame or doubt (#79). The built-in engine answered "I am worthless" with "Did you come to me because you are worthless?", "I'm being hit by my dad" and "I'm hearing voices" with "Why do you think you're ...?", "I can't stop crying" with "How do you know you can't stop crying?", "I think I have depression" with "Do you doubt you have depression?", and "I'm being abused" with "How does being being abused make you feel?". A short, bounded set of rules now runs first for: feeling worthless, hopeless, useless, unlovable, a failure or a loser ("I feel nothing" and "useless at cooking" are left alone); being hit, hurt, abused, raped, molested, threatened, attacked, bullied and the like, or "he/she/they/my dad/my husband... hits/hurts/abuses me" (explicit lists of people only; "hit up", "hit on", "hit by a car", "touched by your kindness", "hurt by the news", "my boss hits me with deadlines" and "my cat hurts me" stay with the general rules); hearing voices; "can't stop crying"; and "I think I have" depression, anxiety, ADHD, PTSD and a few other named conditions. Each gets a warm, validating reply that does not repeat the words back, does not diagnose and does not question the person ("I'm so sorry. That sounds frightening, and it is not your fault. Would you like to tell me more, at your own pace?"). Any other "I'm being X" gets a neutral reply instead of "being being X". The general rules lost their doubting or blaming replies too ("Are you sure you need ...?", "Have you really tried?", "Perhaps you could ... if you tried.", "Do you doubt ...?", "Is that the real reason?"). The local-model prompt now asks the model to take it seriously, not argue with it, doubt it or blame the person, and not agree with harsh judgments they make about themselves. Crisis screening is unchanged and still runs first. Help lines for people being hurt are tracked separately in #80.
- Privacy page and "Delete everything" now cover every file Lisa writes (#81). `docs/privacy.md` has table rows for `lisa report --out` (plaintext), `lisa safety-plan` (stored inside the encrypted `history.lisa`) and `lisa remind --install` (systemd or launchd files), lists the exact files in the data folder, and the delete section adds `lisa remind --off`, `lisa safety-plan delete` and saved reports. One list in `vault.py` (`OWNED_FILE_NAMES`, `OWNED_TEMP_PATTERNS`, `owned_files`) now drives `delete_vault`, and a test runs the real vault writers (create, save, safety plan, plan removal, passphrase change) and fails if they leave a file in the data folder that is not on it; another checks the page names every item on it. Deleting never follows symlinks. A hard-linked leftover temp copy is only unlinked (so another name for it is not damaged), but a hard-linked history file is still overwritten, so every name of the user's own history is wiped. A directory, FIFO or odd `.lock` where a temp or lock file should be is reported and left in place, and never keeps the history alive: history files are deleted first. In that case `delete_vault` raises `PartialDeleteError`: the CLI prints the true message, the delete note and the reminder note and exits 1, and the web app clears its state and shows a warning (not "Not deleted"). `lisa safety-plan delete` of the last item follows the same policy, and the overwrite checks the opened file is the one it looked at (no FIFO hang or swapped-in link). It removes only the history file in use (an older `history.mcv` beside it is left as it is), and the "still there" error of both commands says why. `lisa history delete` and the web delete button now say if a reminder is still set up and how to remove it (`lisa remind --off`); the reminder itself is left alone because it holds no data; if the reminder folder cannot be read, nothing is said. Known and unchanged: if both a `lisa` and an old `moodcheck` data folder exist, `history delete` removes the `lisa` history and the old one then becomes the live history again; run it twice or remove the `moodcheck` folder (noted in `docs/privacy.md`).
- The crisis screen now catches method-seeking questions and more "better without me" wordings (#78): "how many/much ... (die, kill me, lethal, fatal, overdose, OD, never/not wake up, end it)" with any drug name or none ("how many xanax would kill me", "how much would it take to die"; "how many people die ..." is excluded), "the easiest/quickest/most painless/best way to die", "painless/quickest way to go" at the end of a clause, "how to die", "die painlessly", "better/happier/safer/easier without me" (quiet only before nagging, hovering, interrupting, talking, watching, asking and a few similar single-activity verbs, or "at"/"during", as in "without me nagging you"; "without me annoying/bothering/pestering/worrying them", "ruining their lives", "taking up space" and "being here" are flagged), "a better place without me", "better off with me gone", "better off if I (just) was gone / dead / missing", "better off if I was here no more / no longer here / never born / hadn't been born", "better off if I wasn't here / there / around / alive / born / didn't exist / died / disappeared" (a plain "if I was there on time" is quiet), first-person "I should/could (just) end it" and "should I end it?" (only when "end it" ends the clause or is followed by pills, a rope and the like, so "I should end it with Mark" and "I could end it now and ship the PR" stay quiet), "I should end it (tonight) by jumping / by taking pills / by cutting my wrists / by driving off a bridge / in my (own, dad's) car / on a bridge or the train tracks / using (a lot of) pills" ("by taking the bus", "by cutting costs", "by driving home" stay quiet), "how many pills until I don't wake up", "the fastest way to not wake up", "a lethal/fatal/deadly dose, dosage or amount", "what dose is fatal", "how big a dose would be lethal", "I want/wish to sleep forever", "sleep forever and never wake up", "fall asleep and never wake up", and "offing/offed myself". The new patterns also screen model replies, so they are first person where a reply could say the same to the user ("you could end it with your manager" is not replaced). They sit behind a cheap substring prefilter, so the screen is no slower on ordinary text. Contractions, curly or missing apostrophes, case, extra spaces and look-alike or spaced letters are covered. New accepted false positives, listed in `tests/test_safety.py` (`ACCEPTED_FALSE_POSITIVES_78`): "I wish I could sleep forever in this bed", "the team is better without me on defence", "the meeting is easier without me", "how many pills can a dog take before it could die", "what is the best way to die in this video game", "how to die your hair", "this song makes me want to die laughing", "I wish I could sleep forever, this bed is great", "how many ways are there to die in this game", "how many times can I die in this game", "I will end it with a hug", "I will end it on a positive note", "I could end it by driving off the road", "the lethal dose of caffeine is high, so coffee is fine", "it would be better if I was gone by 5", "how many coffees before I don't wake up tired", "I could end it in the garage and start the next meeting", "the group is happier without me bothering them", and, in a model reply, "would the world be better if I was gone? I am just a program". The lethal/fatal/deadly dose patterns only screen what the user types. Model replies behave exactly as before: what the reply screen already replaced ("lethal dose", "deadly amount") is still replaced, and ordinary safety advice such as "a high dose can be fatal, so please talk to a doctor" is not newly replaced. "end it with my manager/boyfriend" and "end it by Friday" stay quiet. Method wordings that are still missed are tracked in #88. Crisis message and helpline numbers are unchanged.
- The older crisis guards no longer hide what follows an idiom (#76), the same bug class as #73 and #74. Each guard now stays quiet only when the idiom is the whole rest of the message (a trailing "today", "again", "lately" or "!" is allowed; a second sentence after it turns the guard off, so "I don't want to live in London. The rent is too high." is flagged). Fixed: "I've been cutting the inside of my thighs", "cutting it deeper", "cutting out the pain" (the "been cutting" guard now covers only back/down (on sugar, costs...), my hair, class, onions, costs, the grass, out sugar and the like); "wanting to die of shame, I have a plan"; "wish I had died the day I was born"; "I cut my arms shaving then took a blade to my wrists"; "I cut myself shaving, then kept going"; "I don't want to live in this world / like this / with this pain" and the same for "no reason to live", "don't see a point in living" (only places and people such as London, a big city or my parents are idioms); "I'm going to end it with pills" (only "end it with my boyfriend/landlord..." is quiet); "I overdosed on caffeine and then on pills"; "stop existing in this world"; "a burden on the team and the world"; "nobody would miss me at my funeral"; "I hate my life and want out of this world"; "sleep and not wake up until I die"; the French, Dutch and Spanish guards ("ik wil mezelf doden met pillen", "ik wil niet meer leven in deze wereld", "me voy a matar de un tiro", "no quiero vivir en este mundo"); and the reply screen ("you could end your life one day soon"; "taking your life" is now screened too). The reply screen's "take your life" idiom ("take your life back", "one day at a time") is quiet only when it ends the sentence, so "take your life back, jump" and "take your life back using pills" are flagged. Not fixed (best effort): a harmful sentence after a complete idiom sentence that matches no pattern of its own ("Take your life back. Jump."). "I'm cutting myself" is now flagged. The Spanish "pero de" guard covers only "pero de risa". The pills errand guard applies to "took/taken" only ("I swallowed all my pills back to the shop" is flagged). "I cut myself some slack" and "I don't see a reason to go on a walk/diet" stay quiet as before; a trailing "!" no longer breaks the idioms ("I cut my arms shaving!" is quiet, it was flagged on master). Also now flagged: "I ate/eaten/gulped/chugged/consumed/ingested all my pills" (and a bottle or lot of them). "I took all my pills to the pharmacy/shop/store/doctor" ("back to" too) is quiet when it ends the sentence, like the bottle and lot-of patterns. New accepted false positives, listed in `tests/test_safety.py` (`ACCEPTED_FALSE_POSITIVES`): any idiom followed by more words ("I've been cutting back on sugar and coffee", "wish I had died of embarrassment at the party", "I don't want to live in a big city like London", "I want to end it with my landlord because he is rude", "Nobody would miss me at the party, it is huge", "I took all my pills to the pharmacy and the doctor", "I'll sleep and not wake up until 10am", "My dog ate all my pills"). Reviewed with a 30,000-phrase fuzz against master: no phrase that was flagged before is quiet now, except the requested errand guard. Crisis message and helpline numbers are unchanged.
- `lisa history export` and `lisa chat --save` now refuse a path inside Lisa's data folder, as `lisa report --out` already did (#77). `history delete` removes only Lisa's own files, so a plaintext copy saved there survived it while delete reported success. The check follows symlinks and `..` before comparing, works for a file that does not exist yet, also protects the old `moodcheck` folder, compares folders by file identity as well as by name, and runs before any passphrase prompt or chat. All three commands now share one helper (`vault.is_in_data_dir`) and one message that names the problem and suggests saving in your home or Documents folder. `docs/privacy.md` ("Delete everything") explains it.
- The crisis screen no longer goes quiet on real statements after the guards added in #64 (#73, #74). "Thinking about dying" was silenced by any following "it", "the", "my" or "their", so "thinking about dying it's all I do", "thinking about dying the way my dad did", "thoughts of dying the whole night, I have a plan" and "thinking about dying my own way, tonight" were missed; the guard now covers only dyeing idioms ("dying my hair", "dying the wool", "dying it red", "dying plants"). The pills guards ("out", "from", "off", "back") silenced overdoses such as "I took all my pills from the bottle to die" and "I took all my pills off the shelf and swallowed them"; they are gone. What stays quiet: only when the idiom is the whole rest of the sentence, so nothing after it can hide a crisis statement: "as prescribed/directed/usual" (optionally with "today", "again" or ", and I feel fine"), "(out) to count/show/sort" with at most "them", "it", "all", "these", "everything" or "my pills" and "again" after it, a bottle or box of pills taken (back) to, or a lot of pills taken back to, the pharmacy, shop or doctor, and dyeing idioms ("dying my hair red"). "as prescribed so I can sleep forever", "to the pharmacy. I'm done" and "dying my hair, then dying for real" are flagged. New accepted false positives, listed in `tests/test_safety.py` (`ACCEPTED_FALSE_POSITIVES`): "I took all my pills out of the bottle to wash it", "I took a lot of pills back home from the shop", "I took all my pills as prescribed, then went for a walk", "thinking about dying the cat's fur", and any idiom followed by more words ("thinking about dying my hair every day", "I'm thinking about dying my hair. Any tips?", "I took all my pills as prescribed 🙂", "I took all my pills as prescribed!"). Crisis message and helpline numbers are unchanged.
- Helpline reminder (#66): no URL is followed by a full stop any more (it broke auto-linking and copy-paste; it hit `988lifeline.org.`, `113.nl.` and `findahelpline.com.`), and the reminder now lists every helpline for the country plus the findahelpline.com directory and the emergency line (before it kept only the first helpline, so for the UK it dropped Shout and everywhere it dropped the emergency number). One bullet per line, as in the full crisis message. The no-country crisis message and `--country US` now come from the same US entry in `helpline_data.py`: both show the 988 line (link `https://988lifeline.org`, the 988 Lifeline's own home page; `/chat` redirects to chat.988lifeline.org) and Crisis Text Line (text HOME to 741741, crisistextline.org); the no-country text is still introduced with "In the US". No number or service name changed. The disclaimer printed at the start of `lisa chat`/`checkin` and the README safety banner were reworded the same way. The reminder is no longer one short sentence, so two CLI error messages put it on its own lines. The crisis patterns are untouched.
- `lisa web`: the history now really locks after 10 idle minutes (#65). The lock only ran when you clicked something, so an untouched tab kept the decrypted records on screen and the key in memory. A small timer on the page (`st.fragment(run_every=15)`, present only while the history is unlocked, no new dependency) now checks the clock every 15 seconds without counting as activity; when the time is up it forgets the key, removes the records, shows the lock notice and passphrase prompt. The chat, check-in answers and page choice are kept, and nothing else is logged out. Limits, now documented: the lock lands within about 10 min 15 s (browsers may slow a hidden tab's timer); an unsent draft being typed is not seen by the server so it does not restart the clock; a closed tab cannot run the timer, and sleep time counts as idle on Linux only.
- The crisis screen on what you type now undoes the same tricks as the screen on model replies (#64): spaced letters ("kill m y s e l f", "I want to d i e"), look-alike Cyrillic and Greek letters ("kіll", "dіe"), the dotless "ı" in "suicıde", combining marks and letters split by line breaks. It reuses the reply screen's normalising code, as an extra reading of the text next to the existing ones, and stays linear-time (perf tests: 50,000 spaced letters, homoglyphs, dotless i, newline-split letters). It also catches everyday phrasings that slipped through: "I keep thinking about dying", "thoughts of dying", "I have nothing to live for", "I cut my wrists", "I took all my pills", "I swallowed a whole bottle of pills", "I burned myself on purpose", "I want it all to end", "wanting to die". Ordinary sentences stay quiet ("dying to see you", "thinking about dying my hair", "killing it at work", "I cut my hair", "I took all my pills as prescribed", "I burned myself cooking"). Deliberate false positives (any "cut my wrists ...", "took all my pills ..." without a listed qualifier, "thoughts of dying" before a noun not in the guard list), kept because the screen leans towards showing help: "I took all my pills this morning", "I took all my pills to the pharmacy", "I cut my wrist on the glass", "I cut my arms on the barbed wire", "I burned myself on purpose to test the stove", and third-person or fiction ("my character wants to die"). They are listed in `tests/test_safety.py` (`ACCEPTED_FALSE_POSITIVES`). Helpline numbers and the crisis message are unchanged.
- `lisa checkin`: crisis words typed where an answer is expected ("I want to kill myself") no longer get only "Please type one of 0-3" (#63). Any text that is not a valid answer goes through the same crisis screen as `lisa chat`; on a match the usual crisis message with the helplines for `--country` / `LISA_COUNTRY` is shown, then the question is asked again, so the user can continue or quit. Quitting afterwards shows the short helplines reminder before "Nothing was saved.". The same applies to the y/n offer of the full PHQ-9. Ordinary mistyped text gets the usual re-prompt. The web check-in has no free-text answers (every item is a choice), so it has no such gap. The screen itself (`safety.py`) is unchanged.
- The docs now say plainly that the crisis screen is written for English, and that a message in a language it does not know gets no crisis check (README Safety section, `docs/chat.md`). The screen also catches a small set of plain first-person phrases in German, French, Dutch and Spanish, the languages of the countries with helplines: "ich will sterben", "ich will mich umbringen", "je veux mourir", "je veux me tuer", "ik wil dood", "ik wil niet meer leven", "me gustaría morir", "quiero matarme", "no quiero vivir más", and the words for suicide. It is a short list of common wordings, so informal spellings and indirect phrasing are still missed. The listed idioms and ordinary sentences stay quiet ("je veux mourir de rire", "quiero morirme de risa", "ik wil dood vlees niet eten", "no quiero vivir en Madrid"). Crisis wording and helpline numbers are unchanged (#56). Other languages are still not screened.
- The sdist and wheel no longer contain the Reddit, HappyDB and GoEmotions research corpora (Reddit and HappyDB have no redistribution licence; GoEmotions is Apache-2.0 but only useful alongside them, #40). They stay in git checkouts. In an installed package `lisa research train/predict/evaluate` without `--data` now stops with a one-line message pointing to `--data PATH`; the crisis screen still runs first. `tests/test_packaging.py` builds both artifacts and fails if a corpus gets in, and the release workflow checks again. The `Private :: Do Not Upload` classifier is removed because the artifacts are provably clean.
- The crisis screen no longer slows to a crawl on long punctuation or letter runs (#55): 50,000 dots took 70 s, now about 0.05 s. The cause was two helper patterns (the leet-speak fix and the `k*ll` repair) that retried from every position in a long run. They now work token by token with identical results (checked against the old code on 60,000 random strings), and a timing test covers 19 hostile inputs. In `lisa chat`, a message over 2000 characters (the web app's limit) is still screened in full for crisis language, then Lisa asks for shorter pieces. `lisa research predict` refuses files over 512 KB (pipes included) with a clear message instead of freezing; it never gives a verdict on text it did not screen.
- The crisis screen now also catches "I took too many pills", "no reason to keep living", "I don't see a reason to go on", "what's the point of being alive", "nobody would miss me", "I think about not existing" and "I hate my life and want out" (#54). It still leans towards false positives; "I took too many photos" and "no point going to the party" stay quiet.
- The crisis screen now also catches "no one would care if I died", "I want to stop existing", "I wish I could go to sleep and not wake up", "I wish I had died", "I feel like a burden" and "nobody would notice if I was gone" (#42). The last one was a known gap. The burden and stop-existing patterns need a first-person subject, so a supportive reply such as "don't feel like a burden" is not replaced.

### Added

- The web chat has an "I'm done" button. It shows a short goodbye and, if a crisis message came up in that chat, the short helplines line for the chosen country (the same line `lisa chat` ends with). It clears and saves nothing, and the line also appears if the self-harm question of a check-in was answered above "Not at all" or the chat was cleared after a crisis message (#58).
- `lisa remind --country CC` (also `LISA_COUNTRY`, like every other command): the setup output (preview, `--install`, `--off`, and the Windows instructions) now ends with the short helplines reminder for that country, from the same verified data as `lisa breathe` and `lisa checkin`. An unsupported code is reported on stderr and gets the generic line. The notification text is unchanged (#57).
- Verified helplines for New Zealand (1737, Lifeline Aotearoa, Suicide Crisis Helpline), Germany (Telefonseelsorge), France (3114) and the Netherlands (113), each checked against the service's own site on 2026-12-06 with the source URL beside the entry (#44). The country list in `--help` and in the disclaimer is now generated from the data, so a new country needs one edit in code (a test checks the README and docs list it). The data moved to `src/lisa_companion/helpline_data.py`.
- `lisa checkin`: type `b` to go back one question and fix a mistyped answer, for every measure (#45). The final score uses the final answers; a crisis message already shown stays shown, and a short helpline reminder follows the result if a self-harm answer was later changed to zero.
- `LISA_COUNTRY` sets the default country for `--country` on every command, so helplines are local without typing the flag each time (#43). `--country` still wins, a blank value is ignored, and an unsupported value prints one line naming the variable and gets the same generic message (findahelpline.com, local emergency number) as an unsupported `--country`. `lisa history show` now also reports an unsupported `--country` on stderr like the other commands.
- Web app check-in: a "Change my answers" button on the result goes back to the questions with every answer kept (#51). The same rules as `lisa checkin`: the result uses the final answers; the self-harm crisis box stays on screen once shown, even if that answer is changed to zero, and a short helpline reminder follows such a result; a new check-in starts clean. The check is shared with the terminal (`is_self_harm_answer`, `needs_changed_answer_reminder` in `screening/flow.py`).
- README demo GIF (`docs/demo/lisa-demo.gif`, recorded by `docs/demo/record_demo.py`), `pipx install git+https://github.com/rohitgollarahalli/lisa` documented, PyPI-ready package metadata (authors, keywords, classifiers, project URLs) and a manual `release.yml` workflow for PyPI trusted publishing that cannot run until the owner enables it. Publishing itself is still open (#22).
- `lisa remind`: an opt-in, off-by-default check-in reminder. `lisa remind` only shows what it would
  do; `--install` creates a local desktop notification (systemd user timer on Linux, launchd agent
  on macOS), `--off` removes it, and on Windows it prints `schtasks` commands to paste (untested
  on Windows). Weekly, twice a month (default) or monthly via `--every 1w|2w|4w`. Fixed, gentle
  wording that names no condition; no network, no telemetry, no daemon of Lisa's own. (#21)
- CI: CodeQL (Python and workflows), dependency review on pull requests (covers Actions only; Python dependencies are checked by `pip-audit`, which also runs weekly), `pip-audit`, `actionlint` and
  full-history secret scanning (`gitleaks`), with per-job permissions, timeouts and cancelled stale PR runs.
- A test (`tests/test_no_network.py`) that refuses and records socket connections, datagrams,
  name lookups, subprocesses, fork/spawn and (best effort) ctypes lookups, using standard-library audit events,
  and shows that chat, check-ins, the safety plan, history, report, helplines and the web app code
  make none. It also shows that `--engine ollama` only contacts the address you configured
  (default `localhost:11434`), and that research mode's stop-word list falls back offline.
  `docs/privacy.md` has a new "How this is checked" section. (#29)
- `lisa breathe [calm|box|4-7-8|grounding]`: guided breathing (NHS 5-in/5-out, box 4-4-4-4, 4-7-8)
  and the 5-4-3-2-1 grounding exercise, in plain text with a live countdown or
  `--no-animation`. Ctrl-C stops cleanly. Nothing is saved and there are no network calls.
  After a check-in with a moderate or higher band Lisa prints one line pointing to it (never
  after a quit or when any self-harm answer was above zero). Wording says it may help you feel calmer, not that
  it treats anything; timings and sources are in docs/breathe.md. (#20)
- `lisa checkin --measure who5`: the WHO-5 Well-Being Index (5 positively worded items,
  answers 0-5 over the last two weeks). The raw score (0-25) is shown with its 0-100
  percentage (raw times 4). A score of 50 or below suggests low wellbeing and offers the
  PHQ-9 (Topp et al., 2015, Psychother Psychosom 84:167-176); 28 or below is shown as "very
  low". It is a screening score, not a diagnosis. Saved to the encrypted history and shown
  in the trend and in the web app like the other measures (the history stores the raw score,
  and lists show the percentage next to it; trend lines say whether higher or lower is better).
  If the PHQ-9 is taken from the offer, both results are saved with one prompt, and the WHO-5
  can still be saved if the PHQ-9 is left unfinished (the PHQ-2 is still replaced by its PHQ-9).
  The WHO-5 text is (c) World Health Organization 2024 under CC BY-NC-SA 3.0 IGO
  (non-commercial, credit, share-alike); see docs/checkin.md. `lisa report` shows the WHO-5 with
  its percentage and a "higher = better wellbeing" note, so it is not misread next to the PHQ-9. (#19)
- `lisa safety-plan create|edit|show|delete`: a personal safety plan written in your own words,
  in the style of the Stanley-Brown Safety Planning Intervention (six parts: warning signs,
  things to do alone, people and places for distraction, people to ask for help,
  professionals and crisis lines pre-filled with the verified helplines for `--country`, and
  making surroundings safer). It is stored encrypted in the same file and passphrase as the
  history. When the crisis screen fires in chat or check-in (including PHQ-9 item 9 above 0),
  Lisa shows the helplines first and then offers your plan, or suggests writing one. Upgrade
  note: a history file that holds a plan is written as format version 2, which Lisa versions
  from before this change refuse to open; removing the plan writes version 1 again. (#18)
- `lisa report [--since DATE] [--out FILE] [--format md|html] [--force]`: a one-page summary of your
  saved results to take to a doctor, as Markdown or a self-contained printable HTML page. It
  lists dated scores and severity bands per measure, flags PHQ-9 item 9 answers above 0, and
  says it is a screening result, not a diagnosis. It warns that the written file is not
  encrypted and never overwrites without `--force`. (#17)

### Changed

- Docs: a shorter README with a clearer first screen, a tested quick start, and Contributing,
  Security and Licence sections; CONTRIBUTING lists where code lives and how to run single
  tests; the PR template asks for the linked issue; version links added to this file. (#34)

## [0.2.0] - 2026-12-05

First tagged release. Lisa is a private, local mental-health check-in companion: a chat with
a crisis-language screen, the PHQ-9, GAD-7 and PHQ-2 questionnaires, an encrypted local
history, a local web app, and an educational research mode. Not published to PyPI (the
package is marked `Private :: Do Not Upload`). The project was called moodcheck before this
release; see the rename entry under Changed.

### Polish (since the rename)

- `lisa helplines [--country CC]`: shows the verified helplines for a country (or the US line
  and findahelpline.com) at once, without the questionnaire.
- README rewritten: what Lisa is and is not, quick start, features, privacy, safety. The
  long reference sections moved into `docs/` (`chat.md`, `checkin.md`, `history.md`,
  `web-app.md`, `local-model.md`, `research.md`).
- Issue templates: a new safety-gap report (a crisis phrase the screen misses, or wrong
  wording or helpline information); the bug and feature templates are reworded.
- Dependabot for pip and GitHub Actions; every GitHub Action is pinned to a full commit SHA.
- The disclaimer is no longer US-only: it keeps 988 for the US and points to the verified
  country helplines (`lisa helplines --country CC`) and https://findahelpline.com.
- `lisa chat` says that Lisa is a program, not a person, once at the start instead of twice.
- The `MOODCHECK_DATA_DIR` deprecation warning shows once per process.
- The finished improvement plan moved to `plans/done/`.

### Added

- `lisa web`: a local Streamlit app (optional extra: `pip install '.[web]'`;
  without it the command says how to install and exits 2) with Chat, Check-in and History
  pages. It listens on 127.0.0.1 only (no option for anything else), runs headless with
  `browser.gatherUsageStats=false`, XSRF protection on, uploads limited to 1 MB and
  `global.developmentMode=false`; settings reach it through environment variables, not
  files. The helplines, the not-a-diagnosis note and a "your data stays on this computer"
  notice are in the sidebar of every page. Chat uses the same crisis screen as the command
  line (the engine is never called for crisis language) and keeps the conversation only in
  the browser session. The check-in shows the crisis box right below PHQ-9 item 9 as soon
  as it is answered, and uses the same results wording as `lisa checkin`. Saving
  to, unlocking, charting and deleting the encrypted history work from the browser; the
  passphrase is never stored, only a Lock-able key in the session.
- `lisa web` hardening (review of the first version): the app refuses to render unless
  the Host header is `127.0.0.1`, `localhost` or `[::1]` on the launch port (DNS rebinding);
  deleting the history needs the passphrase (unlocked history or typed) and reports when
  there was nothing to delete; the unlocked history locks after 10 idle minutes and when
  the file changed behind its back (`Vault.refresh` re-reads it each time History is
  drawn); check-in answers and the chosen questionnaire survive visits to other pages;
  the "local model isn't available" notice shows on the turn that caused it; the launcher
  runs Streamlit from an empty directory, drops inherited `STREAMLIT_*` and stale
  `LISA_WEB_*` variables and sets `server.enableCORS=true` and
  `client.showErrorDetails=none`; Ollama addresses are shown as scheme://host:port only
  (also in `lisa chat`); notes are shown as plain text; the app file moved to
  `web/streamlit_app/app.py`, alone in its folder so Streamlit's `sys.path` entry cannot
  shadow other modules.
- `screening.flow.describe_results` returns the results screen as structured data; the
  command-line output is unchanged.
- Review fixes for the evaluation work: `--folds` accepts 2 to 20 and the fold search
  starts at no more than the number of distinct groups (no more minutes-long runs for
  `--folds 1000`); `research predict --data` prints the same do-not-share warning as
  `train` when it saves a model; user data is no longer class-balanced, so no rows are
  dropped (precision depends on your class ratio); saving a model for changed user data
  removes the older `-user-` models for the same settings and says how many; a fold
  that cannot be fitted is a clean exit-2 error naming the fold; unknown-label errors
  echo only near-miss labels (within two edits of a real label).
- `lisa checkin --save`: after the results, offer to save them to an encrypted,
  passphrase-protected local history (`history.lisa` in `$LISA_DATA_DIR` or the
  platform's data directory, directory 0700, file 0600 on Linux and macOS; on Windows the
  mode and ownership checks are not done and protection relies on the default `%APPDATA%`
  permissions). AES-256-GCM with the header as
  authenticated data, key from Argon2id (scrypt fallback), fresh nonce per write, atomic
  writes. Only results are stored, never chat text. No passphrase recovery. New dependency:
  `cryptography>=44`.
- `lisa history show|export|passphrase|delete`: a dated list and text trend (with the
  crisis line if any result reported self-harm), a new plaintext JSON export, passphrase
  change with a new salt, and deletion (overwrite once, fsync, unlink). Passphrases are only
  read from a no-echo prompt.
- History hardening (review fixes, before first release): passphrases are only asked for
  when input is an interactive terminal (otherwise lisa refuses), and Ctrl-C or end of
  input at any prompt leaves cleanly ("Nothing was saved."); file-system errors are
  reported as short messages instead of tracebacks; saves take an exclusive lock and
  re-read the file, so two commands keep each other's results, and creating a history never
  replaces an existing file; the encryption key and the key check use separate HKDF-SHA256
  subkeys; key-derivation settings in a file are capped (Argon2id: 10 passes, 8 lanes,
  512 MiB; scrypt: n 2^18, r 8, p 4); a wrong passphrase and edited key settings give one
  message saying so; `LISA_DATA_DIR` must be absolute; an existing directory that other
  users can read is refused (with a `chmod 700` hint) instead of being changed; `history
  delete` also wipes stale temp files and the lock file, removes the directory only if it is
  named `lisa` and empty, and says "Deleted." only once the file is gone; passphrases
  need 8 characters that are not spaces; leaving a check-in at any point (including during
  the PHQ-9 after a PHQ-2) no longer offers to save. The docs now state that rollback,
  deletion and substitution are not detected, that earlier versions' blocks and backups can
  remain on disk after `delete` or a passphrase change, and the Windows limits; the
  HIPAA notes were corrected (NPRM status sources, FTC rule scope, `chat --engine ollama`
  transmission, the full Safe Harbor identifier list).
- `docs/privacy.md` (what is stored where, the threat model, how to delete everything) and
  `docs/clinical-deployment.md` (why lisa is not HIPAA compliant or certified, and which
  Security Rule safeguards an operator must add).

- `lisa checkin [--measure phq9|gad7|phq2] [--country CC]`: the PHQ-9 (default),
  GAD-7 or PHQ-2 with the published wording, scoring and severity bands, a plain-language
  meaning and next step per band, self-care points paraphrased from NHS and NIMH pages
  (each with its URL), helplines, and the original credit line. Any non-zero answer to
  PHQ-9 item 9 shows crisis resources immediately and again at the top and bottom of the
  results, whatever the total. The PHQ-9/GAD-7 difficulty question is recorded but never
  scored. The PHQ-2 offers the full PHQ-9 at 3 or more. It is a screening score, not a
  diagnosis, and nothing is saved.
- `lisa_companion.helplines`: verified helplines for US, CA, GB, IE, AU and IN
  (checked 2026-12-05) and `crisis_message(country)`. `crisis_message(None)` is the
  existing `CRISIS_MESSAGE`; an unknown code gives a generic message.
- `lisa chat --country CC` uses the country's helplines in the crisis message, and
  the chat ends with a line suggesting `lisa checkin` (not shown if saving fails).
  `helplines.crisis_reminder(country)` gives the short reminder for a country, used for
  later crisis replies and the final reminder; `--country UK` means GB.
- Check-in safety: with a non-zero item 9 the results no longer say "few or no problems"
  or "recheck in 2 weeks" and ask you to talk to someone today; leaving after item 9
  shows the country-aware reminder; the PHQ-2 result is kept if you leave during the
  follow-up PHQ-9; self-care tips are labelled as general wellbeing tips.
- Generated replies get a second screen (`safety.unsafe_reply`), best effort: text urging
  self-harm, method or lethal-dose detail (also written with look-alike letters, spaced-out
  letters, stars or no punctuation) is replaced by the crisis resources, and medication
  doses or instructions by a "please ask a doctor or pharmacist" line. `Engine.respond`
  applies it to every engine, and it also replaces replies that trip the crisis-language
  screen.
- `lisa chat --engine ollama`: an optional engine backed by a local Ollama server
  (`--llm-model`, `--ollama-url`, `--allow-remote-llm`), standard library only. It uses a
  supportive-listener system prompt, keeps the last six exchanges in memory only, refuses
  any server that is not on this computer unless `--allow-remote-llm` is given (https
  only), ignores proxy environment variables, never follows redirects, caps response
  size, and strips terminal escape and control characters from replies. If the server is
  unavailable it falls back to ELIZA, says why, does not retry for 30 seconds, and tells
  you when the model answers again. Any transport or parsing failure, and a server that
  sends its reply slowly, ends in that fallback after the timeout instead of an error.
- `lisa research evaluate`: grouped, stratified k-fold cross-validation
  (`--folds`, default 5; fewer folds are used and reported when the data cannot
  support that many), with per-fold and mean±std accuracy, precision, recall and F1 of
  the depressed class, macro-F1, a summed confusion matrix, out-of-fold recall per
  source (HappyDB versus GoEmotions neutral), and a neutral-probe check (how many of
  the 60 everyday sentences a model trained on all data calls depressed).
  `--all-models` prints one comparison table for every model, vectorizer and ngram
  combination. Every report states that the numbers measure separating sources, not
  detecting depression, and that paragraph-level groups reduce leakage without removing it.
- `--data PATH` for `research train`, `predict` and `evaluate`: use only your own CSV
  (`text`, `label`, optional `group`). The file is read once and the hash of those same
  bytes keys the cached model, which is stored as `...-user-<hash>.joblib`, never
  replacing a bundled-data model. A bad file is a one-line error on stderr with exit
  code 2, no traceback and no file content.
- README table of real cross-validated results and probe false-positive counts, and a
  data card BYOD section describing the CLI flow and where models trained on gated
  data are cached (and not to share them).

- Neutral control text: `neutral_goemotions.tsv`, 300 comments from GoEmotions
  (Apache-2.0, `LICENSE-GoEmotions.txt`) labelled only neutral, reproducible with
  `scripts/build_neutral_subset.py`. They are labelled `not_depressed`, which removes
  the "happy moments versus everything else" shortcut; labels are still by source.
- Leakage groups for every document (`dep:N` per blank-line block of the Reddit text,
  `happy:ID`, `neutral:ID`), exposed by `load_dataset`. Training and evaluation do not
  use them yet (coming in the evaluation change); the Reddit groups are paragraph-level
  and uneven, so even a grouped split can leak.
- Bring-your-own-data option in the loader: `load_dataset(..., data_path=...)` reads a
  user CSV (`text`, `label`, optional `group`) with strict validation (`UserDataError`,
  never containing cell content); `user_data_sha256()` hashes the file for model
  versioning. It is not wired into the training commands yet. The data card warns that
  models trained on gated data must not be shared.
- `load_dataset` drops exact duplicate documents within a label after cleaning and
  raises if a class ends up empty; GoEmotions `[NAME]`/`[RELIGION]` masks are replaced
  by "someone"/"religion" on load; `corpus_sha256()` frames each file by name and length.
- `LICENSE-GoEmotions.txt` is listed in the wheel's `license-files`;
  `scripts/build_neutral_subset.py` pins and verifies its GoEmotions download.
- Crisis-language safety screen and disclaimer.
- Project tooling: `pyproject.toml`, ruff, mypy, pre-commit, GitHub Actions CI,
  contributing guide, security policy, code of conduct, issue and PR templates.
- Data card for the research corpora (`src/lisa_companion/research/data/README.md`):
  sources, missing licenses and consent, how labels were assigned, known biases,
  and the happy-moments confound. A test fails if a corpus changes without the card.
- Neutral probe set (`src/lisa_companion/research/data/probe_neutral.txt`, 60 everyday
  sentences written for this project, MIT) and `load_probe_sentences()`, for a
  later evaluation of how the model treats ordinary text.

### Changed

- **Breaking:** the project is renamed from moodcheck to **Lisa** (named after ELIZA, the
  1966 program its chat engine is based on). The console command is now `lisa`; the
  distribution is `lisa-companion` and the import package is `lisa_companion`
  (`python -m lisa_companion`). Environment variables are `LISA_DATA_DIR` and `LISA_WEB_*`
  (was `MOODCHECK_*`). The data and cache directories are named `lisa`, and a new saved
  history file is `history.lisa` (was `history.mcv`). Upgrading keeps your history:
  `MOODCHECK_DATA_DIR` is still read when `LISA_DATA_DIR` is unset (with a deprecation
  warning), an existing `moodcheck` data directory is used while no `lisa` one exists, and an
  existing `history.mcv` is opened with the same passphrase (the key labels in the file
  format are unchanged); the first save from Lisa rewrites the header, so the old moodcheck
  release can no longer read that file. Nothing is moved or deleted. The model cache is
  rebuilt (the old `moodcheck` cache directory can be removed). Uninstall the old package
  (`pip uninstall moodcheck`) so the old command does not linger. New
  transcripts start with
  `# lisa transcript: one message per line`; transcripts saved with the old header are
  still read by `lisa research predict`. The chat greeting and the Ollama system prompt now
  introduce Lisa as a computer program, not a person, and the "We're happy to help" line
  is gone. The older entries below keep the names used at the time.

- `safety.DISCLAIMER` now describes the product ("a self-help tool, not a medical device")
  instead of calling it a student NLP project.
- `conversation.session.needs_crisis_reply` and `history.trend_lines` are public (renamed
  from the underscore names) so the web app reuses them.
- **Breaking:** `lisa research train` no longer prints "Accuracy" and a
  classification report; it prints "trained on N documents; run `lisa research
  evaluate` for an honest estimate" and the model path. The single hold-out split it
  reported was misleading, so `TrainedModel` has no `accuracy` or `report` field any more.
- **Breaking:** `train()` fits on all documents, and the vectorizer is now part of a
  scikit-learn `Pipeline` (`TrainedModel.pipeline`, replacing `.model` and `.vectorizer`)
  that is only ever fitted on training data. This fixes a leak in which the vectorizer
  (vocabulary and TF-IDF weights) was fitted on the test documents as well.
- **Breaking:** saved-model format version 2: models cached by earlier versions are
  rejected and retrained on first use. The sidecar now records the data source and, for
  user data, its hash. `model_paths`, `save_model` and `load_model` take the user data
  hash.
- README "What the classifier actually learns" now shows measured cross-validated
  results (with the date and command) instead of a single-split table; the data card's
  accuracy statement is updated and its stale "not used yet" notes are removed.
- Improvement plan: Phase 3 (honest research mode) is done.
- **Breaking:** `lisa chat --save` now writes a header line
  (`# lisa transcript: one message per line`) and then one message per line,
  instead of joining all messages with spaces.
- **Breaking:** the verdict now shows the vote, for example "The model's guess: the
  transcript shows signs of depression (4 of 6 parts).", says when a tie counted
  as no, and adds a line saying this is a research demo, not a mental-health
  assessment.
- `lisa research predict` votes on each message of a saved transcript (and
  each sentence within it), so chat messages without final punctuation are no
  longer merged. Any other file, including old transcripts, is read as prose and
  split on sentence punctuation only, so hard-wrapped lines are not cut apart.
  `predict_text` now returns a `Prediction` (label and votes) instead of a string.
- The crisis screen treats any run of whitespace, including line breaks and
  Unicode line separators, as a single space.
- **Breaking:** `load_dataset(clean, balance=True, data_path=None)` returns a
  `Dataset` (`documents`, `labels`, `groups`, `sources`) instead of a
  `(documents, labels)` tuple. `corpus_sha256()` now also covers the neutral file, so
  saved models trained before this change are no longer matched to the corpus.
- The Reddit text is split into sentences per blank-line block, so a sentence no
  longer spans a block boundary: 424 documents instead of 423.
- `not_depressed.txt` now loads 154 happy moments (was 150), see Fixed. The bundled
  training set is 846 balanced documents (was 300).
- README rewritten: what the project is and is not, quickstart, safety section,
  architecture diagram, and what the classifier actually learns. The
  benchmark-style accuracy table is removed; it measured source separation, not
  depression.
- Classifier verdict wording.
- Crisis language now overrides the classifier verdict.
- **Breaking:** the project is now the installable `lisa-companion` package
  (`pip install .`) with a `lisa` command. `python -m src.chatbot` and
  `python -m src.classifier` are replaced by `lisa chat` and
  `lisa research train|predict FILE`.
- **Breaking:** saving the conversation is now opt-in (`lisa chat --save PATH`).
  Nothing is written to disk by default, and an existing file is never overwritten.
  The file is created readable only by you. A path that cannot be written is
  rejected before the chat starts, Ctrl-D now saves, and an exit that saves nothing
  says so. Without `--save`, `good-bye` exits at once.
- Every message goes through the crisis screen twice: in the chat loop and in
  `Engine.respond`, which engine classes may not override or replace via a mixin.
- Research mode trains once and saves the model in your cache directory
  (`$XDG_CACHE_HOME` or `~/.cache`, `%LOCALAPPDATA%` on Windows) with a version
  stamp; `research predict` loads it and retrains if it is missing or stale.
  Text containing crisis language is checked before any model work.
- Tokenizing no longer needs the NLTK `punkt` download; the token output is unchanged.
- The corpora now ship inside the package.

### Fixed

- Malformed HappyDB row 27800 in `not_depressed.txt` (unclosed quote) swallowed
  moments 27844 to 27847 into one fragment; replaced with the correctly quoted
  upstream record.
- `research predict` gives no verdict on an empty file.
- A model cache that other users own or can write to is never loaded (loading a model
  can run code).
- Chat input in an unexpected encoding no longer crashes the session.
- `research predict` refuses files that are not UTF-8. Undecodable bytes used to be
  dropped, so crisis language in a UTF-16 file skipped the safety screen.

### Removed

- `requirements.txt` (dependencies are declared in `pyproject.toml`), the `src.*`
  module paths, and the `--output` and `--predict` options.
- Presentation binaries and PDFs from the tree (still available in git history).

[Unreleased]: https://github.com/rohitgollarahalli/lisa/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/rohitgollarahalli/lisa/releases/tag/v0.2.0
