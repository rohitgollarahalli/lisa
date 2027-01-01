"""The Lisa web app (Streamlit). Start it with ``lisa web``.

Everything here runs on this computer. The conversation and check-in answers live only in
``st.session_state`` (memory of this browser session); nothing is written to disk unless the
user opens "Save to my encrypted history" and gives a passphrase.

Wording of health text comes from the same modules the command line uses, so the two never
disagree: ``screening.flow.describe_results``, ``screening.guidance``, ``helplines``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import streamlit as st

from lisa_companion import remind, vault
from lisa_companion.conversation.engine import Reply
from lisa_companion.conversation.session import MAX_MESSAGE_CHARS, needs_crisis_reply
from lisa_companion.danger import needs_danger_reply
from lisa_companion.helplines import (
    COUNTRIES,
    crisis_message,
    crisis_reminder,
    danger_message,
    danger_reminder,
    helpline_lines,
    normalize_country,
)
from lisa_companion.history import trend_lines
from lisa_companion.safety import DISCLAIMER
from lisa_companion.screening.flow import (
    ITEM_CLOSING,
    describe_results,
    is_self_harm_answer,
    needs_changed_answer_reminder,
)
from lisa_companion.screening.guidance import NOT_A_DIAGNOSIS
from lisa_companion.screening.measures import MEASURES
from lisa_companion.screening.model import Questionnaire, Result
from lisa_companion.web import guard
from lisa_companion.web.engine import EngineSetupError, build_engine
from lisa_companion.web.settings import Settings

PRIVACY_URL = "https://github.com/rohitgollarahalli/lisa/blob/master/docs/privacy.md"
PAGES = ("Chat", "Check-in", "History")
OTHER = "OTHER"  # any country without verified helplines: the generic findahelpline.com text
DELETE_WORD = "DELETE"
GREETING = (
    "Hi, I'm Lisa. I'm a computer program, not a person, and I can't give medical advice.\n"
    "Please answer in full sentences rather than one or two words.\n\n"
    "Hello. How are you feeling today?"
)
CHECKIN_HINT = "If you would like a short, validated questionnaire, open the Check-in page."
GOODBYE = (
    "Take care of yourself. This chat is not saved anywhere; it is gone when you clear it "
    "or close the page."
)


def to_markdown(text: str) -> str:
    """Plain text with ``  - `` bullet lines as Markdown. Blank lines keep each paragraph and
    each bullet list apart, so the line after a list is not swallowed into its last item."""
    out: list[str] = []
    previous_bullet = False
    for line in text.split("\n"):
        if not line.strip():
            continue
        bullet = line.startswith("  - ")
        if out and not (bullet and previous_bullet):
            out.append("")
        out.append(line.strip() if bullet else line)
        previous_bullet = bullet
    return "\n".join(out)


def plain(text: str) -> str:
    """``text`` with every ASCII punctuation mark backslash-escaped, so Markdown shows it as
    it is (notes can hold a model name or an address from the command line)."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text)


def crisis_box(text: str) -> None:
    """Crisis information with an error style and a plain-text lead, so it never depends on
    colour alone."""
    st.error("**Support is available right now.**\n\n" + to_markdown(text))


def country_label(code: str) -> str:
    if code == OTHER:
        return "Other (not listed)"
    name = COUNTRIES[code].name.removeprefix("the ")
    return code if name == code else f"{name} ({code})"


def _initial_country(settings: Settings) -> str:
    code = normalize_country(settings.country)
    if code is None:
        return "US"
    return code if code in COUNTRIES else OTHER


def sidebar(settings: Settings) -> tuple[str, str]:
    """The always-visible side panel. Returns ``(page, country code)``."""
    options = ["US", *sorted(c for c in COUNTRIES if c != "US"), OTHER]
    box = st.sidebar.container(border=True)  # filled below, but shown first
    country = st.sidebar.selectbox(
        "Your country (for helplines)",
        options,
        index=options.index(_initial_country(settings)),
        format_func=country_label,
        key="country",
    )
    page = st.sidebar.radio("Page", PAGES, key="page")
    st.sidebar.markdown(DISCLAIMER)
    st.sidebar.markdown(
        "**Your data stays on this computer.** This page is served only to this computer, "
        "there is no tracking or analytics, and nothing is saved unless you choose to save "
        f"it, encrypted, with a passphrase. [What is stored where]({PRIVACY_URL})"
    )
    with box:
        st.markdown("**If you're struggling right now**")
        st.markdown(to_markdown("\n".join(helpline_lines(country))))
    return str(page), str(country)


# --- chat ---------------------------------------------------------------------------------


def _reset_chat() -> None:
    for key in ("engine", "engine_note", "engine_error"):
        st.session_state.pop(key, None)
    st.session_state.messages = []
    st.session_state.notices = []
    st.session_state.crisis_seen = False
    st.session_state.danger_seen = set()
    st.session_state.done = False


def _say_goodbye() -> None:
    st.session_state.done = True


def _ensure_chat(settings: Settings) -> None:
    state = st.session_state
    if "messages" not in state:
        _reset_chat()
    if "engine" in state:
        return
    try:
        engine, note = build_engine(settings, state.notices.append)
    except EngineSetupError as exc:
        state.engine_error = str(exc)
        engine, note = build_engine(Settings(), state.notices.append)
    state.engine = engine
    state.engine_note = note


def _answer(text: str, country: str) -> None:
    """Add the user's message and the reply. Same screen as ``conversation.session.run``: the
    message is checked first, and the engine is not called at all for crisis language."""
    state = st.session_state
    state.done = False  # the chat goes on, so the goodbye no longer applies
    state.messages.append({"role": "user", "text": text, "crisis": False})
    if needs_crisis_reply(text):
        reply = Reply(crisis_message(country), crisis=True)
    elif (danger := needs_danger_reply(text)) is not None:
        reply = Reply("", danger=danger)
    else:
        with st.spinner("Thinking..."):
            reply = state.engine.respond(text)
    shown = reply.text
    if reply.crisis:
        # The full message once, then the reminder.
        shown = crisis_reminder(country) if state.crisis_seen else crisis_message(country)
        state.crisis_seen = True
        state.crisis_ever = True  # not undone by Clear: the person has seen it
    elif reply.danger:
        seen = state.setdefault("danger_seen", set())
        shown = (
            danger_reminder(reply.danger, country)
            if reply.danger in seen
            else danger_message(reply.danger, country)
        )
        seen.add(reply.danger)
    state.messages.append({"role": "assistant", "text": shown, "crisis": reply.crisis})


def chat_page(settings: Settings, country: str) -> None:
    st.header("Chat")
    _ensure_chat(settings)
    state = st.session_state
    st.write(
        "A simple reflective chat. It is not a therapist and cannot give advice. "
        "Nothing you type here is saved: the conversation is kept in this browser session "
        "only, and is gone when you clear it or close the page."
    )
    # The new message is handled before the notices are drawn, so a notice caused by this
    # turn (the local model stopped answering) shows now, above the reply it explains.
    prompt = st.chat_input("Type a message", max_chars=MAX_MESSAGE_CHARS)
    if prompt and prompt.strip():
        _answer(prompt.strip(), country)
    if state.get("engine_error"):
        st.warning(plain(f"{state.engine_error}. Using the simple built-in engine instead."))
    if state.get("engine_note"):
        st.info(plain(state.engine_note))
    for notice in state.notices:
        st.info(plain(notice))

    with st.chat_message("assistant"):
        st.text(GREETING)
        st.text(CHECKIN_HINT)
    for message in state.messages:
        with st.chat_message(message["role"]):
            if message["crisis"]:
                crisis_box(message["text"])
            else:
                # Plain text on purpose: never render Markdown or HTML from a model.
                st.text(message["text"])
    left, right = st.columns(2)
    left.button("Clear conversation", on_click=_reset_chat)
    right.button("I'm done", on_click=_say_goodbye, key="im-done")
    if state.get("done"):
        # Same as `lisa chat`: a goodbye, and after any crisis message (in the chat, or the
        # self-harm question of a check-in; Clear does not undo it) the short helplines line
        # stays the last thing shown. Nothing is cleared or saved here.
        st.text(GOODBYE)
        if state.get("crisis_ever"):
            crisis_box(crisis_reminder(country))


# --- check-in -----------------------------------------------------------------------------


def _forget_answers(prefix: str = "") -> None:
    """Drop the kept answers (and their widget values) whose key starts with ``prefix``."""
    state = st.session_state
    kept = state.get("answers", {})
    for key in [k for k in (*kept, *state) if k.startswith(("item-", "difficulty-"))]:
        if key.startswith(("item-" + prefix, "difficulty-" + prefix)) or not prefix:
            kept.pop(key, None)
            state.pop(key, None)


def _start_checkin(measure_id: str, keep_current: bool = False) -> None:
    """Start a questionnaire. ``keep_current`` holds on to the result on screen, for saving
    later with the follow-up's (the WHO-5 before the PHQ-9)."""
    state = st.session_state
    stored = state.get("checkin_result")
    # Not carried if it was already saved from its own results page.
    carry = keep_current and not state.get("saved")
    state.earlier_results = [stored[1]] if carry and stored is not None else []
    state.earlier_for = measure_id
    state.pop("saved", None)
    state.pop("early_saved", None)
    state.checkin_result = None
    state.pop("self_harm_seen", None)  # a new questionnaire starts with nothing shown yet
    st.session_state.measure = measure_id
    st.session_state.measure_choice = measure_id
    _forget_answers(measure_id)


def _new_checkin() -> None:
    state = st.session_state
    _forget_answers()
    _start_checkin(state.get("measure_choice", "phq9"))
    state.pop("saved", None)
    state.earlier_results = []
    state.pop("early_saved", None)


def _go_back() -> None:
    """From the result back to the questions. The answers stay (``_choice`` restores them) and
    so does ``self_harm_seen``: a crisis message once shown cannot be taken back."""
    state = st.session_state
    state.checkin_result = None


def _choice(
    label: str,
    options: tuple[str, ...],
    key: str,
    *,
    horizontal: bool = True,
    numbered: bool = False,
) -> int | None:
    """A radio whose answer is also kept outside the widget. Streamlit forgets a widget's
    value when its page is not drawn; the kept copy puts it back when you return."""
    state = st.session_state
    kept = state.setdefault("answers", {})
    if key not in state and kept.get(key) is not None:
        state[key] = kept[key]
    value = st.radio(
        label,
        range(len(options)),
        index=None,  # no answer is pre-selected
        format_func=lambda value: f"{value} · {options[value]}" if numbered else options[value],
        key=key,
        horizontal=horizontal,
    )
    kept[key] = value
    return value  # type: ignore[no-any-return]


def checkin_page(country: str) -> None:
    st.header("Check-in")
    state = st.session_state
    stored: tuple[str, Result] | None = state.get("checkin_result")
    if stored is not None:
        show_results(MEASURES[stored[0]], stored[1], country)
        return
    # Streamlit drops the "measure" widget key while another page is shown; the choice is kept.
    if state.get("measure", state.get("measure_choice")) != state.get("earlier_for"):
        state.earlier_results = []  # another questionnaire: the held result does not follow it
    earlier: list[Result] = state.get("earlier_results", [])
    if state.get("early_saved") and not earlier:
        st.success(state.early_saved)
    if earlier:
        st.info(
            f"Your {MEASURES[earlier[0].measure_id].name} result is not saved yet. You can save "
            "it now, or together with the result of the questionnaire below. Switching to another "
            "questionnaire drops it."
        )
        save_section(earlier, early=True)

    st.write(
        f"{NOT_A_DIAGNOSIS} Nothing you answer is saved unless you choose to save the result "
        "at the end."
    )
    if "measure" not in state and "measure_choice" in state:
        state.measure = state.measure_choice
    measure = st.radio(
        "Questionnaire",
        list(MEASURES),
        format_func=lambda m: f"{MEASURES[m].name} ({len(MEASURES[m].items)} questions)",
        key="measure",
    )
    state.measure_choice = measure
    q = MEASURES[str(measure)]
    st.subheader(q.name)
    st.write(q.stem)
    st.caption(q.credit)
    answers: list[int | None] = []
    for number, item in enumerate(q.items, start=1):
        answer = _choice(
            f"{number}. {item}",
            q.options,
            f"item-{q.id}-{number}",
            numbered=q.higher_is_better,  # the stem says "higher numbers mean better"
        )
        answers.append(answer)
        if is_self_harm_answer(q, number - 1, answer):
            state.self_harm_seen = {*state.get("self_harm_seen", ()), q.id}
            state.crisis_ever = True
        if q.self_harm_item == number - 1 and q.id in state.get("self_harm_seen", ()):
            # Right away, before the rest of the questions and before submitting. It stays
            # even if the answer is changed to zero: shown once, it is not taken back.
            crisis_box(crisis_message(country, closing=ITEM_CLOSING))
    difficulty = None
    if q.difficulty_question and any(a for a in answers):
        difficulty = _choice(q.difficulty_question, q.difficulty_options, f"difficulty-{q.id}")

    if st.button("See my result", type="primary"):
        missing = [str(n) for n, a in enumerate(answers, start=1) if a is None]
        if missing:
            st.error(f"Please answer question {', '.join(missing)} first.")
        elif q.difficulty_question and any(answers) and difficulty is None:
            st.error("Please answer the last question about how difficult these problems are.")
        else:
            scored = [a for a in answers if a is not None]
            state.checkin_result = (q.id, q.score(scored, difficulty))
            state.pop("saved", None)
            st.rerun()


def show_results(q: Questionnaire, result: Result, country: str) -> None:
    view = describe_results(q, result, country)
    if view.crisis:
        crisis_box(view.crisis)
    st.subheader(view.title)
    st.write(view.not_a_diagnosis)
    if view.difficulty_line:
        st.write(view.difficulty_line)
    st.markdown(f"**What it means:** {view.meaning}")
    st.markdown(f"**What to do next:** {view.next_step}")
    if result.offer_full:
        full = MEASURES[result.offer_full]
        if q.follow_up_when_low:
            st.info(
                f"A low {q.name} score is worth following with a depression screen ({full.name})."
            )
        else:
            st.info(f"This score suggests taking the full {full.name} for a fuller picture.")
        st.button(
            f"Take the {full.name} now",
            on_click=_start_checkin,
            args=(result.offer_full, q.follow_up_keeps_result),
        )
    st.subheader("Looking after yourself")
    st.write(view.self_care_heading)
    st.markdown("\n".join(f"- {t.text} ([{t.source}]({t.url}))" for t in view.self_care))
    st.subheader("If you need to talk to someone")
    st.markdown("\n".join(f"- {line}" for line in view.helplines))
    st.write(view.disclaimer_line)
    st.caption(view.source_line)
    st.caption(view.credit)
    if view.crisis:
        crisis_box(view.crisis)
    if needs_changed_answer_reminder(result, q.id in st.session_state.get("self_harm_seen", ())):
        # A self-harm answer was given and then changed to zero: the result is normal, but the
        # helplines are repeated, as the command line does.
        st.warning(to_markdown(crisis_reminder(country)))
    save_section([*st.session_state.get("earlier_results", []), result])
    if not st.session_state.get("saved"):
        st.button("Change my answers", on_click=_go_back)
    st.button("Start a new check-in", on_click=_new_checkin)


def _passphrase_problem(passphrase: str, again: str | None) -> str | None:
    try:
        vault.check_new_passphrase(passphrase)
    except vault.VaultError as exc:
        return f"Not accepted: {exc}."
    if again is not None and again != passphrase:
        return "The two passphrases did not match."
    return None


def _forget_unlocked() -> None:
    """Drop the unlocked history, and what unlocking showed about the old folder's history.
    The passphrase itself is never kept: see ``_old_proofs``."""
    st.session_state.pop("vault", None)
    st.session_state.pop("old_proven", None)


RELOCK = "The history was locked for safety. Enter your passphrase again."


def _relock(exc: vault.VaultError) -> str:
    """The unlocked history in this session no longer matches the file: forget it."""
    _forget_unlocked()
    return f"{exc}. {RELOCK}"


def _save(results: list[Result], passphrase: str, again: str | None) -> tuple[bool, str]:
    """Add ``result`` to the history, creating it if needed. ``(saved, message)``."""
    was_unlocked = st.session_state.get("vault") is not None
    try:
        opened = st.session_state.get("vault")
        if opened is None and vault.Vault.exists():
            opened = vault.Vault.open(passphrase)
        elif opened is None:
            problem = _passphrase_problem(passphrase, again)
            if problem:
                return False, problem + " Nothing was saved."
            opened = vault.Vault.create(passphrase)
        for item in results:
            opened.add(item)
    except vault.WrongPassphraseError as exc:
        return False, f"{exc}. Nothing was saved. Your existing history was not changed."
    except vault.VaultError as exc:
        if was_unlocked:
            return False, f"{_relock(exc)} Nothing was saved."
        return False, f"{exc}. Nothing was saved."
    return True, "Saved to your encrypted history on this computer."


def save_section(results: list[Result], early: bool = False) -> None:
    what = "this result" if len(results) == 1 else f"these {len(results)} results"
    if not early and st.session_state.get("saved"):
        st.success(st.session_state.saved)
        return
    with st.expander("Save to my encrypted history"):
        problem = st.session_state.pop("save_problem", None)
        if problem:
            st.error(plain(problem))
        try:
            exists = vault.Vault.exists()
        except vault.VaultError as exc:
            st.error(f"{exc}. Saving is not available.")
            return
        unlocked = st.session_state.get("vault") is not None
        if unlocked:
            st.write("Your history is unlocked in this session, so no passphrase is needed.")
        elif exists:
            st.write("Enter the passphrase of your existing history to add " + what + ".")
        else:
            st.write(
                "This creates an encrypted history file on this computer, protected by a "
                "passphrase you choose. " + vault.NO_RECOVERY_WARNING
            )
        with st.form("save-form", clear_on_submit=True):
            passphrase = again = None
            if not unlocked:
                passphrase = st.text_input("Passphrase", type="password")
                if not exists:
                    again = st.text_input("Type the passphrase again", type="password")
            submitted = st.form_submit_button(f"Save {what}")
        if submitted:
            saved, message = _save(results, passphrase or "", again)
            if saved:
                if early:  # the later save then covers only the questionnaire taken next
                    st.session_state.early_saved = message
                    st.session_state.earlier_results = []
                else:
                    st.session_state.saved = message
                st.rerun()
            if st.session_state.get("vault") is None and unlocked:
                st.session_state.save_problem = message  # redraw with the passphrase fields
                st.rerun()
            st.error(plain(message))


# --- history ------------------------------------------------------------------------------


def _lock() -> None:
    _forget_unlocked()


def _other_folder_with_files() -> Path | None:
    """The other default data folder, if it holds Lisa files that a delete will remove."""
    try:
        other = vault.other_default_dir()
        if other is not None and any(p.name != vault.LOCK_NAME for p in vault.owned_files(other)):
            return other
    except (vault.VaultError, OSError):
        pass
    return None


def _old_history_folder() -> Path | None:
    """The other default data folder, if it holds a history file of its own."""
    try:
        other = vault.other_default_dir()
        if other is not None and any(
            p.name in (vault.FILE_NAME, vault.LEGACY_FILE_NAME) for p in vault.owned_files(other)
        ):
            return other
    except (vault.VaultError, OSError):
        pass
    return None


def _old_proofs(passphrase: str) -> dict[str, str]:
    """Which history files in the old folder ``passphrase`` opens: ``{path: fingerprint}``.

    Called once, at unlock, while the passphrase is in hand. Only this result is kept in the
    session, never the passphrase: "Delete my history" later deletes an old history file
    without asking again only if it is listed here and its fingerprint (SHA-256 of the
    encrypted file) is unchanged. Each file is checked on its own; one that does not open,
    for any reason, is simply not listed.
    """
    old = _old_history_folder()
    proofs: dict[str, str] = {}
    for path in vault.history_files(old) if old is not None else []:
        try:
            proofs[str(path)] = vault.passphrase_proof(path, passphrase)
        except (vault.VaultError, OSError):
            continue
    return proofs


# Why an old history file was kept by a delete.
WRONG, LINK, FOLDER, DAMAGED = "wrong", "link", "folder", "damaged"
CHANGED = "changed"  # proven at unlock, but the locked re-check before the wipe kept it
READONLY = "read-only"  # proven, but the file or its folder cannot be changed
FAILED = "error"  # proven, but something went wrong while wiping or removing it
# What the delete itself says about a file it kept, in the words of the reasons above.
_REPORT_REASONS = {
    vault.CHANGED: CHANGED,
    vault.READ_ONLY: READONLY,
    vault.ERROR: FAILED,
    vault.NOT_PROVEN: WRONG,
}
Kept = tuple[Path, str, str]  # the file, one of the four reasons above, and the detail


def _why_kept(path: Path, proofs: dict[str, str], passphrases: list[str]) -> tuple[str, str, str]:
    """``("", "", fingerprint)`` when this old history file is proven to be the user's: it
    opened at unlock and has not changed since, or a passphrase typed now opens it. Otherwise
    ``(reason, detail, "")``. The fingerprint is what ``delete_vault`` re-checks before it
    deletes the file.
    """
    if path.is_symlink():
        return LINK, "", ""
    proof = proofs.get(str(path))
    if proof is not None and vault.file_fingerprint(path) == proof:
        return "", "", proof
    try:
        vault.check_history_file(path)  # with no passphrase to try, still tell damage apart
        for passphrase in passphrases:
            if not passphrase:
                continue
            try:
                fingerprint = vault.passphrase_proof(path, passphrase)
            except vault.WrongPassphraseError:
                continue
            return "", "", fingerprint
    except vault.VaultLocationError as exc:
        return FOLDER, str(exc), ""
    except (vault.VaultError, OSError) as exc:
        return DAMAGED, str(exc) or "it cannot be opened", ""
    return WRONG, "", ""


def _unproven(
    folder: Path, proofs: dict[str, str], passphrases: list[str]
) -> tuple[list[Kept], dict[str, str]]:
    """The history files in the old ``folder`` that a delete must leave alone, and the proven
    ones as ``{name: fingerprint}``: the only old files the delete is told it may remove.
    Both file names are checked one by one: proof for one says nothing about the other."""
    kept: list[Kept] = []
    proven: dict[str, str] = {}
    for path in vault.history_files(folder):
        reason, detail, fingerprint = _why_kept(path, proofs, passphrases)
        if reason:
            kept.append((path, reason, detail))
        else:
            proven[path.name] = fingerprint
    return kept, proven


TERMINAL = "run `lisa history delete` in a terminal: that needs no passphrase."


_NOT_OPENED = "None of the passphrases you gave opens it"
# A history created in this session was never compared with the old folder's files.
_NOT_CHECKED = "No passphrase was checked against it"


def _kept_text(kept: list[Kept], in_use: Path | None, tried: bool = True) -> str:
    """What to say when the other default folder still holds a history after a delete."""
    parts = []
    for path, reason, detail in kept:
        uses = ", and Lisa now uses it" if path == in_use else ""
        text = f"another history is still at {path}{uses}. "
        if reason == LINK:
            text += (
                "That file is a symbolic link, which Lisa never follows or deletes, here or "
                "in a terminal. Remove the link yourself."
            )
        elif reason == FOLDER:
            text += (
                f"Lisa will not open its folder: {detail}. Fix the folder's permissions "
                f"first (for example `chmod 700 {path.parent}`), then delete again here, or "
                + TERMINAL
            )
        elif reason == DAMAGED:
            text += (
                f"Lisa cannot open that file ({detail}), so no passphrase can show it is "
                "yours and this page cannot delete it. To remove it, " + TERMINAL
            )
        elif reason == CHANGED:
            text += (
                "It was proven to be yours, but it changed or was replaced before it could "
                "be wiped, so it was left alone. Unlock and delete again, or " + TERMINAL
            )
        elif reason == READONLY:
            text += (
                "It was proven to be yours, but it could not be changed (it is read-only, or "
                "so is its folder or disk), so it was left alone. Make it writable and delete "
                "again, or " + TERMINAL
            )
        elif reason == FAILED:
            text += (
                "It was proven to be yours, but an error stopped the delete, so it was left "
                "alone and may be partly overwritten. Delete again, or " + TERMINAL
            )
        elif path == in_use:
            text += (
                f"{_NOT_OPENED if tried else _NOT_CHECKED}, so it was left alone. To delete "
                "it too, type its passphrase and delete again, or " + TERMINAL
            )
        else:
            text += (
                f"{_NOT_OPENED if tried else _NOT_CHECKED}, so it was left alone. To delete "
                "it too, " + TERMINAL
            )
        parts.append(text)
    return "NOT everything was deleted: " + " Also, ".join(parts)


def _delete_history() -> None:
    """Delete the file, but only for someone who has the passphrase: the unlocked history of
    this session (checked against the file once more) or a passphrase typed here."""
    try:
        _delete_checked()
    finally:  # whatever happened, a typed passphrase does not stay in the session
        st.session_state["delete-pass"] = ""
        st.session_state["delete-old-pass"] = ""


def _delete_checked() -> None:
    state = st.session_state
    typed = str(state.get("delete-confirm", "")).strip()
    if typed != DELETE_WORD:
        state.delete_message = ("error", f"Not deleted. Type {DELETE_WORD} exactly to confirm.")
        return
    kept: list[Kept] = []
    proven: dict[str, str] = {}
    tried = True
    report = vault.DeleteReport()
    try:
        opened = state.get("vault")
        if opened is not None:
            opened.refresh()
        elif not state.get("delete-pass"):
            state.delete_message = (
                "error",
                "Not deleted. Enter your history passphrase too: deleting needs it.",
            )
            return
        else:
            vault.Vault.open(str(state["delete-pass"]))
        # The old folder can hold other histories with their own passphrases. Each history
        # file there is deleted only if it is proven to be this user's: it opened with the
        # passphrase at unlock (most people used one passphrase for both, and the old
        # history would otherwise become the one in use), or with one typed here. Stray
        # files there need no passphrase.
        old = _old_history_folder()
        if old is not None:
            typed_now = [str(state.get(key) or "") for key in ("delete-pass", "delete-old-pass")]
            tried = "old_proven" in state or any(typed_now)
            kept, proven = _unproven(old, dict(state.get("old_proven") or {}), typed_now)
        also = _other_folder_with_files() if not kept else None
        # Only the proven names go: a file that appears or changes after this is kept.
        deleted, partial = vault.delete_vault(old_history=proven, report=report), ""
    except vault.WrongPassphraseError as exc:
        state.delete_message = ("error", f"{exc}. Not deleted. Your history was not changed.")
        return
    except vault.PartialDeleteError as exc:
        deleted, partial = True, str(exc)
    except vault.MultiFolderError as exc:
        if not exc.live_deleted:
            # The file in use may already be overwritten: forget the unlocked copy.
            text = _relock(exc) if state.get("vault") is not None else f"{exc}."
            state.delete_message = ("error", f"{text} Your history in use was not deleted.")
            return
        deleted, partial = True, str(exc)  # the live history is gone: forget it like a delete
    except vault.VaultError as exc:
        state.delete_message = ("error", f"{exc}. Not deleted.")
        if state.get("vault") is not None:
            state.delete_message = ("error", f"{_relock(exc)} Not deleted.")
        return
    # Say what the delete really did: a file the locked re-check kept is not "deleted".
    listed = {path for path, _, _ in kept}
    kept += [
        (path, _REPORT_REASONS.get(report.reasons.get(path, ""), CHANGED), "")
        for path in report.kept
        if path not in listed
    ]
    _forget_unlocked()
    for key in ("saved", "save_problem"):
        state.pop(key, None)
    state["delete-confirm"] = ""
    if deleted:
        # "Deleted." only when nothing of Lisa's is left; otherwise say first what remains.
        text = vault.DELETE_NOTE
        if also is not None and not partial:
            text += f" The Lisa files in the other default folder, {also}, were deleted too."
        if report.unwiped:
            names = ", ".join(str(path) for path in report.unwiped)
            text += (
                f" Deleted, but not overwritten first (it is read-only, or the overwrite "
                f"failed): {names}. Its bytes may still be recoverable from the disk."
            )
        note = remind.leftover_note()
        text += " " + note if note else ""
        left = vault.remaining_history()
        if kept:
            lead = f"{partial}. " if partial else "Your history in use was deleted. "
            state.delete_message = ("warning", f"{lead}{_kept_text(kept, left, tried)} {text}")
        elif left is not None:
            lead = f"{partial}. " if partial else "Your history in use was deleted. "
            state.delete_message = ("warning", f"{lead}{vault.remaining_text(left)}. {text}")
        elif partial:
            state.delete_message = ("warning", f"Not everything was deleted. {partial}. {text}")
        elif report.unwiped:
            state.delete_message = ("warning", f"Deleted, with a caveat. {text}")
        else:
            state.delete_message = ("success", f"Deleted. {text}")
    elif kept:
        state.delete_message = ("warning", _kept_text(kept, vault.remaining_history(), tried))
    else:
        note = remind.leftover_note()
        state.delete_message = (
            "info",
            "There was no saved history to delete." + (" " + note if note else ""),
        )


def _show_records(records: list[dict[str, Any]], country: str) -> None:
    import pandas as pd

    if any(r["self_harm"] for r in records):
        crisis_box(crisis_message(country))
    if not records:
        st.write("No saved results yet.")
        return
    rows = []
    for r in records:
        m = MEASURES.get(r["measure"])
        rows.append(
            {
                "When (UTC)": pd.to_datetime(r["timestamp"]).tz_localize(None),
                "Measure": m.name if m else r["measure"],
                "Total": r["total"],
                "Out of": m.max_total if m else None,
                "Percent": f"{m.percent(r['total'])}%" if m and m.percent_multiplier else "",
                "Band": r["band"],
                "Thoughts of self-harm reported": "Yes" if r["self_harm"] else "No",
            }
        )
    frame = pd.DataFrame(rows)
    st.subheader("Saved results")
    st.dataframe(frame, hide_index=True)
    st.subheader("Totals over time")
    for measure in MEASURES.values():
        part = frame[frame["Measure"] == measure.name]
        if len(part) >= 2:
            direction = "higher is better" if measure.higher_is_better else "lower is better"
            st.write(
                f"{measure.name} total (0 to {measure.max_total}, {direction}), oldest to newest"
            )
            st.line_chart(part, x="When (UTC)", y="Total")
    trend = trend_lines(records)
    if trend:
        st.write("Trend (oldest to newest):")
        st.markdown("\n".join(f"- {line}" for line in trend))
    else:
        st.write("A trend appears once you have saved two results for the same measure.")
    st.write(f"{NOT_A_DIAGNOSIS} Talk to a health professional about any worries.")


def history_page(country: str) -> None:
    st.header("History")
    state = st.session_state
    message = state.pop("delete_message", None)
    if message is not None:
        show = {"success": st.success, "info": st.info, "warning": st.warning}.get(
            message[0], st.error
        )
        show(plain(message[1]))
    try:
        exists = vault.Vault.exists()
    except vault.VaultError as exc:
        st.error(f"{exc}.")
        return
    if not exists:
        _forget_unlocked()
        st.info(
            "No saved history yet. After a check-in you can choose to save the result "
            "here, encrypted with a passphrase of your choice."
        )
        return

    st.write(
        f"For your safety the history locks itself after {guard.IDLE_LOCK_SECONDS // 60} "
        "minutes without activity. Locking only forgets the passphrase-derived key held in "
        "this browser session; your saved file is not changed."
    )
    opened = state.get("vault")
    records: list[dict[str, Any]] = []
    if opened is not None:
        try:  # other programs may have added records, or replaced the file
            records = opened.refresh()
        except vault.VaultError as exc:
            st.error(plain(_relock(exc)))
            opened = None
    if opened is None:
        st.write("Your history is encrypted. Enter your passphrase to open it.")
        with st.form("unlock-form", clear_on_submit=True):
            passphrase = st.text_input("History passphrase", type="password")
            submitted = st.form_submit_button("Unlock")
        if submitted:
            try:
                opened_now = vault.Vault.open(passphrase)
                # Checked now, while the passphrase is in hand; only the result is kept.
                # Before the vault is stored, so a failure here cannot leave it unlocked
                # with no proofs.
                proofs = _old_proofs(passphrase)
                state.vault = opened_now
                state.old_proven = proofs
            except vault.WrongPassphraseError as exc:
                st.error(f"{exc}. Try again.")
            except vault.VaultError as exc:
                st.error(f"{exc}.")
            else:
                st.rerun()
    else:
        st.button("Lock", on_click=_lock)
        _show_records(records, country)

    st.subheader("Delete my history")
    st.write(
        "This permanently deletes your saved history from this computer. "
        "It needs your passphrase: unlock the history first, or type it here."
    )
    if opened is None:
        st.text_input("History passphrase (needed to delete)", type="password", key="delete-pass")
    if _old_history_folder() is not None:
        st.text_input(
            "Passphrase of the other history in the old folder (only if it differs)",
            type="password",
            key="delete-old-pass",
        )
    st.text_input(f"Type {DELETE_WORD} to confirm", key="delete-confirm")
    st.button("Delete my history", on_click=_delete_history)


def _refuse(settings: Settings) -> None:
    """Shown instead of the app when the page was not reached through this computer's own
    address. Plain text only, and the helplines, so nobody is left without them."""
    st.text(f"This page must be opened at http://127.0.0.1:{settings.port}")
    st.text("\n".join(helpline_lines(_initial_country(settings))))


def _lock_if_idle() -> bool:
    """Forget the unlocked history once ``guard.IDLE_LOCK_SECONDS`` have passed since the
    last interaction. True when it just locked. Does not touch the activity clock."""
    state = st.session_state
    last = state.get("last_active")
    if state.get("vault") is None or last is None or not guard.is_idle(last, guard.now()):
        return False
    _forget_unlocked()
    state.lock_notice = (
        f"Your history was locked after {guard.IDLE_LOCK_SECONDS // 60} minutes "
        "without activity. Enter your passphrase to open it again."
    )
    return True


def _auto_lock() -> None:
    """Every full script run is an interaction (the user clicked or typed something), so it
    first applies a pending lock, then restarts the clock."""
    _lock_if_idle()
    st.session_state.last_active = guard.now()


@st.fragment(run_every=guard.IDLE_CHECK_SECONDS)
def _idle_watch() -> None:
    """Runs in the browser's timer with no user interaction, only while the history is
    unlocked. Fragment reruns are not interactions, so they never restart the clock. When
    the time is up the whole app reruns so the decrypted records leave the page; the chat
    and check-in answers are kept in the session, so nothing else is lost."""
    if _lock_if_idle() or st.session_state.get("vault") is None:
        st.rerun()  # also when the key went away some other way: this watcher is then not needed


def main() -> None:
    st.set_page_config(page_title="Lisa", initial_sidebar_state="expanded")
    settings = Settings.from_env()
    if not guard.host_allowed(guard.request_host(), settings.port):
        _refuse(settings)
        return
    _auto_lock()
    if st.session_state.get("vault") is not None:
        _idle_watch()
    page, country = sidebar(settings)
    st.title("Lisa")
    notice = st.session_state.pop("lock_notice", None)
    if notice:
        st.info(notice)  # on every page: the lock can fire while the user is on another one
    if page == "Chat":
        chat_page(settings, country)
    elif page == "Check-in":
        checkin_page(country)
    else:
        history_page(country)


main()
