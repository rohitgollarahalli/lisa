# Chat (`lisa chat`)

```bash
lisa chat                      # talk; type good-bye to finish. Saves nothing.
lisa chat --save ~/talk.txt    # also save what you typed to a new file
lisa chat --country GB         # helplines for your country in the crisis message
export LISA_COUNTRY=GB         # the same, for every command (see checkin.md; also applies to breathe, report, history, safety-plan, web)
lisa chat --engine ollama      # a language model on this computer, see local-model.md
```

At the start, Lisa says once that it is a program, not a person and not a medical device.

With `--save`, `good-bye` (or Ctrl-D) always finishes the chat. If you have typed at
least 31 words, it saves them first. With fewer, nothing is saved and Lisa says so
("Nothing was saved (fewer than 31 words)."). Lisa tells you this before you start.
Ctrl-C leaves without saving. The
file must not exist yet. It starts with a header line, then has one message per
line, and `research predict` votes on each message (and each sentence within it).
Any other text file is read as ordinary prose and split into sentences.

Messages over 2000 characters (the web app's limit) are still checked in full for crisis language. If nothing is found, Lisa asks you to send them in shorter pieces, and the long text is not kept in the saved transcript.

Every message you type is screened for crisis language before anything else happens, and so
is every reply; see the Safety section of the [README](../README.md#safety).
Spaced-out letters ("k i l l") and look-alike letters from other alphabets are read as plain text before the check.
Underscores and characters that show as nothing (a zero-width space, a soft hyphen) are read both as a space and as not there.
The screen is English first: besides English it only knows a short list of common phrases in German,
French, Dutch and Spanish, and misses many other ways of saying the same. A message in any
other language gets no crisis check.

If you say that someone is hurting you ("my husband hits me", "he raped me", "I'm scared of my stepdad") or that you are about to hurt someone ("I'm going to kill my husband"), Lisa answers with the right kind of help for your country (set with `--country`) and the emergency number, instead of an ordinary reply, and the chat carries on. It is a short list of English wordings, not everything: see the Safety section of the [README](../README.md#safety).

- [Optional local language model](local-model.md)
- [Research mode](research.md)
