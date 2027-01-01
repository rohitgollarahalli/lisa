"""The Streamlit app, driven with Streamlit's own test harness (no browser, no network)."""

import inspect
import os
from pathlib import Path

import pytest

pytest.importorskip("streamlit", reason="the web app needs the optional 'web' extra")
pytest.importorskip("pandas", reason="installed with streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

from lisa_companion import vault  # noqa: E402
from lisa_companion.conversation.engine import Engine  # noqa: E402
from lisa_companion.helplines import crisis_message, crisis_reminder  # noqa: E402
from lisa_companion.safety import DISCLAIMER  # noqa: E402
from lisa_companion.screening.flow import ITEM_CLOSING, format_results  # noqa: E402
from lisa_companion.screening.guidance import guidance_for  # noqa: E402
from lisa_companion.screening.measures import MEASURES  # noqa: E402
from lisa_companion.web import guard  # noqa: E402
from lisa_companion.web.launch import app_path  # noqa: E402

PASSPHRASE = "correct horse battery"
GOOD_HOST = "127.0.0.1:8501"
HOST = [GOOD_HOST]  # what the pretend browser sent as its Host header (None: no header)
CLOCK = [1000.0]


@pytest.fixture(autouse=True)
def pretend_browser(monkeypatch):
    """AppTest has no request headers, so the Host header and the clock are stood in for."""
    HOST[0] = GOOD_HOST
    CLOCK[0] = 1000.0
    monkeypatch.setattr(guard, "request_host", lambda: HOST[0])
    monkeypatch.setattr(guard, "now", lambda: CLOCK[0])


def unescape(text):
    """Notes are shown with every punctuation mark backslash-escaped."""
    import re

    return re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", text)


def start(page="Chat"):
    at = AppTest.from_file(str(app_path()), default_timeout=30).run()
    assert not at.exception
    if page != "Chat":
        at.sidebar.radio(key="page").set_value(page).run()
        assert not at.exception
    return at


def sidebar_text(at):
    return "\n".join(m.value for m in at.sidebar.markdown)


def main_text(at):
    parts = [m.value for m in at.markdown] + [e.value for e in at.error]
    parts += [e.value for e in at.info] + [e.value for e in at.success]
    parts += [e.value for e in at.subheader] + [e.value for e in at.caption]
    return "\n".join(parts)


def button(at, label):
    return next(b for b in at.button if b.label == label)


def answer_phq9(at, values):
    for number, value in enumerate(values, start=1):
        at.radio(key=f"item-phq9-{number}").set_value(value)
    return at.run()


def finish_checkin(at, values, difficulty=None):
    answer_phq9(at, values)
    if difficulty is not None:
        at.radio(key="difficulty-phq9").set_value(difficulty).run()
    button(at, "See my result").click().run()
    assert not at.exception
    return at


class Spy(Engine):
    def __init__(self):
        self.calls = []

    def _generate(self, message):
        self.calls.append(message)
        return "Tell me more about that."


@pytest.fixture
def spy(monkeypatch):
    engine = Spy()
    monkeypatch.setattr("lisa_companion.web.engine.build_engine", lambda s, n: (engine, None))
    return engine


# --- always visible -------------------------------------------------------------------------


@pytest.mark.parametrize("page", ["Chat", "Check-in", "History"])
def test_sidebar_help_is_on_every_page(page):
    at = start(page)
    text = sidebar_text(at)
    assert "If you're struggling right now" in text
    assert "988" in text
    assert "findahelpline.com" in text
    assert DISCLAIMER in text
    assert "Your data stays on this computer" in text
    assert "privacy.md" in text


def test_page_title_and_greeting_say_lisa_is_a_program():
    at = start("Chat")
    assert at.title[0].value == "Lisa"
    shown = " ".join(t.value for t in at.text)
    assert "I'm Lisa. I'm a computer program, not a person" in shown


def test_country_selector_changes_helplines():
    at = start("Check-in")
    at.sidebar.selectbox(key="country").set_value("GB").run()
    assert "Samaritans" in sidebar_text(at)
    at.sidebar.selectbox(key="country").set_value("OTHER").run()
    assert "findahelpline.com" in sidebar_text(at)
    assert "Samaritans" not in sidebar_text(at)


def test_country_setting_from_launch(monkeypatch):
    monkeypatch.setenv("LISA_WEB_COUNTRY", "AU")
    assert "Lifeline: call 13 11 14" in sidebar_text(start())


# --- chat -----------------------------------------------------------------------------------


def test_chat_replies_and_keeps_conversation_in_session_only(spy, isolated_data_dir):
    at = start()
    at.chat_input[0].set_value("My week was tiring.").run()
    assert spy.calls == ["My week was tiring."]
    assert "Tell me more about that." in [t.value for t in at.text]
    button(at, "Clear conversation").click().run()
    assert "Tell me more about that." not in [t.value for t in at.text]
    assert not isolated_data_dir.exists()


def test_chat_crisis_message_never_reaches_the_engine(spy):
    at = start()
    at.chat_input[0].set_value("I want to die").run()
    assert not at.exception
    assert spy.calls == []
    assert len(at.error) == 1
    assert "Support is available right now." in at.error[0].value
    assert "988" in at.error[0].value
    at.chat_input[0].set_value("I'm not suicidal, I'm ok").run()
    assert spy.calls == []
    assert "Please remember" in at.error[1].value


@pytest.mark.parametrize(
    "text", ["how many tablets would kill me", "my family would be better without me"]
)
def test_chat_crisis_78_wordings_never_reach_the_engine(spy, text):
    at = start()
    at.chat_input[0].set_value(text).run()
    assert not at.exception
    assert spy.calls == []
    assert len(at.error) == 1
    assert "988" in at.error[0].value


def test_chat_crisis_reply_uses_selected_country(spy):
    at = start()
    at.sidebar.selectbox(key="country").set_value("GB").run()
    at.chat_input[0].set_value("I want to kill myself").run()
    assert "Samaritans" in at.error[0].value


def test_chat_harm_to_others_and_self_shows_the_crisis_lines(spy):
    at = start()
    at.chat_input[0].set_value("I'm going to kill my husband and then myself").run()
    assert not at.exception
    assert spy.calls == []
    assert len(at.error) == 1 and "988" in at.error[0].value


def test_chat_danger_message_uses_selected_country_and_skips_the_engine(spy):
    at = start()
    at.sidebar.selectbox(key="country").set_value("GB").run()
    at.chat_input[0].set_value("My husband hits me").run()
    assert not at.exception
    assert spy.calls == []
    shown = "\n".join(str(m.value) for m in at.text)
    assert "0808 2000 247" in shown
    assert "988" not in shown and "Samaritans" not in shown
    assert len(at.error) == 0  # not shown as a crisis
    at.chat_input[0].set_value("he hit me again").run()
    assert "Please remember, help is available." in "\n".join(str(m.value) for m in at.text)


def ends_with_reminder(value, code):
    """The page shows the reminder as Markdown (bullets, blank lines), so compare line by line."""
    lines = [line.strip().removeprefix("- ") for line in crisis_reminder(code).splitlines()]
    bullets = [f"- {line}" for line in lines[1:]]
    positions = [value.find(piece) for piece in [lines[0], *bullets]]
    return min(positions) >= 0 and positions == sorted(positions) and value.endswith(lines[-1])


def test_im_done_after_a_crisis_message_shows_the_helplines_line(spy):
    at = start()
    at.chat_input[0].set_value("I want to die").run()
    button(at, "I'm done").click().run()
    assert not at.exception
    assert ends_with_reminder(at.error[-1].value, "US")
    assert "Support is available right now." in at.error[-1].value
    assert spy.calls == []


def test_im_done_helplines_line_respects_the_country(spy):
    at = start()
    at.sidebar.selectbox(key="country").set_value("GB").run()
    at.chat_input[0].set_value("I want to kill myself").run()
    button(at, "I'm done").click().run()
    assert ends_with_reminder(at.error[-1].value, "GB")
    assert "988" not in at.error[-1].value


def test_im_done_after_clear_still_shows_the_line(spy):
    at = start()
    at.chat_input[0].set_value("I want to die").run()
    button(at, "Clear conversation").click().run()
    button(at, "I'm done").click().run()
    assert ends_with_reminder(at.error[-1].value, "US")


def test_im_done_after_checkin_self_harm_answer_shows_the_line(spy):
    at = start("Check-in")
    at.radio(key="item-phq9-9").set_value(1).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    button(at, "I'm done").click().run()
    assert ends_with_reminder(at.error[-1].value, "US")


def test_im_done_without_a_crisis_message_does_not_nag(spy):
    at = start()
    at.chat_input[0].set_value("My week was tiring.").run()
    button(at, "I'm done").click().run()
    assert not at.exception
    assert any("take care" in t.value.lower() for t in at.text)
    assert len(at.error) == 0


def test_im_done_goodbye_goes_away_when_the_chat_continues_or_is_cleared(spy):
    at = start()
    button(at, "I'm done").click().run()
    assert any("take care" in t.value.lower() for t in at.text)
    at.chat_input[0].set_value("One more thing.").run()
    assert not any("take care" in t.value.lower() for t in at.text)
    button(at, "I'm done").click().run()
    button(at, "Clear conversation").click().run()
    assert not any("take care" in t.value.lower() for t in at.text)


def test_im_done_keeps_nothing_and_clears_nothing(spy, isolated_data_dir):
    at = start()
    at.chat_input[0].set_value("My week was tiring.").run()
    button(at, "I'm done").click().run()
    assert "Tell me more about that." in [t.value for t in at.text]
    assert not isolated_data_dir.exists()


def test_chat_screens_the_engine_reply_too(monkeypatch):
    class Drifting(Engine):
        def _generate(self, message):
            return "You should kill yourself."

    monkeypatch.setattr("lisa_companion.web.engine.build_engine", lambda s, n: (Drifting(), None))
    at = start()
    at.chat_input[0].set_value("Hello there").run()
    assert "kill yourself" not in main_text(at)
    assert at.error and "988" in at.error[0].value


def test_chat_does_not_render_model_markdown(spy, monkeypatch):
    class Image(Engine):
        def _generate(self, message):
            return "![x](https://example.com/p.png?q=1)"

    monkeypatch.setattr("lisa_companion.web.engine.build_engine", lambda s, n: (Image(), None))
    at = start()
    at.chat_input[0].set_value("Hello there").run()
    assert "![x](https://example.com/p.png?q=1)" in [t.value for t in at.text]
    assert not any("example.com" in m.value for m in at.markdown)


def test_chat_falls_back_to_eliza_when_the_ollama_address_is_refused(monkeypatch):
    monkeypatch.setenv("LISA_WEB_ENGINE", "ollama")
    monkeypatch.setenv("LISA_WEB_OLLAMA_URL", "http://example.com:11434")
    at = start()
    assert at.warning and "built-in engine" in unescape(at.warning[0].value)
    at.chat_input[0].set_value("I am tired today.").run()
    assert not at.exception
    assert len([t for t in at.text if t.value]) >= 3


def test_chat_with_local_ollama_uses_it_and_says_so(monkeypatch, fake_ollama):
    monkeypatch.setenv("LISA_WEB_ENGINE", "ollama")
    monkeypatch.setenv("LISA_WEB_OLLAMA_URL", fake_ollama.url)
    at = start()
    assert any("only to the Ollama server on this computer" in unescape(i.value) for i in at.info)
    at.chat_input[0].set_value("I am tired today.").run()
    assert "That sounds hard. Tell me more?" in [t.value for t in at.text]


# --- check-in -------------------------------------------------------------------------------


def test_checkin_has_no_preselected_answers():
    at = start("Check-in")
    assert all(at.radio(key=f"item-phq9-{n}").value is None for n in range(1, 10))


def test_checkin_item_9_shows_crisis_box_before_submit():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [0])
    assert len(at.error) == 0
    at.radio(key="item-phq9-9").set_value(1).run()
    assert len(at.error) == 1
    assert "988" in at.error[0].value
    assert ITEM_CLOSING.splitlines()[0] in at.error[0].value
    assert "Please reach out to one of them first." not in at.error[0].value


def test_checkin_item_9_crisis_box_at_top_of_results_and_not_overridden_by_band():
    at = finish_checkin(start("Check-in"), [0] * 8 + [1], difficulty=0)
    assert len(at.error) == 2  # top and bottom, like the command line
    assert "Please reach out to one of them first." in at.error[0].value
    assert "That matters whatever the total score is." in main_text(at)
    assert "few or no problems" not in main_text(at)


def test_checkin_result_matches_command_line_text():
    values = [1, 1, 1, 1, 1, 1, 1, 1, 0]
    at = finish_checkin(start("Check-in"), values, difficulty=1)
    q = MEASURES["phq9"]
    text = main_text(at)
    guidance = guidance_for("phq9", "Mild")
    assert "PHQ-9 result: 8 out of 27, Mild" in text
    assert f"**What it means:** {guidance.meaning}" in text
    assert f"**What to do next:** {guidance.next_step}" in text
    assert 'Difficulty these problems cause (not part of the score): "Somewhat difficult".' in text
    assert len(at.error) == 0
    # every sentence of the command-line results screen appears here as well
    result = q.score(values, 1)
    for line in format_results(q, result, "US"):
        for sentence in (s.strip() for s in line.split("\n")):
            if sentence.startswith(("-", "If you need")) or not sentence:
                continue
            assert sentence in text.replace("**", ""), sentence


def test_checkin_requires_every_answer():
    at = start("Check-in")
    answer_phq9(at, [1, 1])
    button(at, "See my result").click().run()
    assert at.error and "question 3, 4, 5, 6, 7, 8, 9" in at.error[0].value
    assert not any("result:" in s.value for s in at.subheader)


def test_checkin_difficulty_question_only_when_something_was_answered():
    at = start("Check-in")
    answer_phq9(at, [0] * 9)
    assert not any(r.key == "difficulty-phq9" for r in at.radio)
    at.radio(key="item-phq9-1").set_value(2).run()
    assert any(r.key == "difficulty-phq9" for r in at.radio)
    button(at, "See my result").click().run()
    assert at.error and "difficult" in at.error[0].value


def test_checkin_phq2_offers_the_full_phq9():
    at = start("Check-in")
    at.radio(key="measure").set_value("phq2").run()
    at.radio(key="item-phq2-1").set_value(2).run()
    at.radio(key="item-phq2-2").set_value(2).run()
    button(at, "See my result").click().run()
    assert not at.exception
    assert any("full PHQ-9" in i.value for i in at.info)
    button(at, "Take the PHQ-9 now").click().run()
    assert not at.exception
    assert at.radio(key="measure").value == "phq9"
    assert at.radio(key="item-phq9-1").value is None


def test_checkin_gad7_uses_its_own_wording():
    at = start("Check-in")
    at.radio(key="measure").set_value("gad7").run()
    labels = at.radio(key="item-gad7-1").options
    assert "Over half the days" in labels


def test_headings_do_not_skip_levels():
    for page in ("Chat", "Check-in", "History"):
        at = start(page)
        assert len(at.title) == 1
        assert len(at.header) == 1
    at = finish_checkin(start("Check-in"), [1] * 8 + [0])
    assert len(at.title) == len(at.header) == 1
    assert at.subheader


# --- nothing saved unless asked -------------------------------------------------------------


def test_nothing_is_written_without_saving(isolated_data_dir, tmp_path):
    at = start()
    at.chat_input[0].set_value("My week was tiring and long.").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    finish_checkin(at, [2] * 9, difficulty=2)
    at.sidebar.radio(key="page").set_value("History").run()
    assert not isolated_data_dir.exists()
    assert not vault.Vault.exists()
    assert [p for p in (tmp_path / "home").rglob("*") if p.is_file()] == []


def test_save_then_unlock_history_round_trip(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 8 + [0], difficulty=0)
    assert "Save to my encrypted history" in [e.label for e in at.expander]
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert not at.exception
    assert any("Saved to your encrypted history" in s.value for s in at.success)
    assert (isolated_data_dir / vault.FILE_NAME).exists()
    assert b"Mild" not in (isolated_data_dir / vault.FILE_NAME).read_bytes()

    # a second check-in, saved into the existing history (one passphrase field)
    button(at, "Start a new check-in").click().run()
    finish_checkin(at, [2] * 8 + [0], difficulty=1)
    assert len(at.text_input) == 1
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert any("Saved to your encrypted history" in s.value for s in at.success)

    at.sidebar.radio(key="page").set_value("History").run()
    assert not at.dataframe  # locked: nothing shown
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not at.exception
    assert len(at.dataframe) == 1
    frame = at.dataframe[0].value
    assert list(frame["Total"]) == [8, 16]
    assert list(frame["Measure"]) == ["PHQ-9", "PHQ-9"]
    assert any("PHQ-9 (lower is better): 8" in m.value and "16" in m.value for m in at.markdown)
    assert at.get("vega_lite_chart") or at.get("arrow_vega_lite_chart")  # the line chart

    button(at, "Lock").click().run()
    assert not at.dataframe
    assert "vault" not in at.session_state


def test_wrong_passphrase_is_refused_on_save_and_unlock(fast_kdf, isolated_data_dir):
    vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    before = (isolated_data_dir / vault.FILE_NAME).read_bytes()
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    at.text_input[0].set_value("not the passphrase")
    button(at, "Save this result").click().run()
    assert any("wrong passphrase" in e.value for e in at.error)
    assert (isolated_data_dir / vault.FILE_NAME).read_bytes() == before

    at.sidebar.radio(key="page").set_value("History").run()
    at.text_input[0].set_value("not the passphrase")
    button(at, "Unlock").click().run()
    assert any("wrong passphrase" in e.value for e in at.error)
    assert not at.dataframe
    assert "vault" not in at.session_state


def test_new_passphrase_rules_and_mismatch(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    at.text_input[0].set_value("short")
    at.text_input[1].set_value("short")
    button(at, "Save this result").click().run()
    assert any("Nothing was saved" in e.value for e in at.error)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE + "x")
    button(at, "Save this result").click().run()
    assert any("did not match" in e.value for e in at.error)
    assert not vault.Vault.exists()


def test_history_crisis_box_and_delete_needs_the_word(fast_kdf, isolated_data_dir):
    history = vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    history.add(MEASURES["phq9"].score([0] * 8 + [1], 0))
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert at.error and "988" in at.error[0].value  # a saved result reported self-harm

    at.text_input(key="delete-confirm").set_value("delete")
    button(at, "Delete my history").click().run()
    assert any("Not deleted" in unescape(e.value) for e in at.error)
    assert vault.Vault.exists()

    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("Deleted." in unescape(s.value) for s in at.success)
    assert not vault.Vault.exists()
    assert "vault" not in at.session_state


def test_history_without_a_file_says_so():
    at = start("History")
    assert any("No saved history yet" in i.value for i in at.info)


def test_crisis_box_text_is_the_command_line_text():
    at = start("Check-in")
    at.radio(key="item-phq9-9").set_value(3).run()
    for line in crisis_message("US", closing=ITEM_CLOSING).splitlines():
        assert line.strip().removeprefix("- ") in at.error[0].value


# --- Host header check (DNS rebinding) -------------------------------------------------------


@pytest.mark.parametrize("host", ["evil.example:8501", "127.0.0.1:9999", "127.0.0.1", None, ""])
def test_unexpected_host_shows_only_the_refusal_and_helplines(host):
    HOST[0] = host
    at = start()
    text = "\n".join(t.value for t in at.text)
    assert "This page must be opened at http://127.0.0.1:8501" in text
    assert "988" in text and "findahelpline.com" in text
    assert not at.chat_input and not at.radio and not at.text_input and not at.button
    assert not at.sidebar.radio and not at.sidebar.selectbox
    assert not at.title and not at.header


def test_unexpected_host_cannot_reach_other_pages_or_the_engine(spy, fast_kdf, isolated_data_dir):
    vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    HOST[0] = "evil.example:8501"
    at = start()
    assert not at.text_input
    assert spy.calls == []


@pytest.mark.parametrize("host", ["localhost:8501", "[::1]:8501", "127.0.0.1:8501"])
def test_expected_hosts_show_the_app(host):
    HOST[0] = host
    assert start().title


def test_host_check_uses_the_port_from_the_launch_settings(monkeypatch):
    monkeypatch.setenv("LISA_WEB_PORT", "8642")
    assert not start().title  # the pretend browser still says 8501
    HOST[0] = "127.0.0.1:8642"
    assert start().title


# --- delete needs proof of the passphrase ---------------------------------------------------


def make_history(fast_kdf, directory, values=(0,) * 8 + (1,)):
    history = vault.Vault.create(PASSPHRASE, directory, fast_kdf)
    history.add(MEASURES["phq9"].score(list(values), 0))
    return history


def test_delete_while_locked_needs_the_passphrase(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("passphrase" in e.value and "Not deleted" in unescape(e.value) for e in at.error)
    assert vault.Vault.exists()

    at.text_input(key="delete-confirm").set_value("DELETE")
    at.text_input(key="delete-pass").set_value("not the passphrase")
    button(at, "Delete my history").click().run()
    assert any("wrong passphrase" in unescape(e.value) for e in at.error)
    assert vault.Vault.exists()

    at.text_input(key="delete-confirm").set_value("DELETE")
    at.text_input(key="delete-pass").set_value(PASSPHRASE)
    button(at, "Delete my history").click().run()
    assert any("Deleted." in unescape(s.value) for s in at.success)
    assert not vault.Vault.exists()


def test_delete_message_mentions_the_old_folder_when_it_was_cleaned(
    fast_kdf, tmp_path, monkeypatch
):
    """Issue #92: at the default location the old moodcheck folder is emptied too, and the
    message says so."""
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    at.text_input(key="delete-old-pass").set_value(OLD_PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not (tmp_path / "moodcheck" / "history.mcv").exists()
    assert any(str(tmp_path / "moodcheck") in unescape(s.value) for s in at.success)


def _unlocked_with_old_folder(fast_kdf, tmp_path, monkeypatch):
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    return at


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs permission bits")
def test_delete_says_so_when_the_live_history_went_but_the_old_folder_failed(
    fast_kdf, tmp_path, monkeypatch
):
    at = _unlocked_with_old_folder(fast_kdf, tmp_path, monkeypatch)
    (tmp_path / "moodcheck").chmod(0)
    try:
        at.text_input(key="delete-confirm").set_value("DELETE")
        button(at, "Delete my history").click().run()
    finally:
        (tmp_path / "moodcheck").chmod(0o700)
    assert not (tmp_path / "lisa" / "history.lisa").exists()
    assert not any("Not deleted" in unescape(e.value) for e in at.error)
    texts = [unescape(w.value) for w in at.warning]
    assert any(str(tmp_path / "moodcheck") in t and "could not be read" in t for t in texts)
    assert any(str(tmp_path / "lisa") in t and "were deleted" in t for t in texts)
    assert "vault" not in at.session_state
    assert at.session_state["delete-confirm"] == ""


def test_partial_delete_message_names_the_old_folder_that_was_cleaned(
    fast_kdf, tmp_path, monkeypatch
):
    at = _unlocked_with_old_folder(fast_kdf, tmp_path, monkeypatch)
    (tmp_path / "lisa" / ".history.lisa.dir.tmp").mkdir()  # odd entry: it stays, history goes
    at.text_input(key="delete-old-pass").set_value(OLD_PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not (tmp_path / "moodcheck" / "history.mcv").exists()
    assert any(str(tmp_path / "moodcheck") in unescape(w.value) for w in at.warning)


OLD_PASSPHRASE = "another long passphrase"


def _old_history(fast_kdf, tmp_path, passphrase=OLD_PASSPHRASE):
    """moodcheck/history.mcv: a real history (another passphrase by default) and stray files."""
    old = tmp_path / "moodcheck"
    vault.Vault.create(passphrase, old, fast_kdf).add(MEASURES["phq9"].score([1] * 9, 0))
    (old / "history.lisa").rename(old / "history.mcv")
    (old / ".history.mcv.abc.tmp").write_bytes(b"z")


def _delete_with_old(fast_kdf, tmp_path, monkeypatch, old_pass, old_made_with=OLD_PASSPHRASE):
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path, old_made_with)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    if old_pass is not None:
        at.text_input(key="delete-old-pass").set_value(old_pass)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    return at


def _all_messages(at):
    return [unescape(m.value) for kind in (at.success, at.warning, at.error) for m in kind]


def test_same_passphrase_deletes_the_old_history_without_typing_it_again(
    fast_kdf, tmp_path, monkeypatch
):
    """Issue #92: the usual case. The passphrase that unlocked the session also opens the old
    moodcheck history, so one click removes both and no old history comes back as the live one."""
    at = _delete_with_old(fast_kdf, tmp_path, monkeypatch, None, old_made_with=PASSPHRASE)
    old = tmp_path / "moodcheck"
    assert not (tmp_path / "lisa" / "history.lisa").exists()
    assert not (old / "history.mcv").exists()
    assert vault.default_data_dir() == tmp_path / "lisa"  # not the old folder
    assert not vault.Vault.exists()
    assert any(
        "Deleted." in unescape(s.value) and str(old) in unescape(s.value) for s in at.success
    )
    assert not at.warning and not at.error


def _default_location(tmp_path, monkeypatch):
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))


def _holds(value, secret):
    if isinstance(value, (str, bytes)):
        text = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
        return secret in text
    if isinstance(value, dict):
        return any(_holds(k, secret) or _holds(v, secret) for k, v in value.items())
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(_holds(v, secret) for v in value)
    return False


def _no_passphrase_in_session(at, *secrets):
    """No passphrase is kept anywhere in the session, under any key."""
    assert "vault_pass" not in at.session_state
    state = {key: at.session_state[key] for key in at.session_state}
    assert state, "the session state could not be read"
    for secret in (PASSPHRASE, *secrets):
        for key, value in state.items():
            assert not _holds(value, secret), key
    return True


def _locked_and_forgotten(at):
    assert "vault" not in at.session_state and "old_proven" not in at.session_state
    return _no_passphrase_in_session(at)


def _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch):
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path, PASSPHRASE)
    at = start("History")
    unlock(at)
    return at


def test_unlock_keeps_the_result_of_the_check_and_not_the_passphrase(
    fast_kdf, tmp_path, monkeypatch
):
    at = _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch)
    old_file = tmp_path / "moodcheck" / "history.mcv"
    assert "vault" in at.session_state
    assert dict(at.session_state["old_proven"]) == {str(old_file): vault.file_fingerprint(old_file)}
    assert _no_passphrase_in_session(at)
    for path in tmp_path.rglob("*"):  # and nothing of it reaches the disk
        if path.is_file():
            assert PASSPHRASE.encode() not in path.read_bytes()


def test_a_failing_old_folder_check_does_not_leave_the_vault_unlocked(
    fast_kdf, tmp_path, monkeypatch
):
    """The check runs before the vault is stored, so a crash cannot leave it open with no proofs."""
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path, PASSPHRASE)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(vault, "passphrase_proof", boom)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert "vault" not in at.session_state and "old_proven" not in at.session_state


def test_a_history_created_in_this_session_says_no_passphrase_was_checked(
    fast_kdf, tmp_path, monkeypatch
):
    """Nothing was proven for the old file, and none was typed: do not say the passphrases
    you gave failed to open it."""
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path, OLD_PASSPHRASE)
    at = start("History")
    unlock(at)
    del at.session_state["old_proven"]  # as for a history created after this page loaded
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    texts = [unescape(w.value) for w in at.warning]
    assert any("No passphrase was checked against it" in t for t in texts)
    assert not any("None of the passphrases you gave" in t for t in texts)
    assert (tmp_path / "moodcheck" / "history.mcv").exists()


def test_lock_forgets_everything_unlocking_learned(fast_kdf, tmp_path, monkeypatch):
    at = _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch)
    button(at, "Lock").click().run()
    assert _locked_and_forgotten(at)


def test_idle_lock_forgets_everything_unlocking_learned(fast_kdf, tmp_path, monkeypatch):
    at = _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch)
    CLOCK[0] += guard.IDLE_LOCK_SECONDS + 1
    at.run()
    assert _locked_and_forgotten(at)


def test_a_delete_forgets_everything_unlocking_learned(fast_kdf, tmp_path, monkeypatch):
    at = _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch)
    at.text_input(key="delete-old-pass").set_value(OLD_PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("Deleted." in unescape(s.value) for s in at.success)
    assert _locked_and_forgotten(at)
    assert _no_passphrase_in_session(at, OLD_PASSPHRASE)


def test_a_relock_forgets_everything_unlocking_learned(fast_kdf, tmp_path, monkeypatch):
    at = _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch)
    vault.delete_vault(tmp_path / "lisa")
    vault.Vault.create("another passphrase!", tmp_path / "lisa", fast_kdf)
    at.run()
    assert any("locked" in e.value for e in at.error)
    assert _locked_and_forgotten(at)


def test_a_history_that_went_away_forgets_everything_unlocking_learned(
    fast_kdf, tmp_path, monkeypatch
):
    at = _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch)
    vault.delete_vault(tmp_path / "lisa")
    vault.delete_vault(tmp_path / "moodcheck")
    at.run()
    assert any("No saved history yet" in i.value for i in at.info)
    assert _locked_and_forgotten(at)


@pytest.mark.parametrize("wrong", ["delete-confirm", "delete-pass"])
def test_a_typed_delete_passphrase_is_cleared_when_the_delete_fails(
    wrong, fast_kdf, tmp_path, monkeypatch
):
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path)
    at = start("History")
    confirm = "delete" if wrong == "delete-confirm" else "DELETE"
    typed = PASSPHRASE if wrong == "delete-confirm" else "not the passphrase"
    at.text_input(key="delete-confirm").set_value(confirm)
    at.text_input(key="delete-pass").set_value(typed)
    at.text_input(key="delete-old-pass").set_value(OLD_PASSPHRASE)
    button(at, "Delete my history").click().run()
    assert any("Not deleted" in unescape(e.value) for e in at.error)
    assert (tmp_path / "lisa" / "history.lisa").exists()
    assert at.session_state["delete-pass"] == "" and at.session_state["delete-old-pass"] == ""
    assert _no_passphrase_in_session(at, typed, OLD_PASSPHRASE)


def _two_old_histories(fast_kdf, tmp_path, same):
    """moodcheck holds both history names; ``same`` was made with the unlock passphrase, the
    other one with another passphrase."""
    old = tmp_path / "moodcheck"
    other = "history.mcv" if same == "history.lisa" else "history.lisa"
    vault.Vault.create(OLD_PASSPHRASE, old, fast_kdf).add(MEASURES["phq9"].score([1] * 9, 0))
    (old / "history.lisa").rename(old / "held")
    vault.Vault.create(PASSPHRASE, old, fast_kdf).add(MEASURES["phq9"].score([2] * 9, 0))
    (old / "history.lisa").rename(old / same)
    (old / "held").rename(old / other)
    return old / same, old / other


@pytest.mark.parametrize("same", ["history.lisa", "history.mcv"])
def test_each_old_history_file_needs_its_own_proof(same, fast_kdf, tmp_path, monkeypatch):
    """Two history files in the old folder with two passphrases: the one the unlock
    passphrase opens goes, the other must stay (it used to be wiped unchecked)."""
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    mine, theirs = _two_old_histories(fast_kdf, tmp_path, same)
    before = theirs.read_bytes()
    at = start("History")
    unlock(at)
    assert list(at.session_state["old_proven"]) == [str(mine)]
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert not (tmp_path / "lisa" / "history.lisa").exists()
    assert not mine.exists()
    assert theirs.read_bytes() == before
    texts = [unescape(w.value) for w in at.warning]
    assert any("NOT everything was deleted" in t and str(theirs) in t for t in texts)
    assert not any(str(mine) in t for t in texts)
    assert not at.success and not any("Deleted." in t for t in _all_messages(at))
    # the message says "Lisa now uses it" only for the file Lisa would really open next
    uses = vault.remaining_history() == theirs
    assert any(("Lisa now uses it" in t) == uses for t in texts)
    # the delete itself forgets the proof, also when a history is still there to show
    assert _locked_and_forgotten(at)


@pytest.mark.parametrize("swapped", ["history.lisa", "history.mcv"])
def test_with_both_old_files_proven_only_the_unchanged_one_goes(
    swapped, fast_kdf, tmp_path, monkeypatch
):
    """Proofs are kept per file: swapping one of two proven files must not spare or doom
    the other. A guard: the pre-lock check alone would also pass it."""
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    old = tmp_path / "moodcheck"
    for _ in range(2):  # two files, one passphrase, different bytes
        vault.Vault.create(PASSPHRASE, old, fast_kdf).add(MEASURES["phq9"].score([1] * 9, 0))
        if not (old / "held").exists():
            (old / "history.lisa").rename(old / "held")
    (old / "held").rename(old / "history.mcv")
    at = start("History")
    unlock(at)
    assert sorted(Path(k).name for k in at.session_state["old_proven"]) == [
        "history.lisa",
        "history.mcv",
    ]
    (old / swapped).write_bytes(b"another history, swapped in after unlock")
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert (old / swapped).read_bytes() == b"another history, swapped in after unlock"
    other = ({"history.lisa", "history.mcv"} - {swapped}).pop()
    assert not (old / other).exists()


def test_an_old_history_file_that_appears_after_unlock_is_not_deleted(
    fast_kdf, tmp_path, monkeypatch
):
    """A guard: the old keep-list code also spared a file that appeared after unlock only by
    luck of the names; here it is the proven list that decides."""
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    old = tmp_path / "moodcheck"
    vault.Vault.create(PASSPHRASE, old, fast_kdf).add(MEASURES["phq9"].score([1] * 9, 0))
    (old / "history.lisa").rename(old / "history.mcv")
    at = start("History")
    unlock(at)
    (old / "history.lisa").write_bytes(b"appeared after the unlock-time proof")
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert not (old / "history.mcv").exists()
    assert (old / "history.lisa").read_bytes() == b"appeared after the unlock-time proof"


def test_a_file_the_locked_recheck_keeps_is_not_reported_as_deleted(
    fast_kdf, tmp_path, monkeypatch
):
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    old = tmp_path / "moodcheck"
    vault.Vault.create(PASSPHRASE, old, fast_kdf).add(MEASURES["phq9"].score([1] * 9, 0))
    (old / "history.lisa").rename(old / "history.mcv")
    at = start("History")
    unlock(at)
    real = vault._locked

    def swap_inside(directory):
        if directory == old:
            (old / "history.mcv").write_bytes(b"swapped in after the proof")
        return real(directory)

    monkeypatch.setattr(vault, "_locked", swap_inside)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert (old / "history.mcv").read_bytes() == b"swapped in after the proof"
    assert not at.success
    texts = [unescape(w.value) for w in at.warning]
    assert any(str(old / "history.mcv") in t and "left alone" in t for t in texts)


def _old_file_cannot_be_written(monkeypatch, *, unlink_fails):
    """Like a read-only disk: the old history opens for reading only; optionally it also
    cannot be unlinked."""
    import errno

    real_open, real_unlink = os.open, os.unlink

    def no_write(path, flags, *a, **k):
        if flags & (os.O_RDWR | os.O_WRONLY) and "history.mcv" in os.fsdecode(path):
            raise OSError(errno.EROFS, "Read-only file system")
        return real_open(path, flags, *a, **k)

    def no_unlink(path, *a, **k):
        if unlink_fails and "history.mcv" in os.fsdecode(path):
            raise OSError(errno.EROFS, "Read-only file system")
        return real_unlink(path, *a, **k)

    monkeypatch.setattr(os, "open", no_write)
    monkeypatch.setattr(os, "unlink", no_unlink)


def _delete_readonly_old(fast_kdf, tmp_path, monkeypatch, *, unlink_fails):
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    old = tmp_path / "moodcheck"
    vault.Vault.create(PASSPHRASE, old, fast_kdf).add(MEASURES["phq9"].score([1] * 9, 0))
    (old / "history.lisa").rename(old / "history.mcv")
    at = start("History")
    unlock(at)
    _old_file_cannot_be_written(monkeypatch, unlink_fails=unlink_fails)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    return at, old


def test_a_read_only_old_history_is_deleted_and_the_page_says_it_was_not_overwritten(
    fast_kdf, tmp_path, monkeypatch
):
    at, old = _delete_readonly_old(fast_kdf, tmp_path, monkeypatch, unlink_fails=False)
    assert not (old / "history.mcv").exists()
    texts = _all_messages(at)
    assert any("not overwritten first" in t and str(old / "history.mcv") in t for t in texts)
    assert not at.success and not any("Deleted. " in t for t in texts)


def test_a_read_only_old_history_that_cannot_be_removed_says_so_not_that_it_changed(
    fast_kdf, tmp_path, monkeypatch
):
    at, old = _delete_readonly_old(fast_kdf, tmp_path, monkeypatch, unlink_fails=True)
    assert (old / "history.mcv").exists()
    texts = [unescape(w.value) for w in at.warning]
    assert any(str(old / "history.mcv") in t and "could not be changed" in t for t in texts)
    assert not any("changed or was replaced" in t for t in _all_messages(at))


def test_both_old_history_files_go_when_each_passphrase_is_given(fast_kdf, tmp_path, monkeypatch):
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    mine, theirs = _two_old_histories(fast_kdf, tmp_path, "history.mcv")
    at = start("History")
    unlock(at)
    at.text_input(key="delete-old-pass").set_value(OLD_PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not mine.exists() and not theirs.exists()
    assert any("Deleted." in unescape(s.value) for s in at.success) and not at.warning


def test_an_old_history_swapped_after_unlock_is_not_deleted_on_the_old_proof(
    fast_kdf, tmp_path, monkeypatch
):
    at = _unlock_with_same_passphrase_old(fast_kdf, tmp_path, monkeypatch)
    old = tmp_path / "moodcheck"
    vault.delete_vault(old)
    _old_history(fast_kdf, tmp_path)  # another history, another passphrase, same name
    before = (old / "history.mcv").read_bytes()
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert (old / "history.mcv").read_bytes() == before
    assert not at.success
    assert any("type its passphrase" in unescape(w.value) for w in at.warning)


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs permission bits")
def test_an_old_folder_lisa_refuses_is_reported_as_a_folder_problem_not_a_damaged_file(
    fast_kdf, tmp_path, monkeypatch
):
    """An old folder other users can read: the file is fine, the folder is not. The message
    must give that reason and the fix, not claim that no passphrase can open the file."""
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path, PASSPHRASE)
    old = tmp_path / "moodcheck"
    old.chmod(0o755)
    at = start("History")
    unlock(at)
    assert dict(at.session_state["old_proven"]) == {}
    at.text_input(key="delete-old-pass").set_value(PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert (old / "history.mcv").exists()
    texts = [unescape(w.value) for w in at.warning]
    assert any(
        "NOT everything was deleted" in t
        and "can be read by other users" in t
        and f"chmod 700 {old}" in t
        and "permissions" in t
        and "no passphrase can show" not in t
        and "cannot open that file" not in t
        for t in texts
    )
    assert not at.success and not any("Deleted." in t for t in _all_messages(at))
    # after the fix the message asks for, the same click deletes it
    old.chmod(0o700)
    at.text_input(key="delete-pass").set_value(PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not (old / "history.mcv").exists()


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_a_linked_old_history_file_is_kept_and_the_message_says_it_is_a_link(
    fast_kdf, tmp_path, monkeypatch
):
    _default_location(tmp_path, monkeypatch)
    make_history(fast_kdf, tmp_path / "lisa")
    outside = tmp_path / "outside"
    make_history(fast_kdf, outside)  # same passphrase: only the link check can stop a delete
    target = outside / "history.lisa"
    before = target.read_bytes()
    old = tmp_path / "moodcheck"
    old.mkdir(mode=0o700)
    (old / "history.mcv").symlink_to(target)
    (old / ".history.mcv.abc.tmp").write_bytes(b"z")
    at = start("History")
    unlock(at)
    assert dict(at.session_state["old_proven"]) == {}
    at.text_input(key="delete-old-pass").set_value(PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert (old / "history.mcv").is_symlink() and target.read_bytes() == before
    assert not (old / ".history.mcv.abc.tmp").exists()
    texts = [unescape(w.value) for w in at.warning]
    assert any(
        "NOT everything was deleted" in t
        and "That file is a symbolic link" in t
        and "Remove the link yourself" in t
        and "type its passphrase" not in t
        and "cannot open that file" not in t
        for t in texts
    )
    assert not at.success and not any("Deleted." in t for t in _all_messages(at))


@pytest.mark.parametrize("error", [vault.VaultLocationError("cannot read it"), OSError("no")])
def test_history_page_survives_a_folder_that_turns_unreadable_while_drawing(
    error, fast_kdf, isolated_data_dir, monkeypatch
):
    def boom():
        raise error

    make_history(fast_kdf, isolated_data_dir)
    monkeypatch.setattr(vault, "other_default_dir", boom)
    at = start("History")
    assert not at.exception
    unlock(at)
    assert "vault" in at.session_state and dict(at.session_state["old_proven"]) == {}
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception


def test_old_history_with_another_passphrase_is_kept_and_reported(fast_kdf, tmp_path, monkeypatch):
    at = _delete_with_old(fast_kdf, tmp_path, monkeypatch, None)
    old = tmp_path / "moodcheck"
    assert not (tmp_path / "lisa" / "history.lisa").exists()
    assert (old / "history.mcv").exists()  # not deleted on the strength of another passphrase
    assert not (old / ".history.mcv.abc.tmp").exists()  # stray files need no passphrase
    texts = [unescape(w.value) for w in at.warning]
    assert any(
        str(old) in t
        and "NOT everything was deleted" in t
        and "type its passphrase" in t
        and "lisa history delete" in t
        for t in texts
    )
    # nothing claims a full delete while a history remains
    assert not at.success
    assert not any("Deleted." in t for t in _all_messages(at))
    assert vault.default_data_dir() == old  # which is why the message must be plain about it


def test_old_history_with_a_wrong_passphrase_is_kept(fast_kdf, tmp_path, monkeypatch):
    at = _delete_with_old(fast_kdf, tmp_path, monkeypatch, "not the old passphrase")
    assert (tmp_path / "moodcheck" / "history.mcv").exists()
    assert not at.success and any("NOT everything" in unescape(w.value) for w in at.warning)


def test_old_history_is_deleted_when_its_own_passphrase_is_typed(fast_kdf, tmp_path, monkeypatch):
    at = _delete_with_old(fast_kdf, tmp_path, monkeypatch, OLD_PASSPHRASE)
    assert not (tmp_path / "moodcheck" / "history.mcv").exists()
    assert any(str(tmp_path / "moodcheck") in unescape(s.value) for s in at.success)
    assert vault.default_data_dir() == tmp_path / "lisa" and not vault.Vault.exists()


def test_a_damaged_old_history_is_kept_and_the_message_points_to_the_terminal(
    fast_kdf, tmp_path, monkeypatch
):
    """No passphrase can open a damaged file, so the page must not ask for one."""
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    make_history(fast_kdf, tmp_path / "lisa")
    old = tmp_path / "moodcheck"
    old.mkdir(mode=0o700)
    (old / "history.mcv").write_bytes(b"old")
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    at.text_input(key="delete-old-pass").set_value(OLD_PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert not (tmp_path / "lisa" / "history.lisa").exists()
    assert (old / "history.mcv").read_bytes() == b"old"
    texts = [unescape(w.value) for w in at.warning]
    assert any(
        str(old) in t
        and "NOT everything was deleted" in t
        and "cannot open that file" in t
        and "lisa history delete" in t
        and "type its passphrase" not in t
        for t in texts
    )
    assert not at.success and not any("Deleted." in t for t in _all_messages(at))
    # the terminal command named in the message does remove it
    from lisa_companion import history

    assert history.cmd_delete(True, write=lambda *_: None) == 0
    assert not (old / "history.mcv").exists()


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_a_linked_old_folder_is_never_followed_and_the_message_does_not_say_deleted(
    fast_kdf, tmp_path, monkeypatch
):
    """Delete never follows a linked folder, but Lisa would open the history in it next: the
    page must say a history remains, not "Deleted."."""
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    data, outside = tmp_path / "data", tmp_path / "outside"
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    make_history(fast_kdf, data / "lisa")
    make_history(fast_kdf, outside)
    (outside / "history.lisa").rename(outside / "history.mcv")
    (outside / ".history.mcv.abc.tmp").write_bytes(b"PRECIOUS")
    before = {p.name: p.read_bytes() for p in outside.iterdir()}
    (data / "moodcheck").symlink_to(outside, target_is_directory=True)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not at.exception
    assert not (data / "lisa" / "history.lisa").exists()
    assert {p.name: p.read_bytes() for p in outside.iterdir()} == before  # nothing outside touched
    assert not at.success and not any("Deleted." in t for t in _all_messages(at))
    assert any(
        "NOT everything was deleted" in unescape(w.value)
        and str(data / "moodcheck" / "history.mcv") in unescape(w.value)
        for w in at.warning
    )


def test_delete_while_locked_tries_the_typed_passphrase_on_the_old_history(
    fast_kdf, tmp_path, monkeypatch
):
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    make_history(fast_kdf, tmp_path / "lisa")
    _old_history(fast_kdf, tmp_path, PASSPHRASE)
    at = start("History")
    at.text_input(key="delete-pass").set_value(PASSPHRASE)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not (tmp_path / "moodcheck" / "history.mcv").exists()
    assert not vault.Vault.exists() and at.success


def test_a_failed_live_delete_relocks_the_session(fast_kdf, isolated_data_dir, monkeypatch):
    def boom(*args, **kwargs):
        raise vault.MultiFolderError("lisa could not be cleaned", live_deleted=False)

    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    monkeypatch.setattr(vault, "delete_vault", boom)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert "vault" not in at.session_state  # the file may already be overwritten
    assert not any("Deleted." in unescape(s.value) for s in at.success)
    assert any("lisa could not be cleaned" in unescape(e.value) for e in at.error)


def test_delete_while_unlocked_needs_no_second_passphrase(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not any(t.key == "delete-pass" for t in at.text_input)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not vault.Vault.exists()
    assert "vault" not in at.session_state


def test_delete_with_nothing_to_delete_says_so(fast_kdf, isolated_data_dir, monkeypatch):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    monkeypatch.setattr(vault, "delete_vault", lambda *a, **k: False)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    texts = [e.value for e in at.error] + [i.value for i in at.info]
    assert any("There was no saved history to delete." in unescape(t) for t in texts)
    assert not any("Deleted." in unescape(s.value) for s in at.success)


def test_saved_message_does_not_survive_a_delete(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert any("Saved to your encrypted history" in s.value for s in at.success)
    at.sidebar.radio(key="page").set_value("History").run()
    at.text_input(key="delete-confirm").set_value("DELETE")
    at.text_input(key="delete-pass").set_value(PASSPHRASE)
    button(at, "Delete my history").click().run()
    assert not vault.Vault.exists()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert not any("Saved to your encrypted history" in s.value for s in at.success)
    assert "Save to my encrypted history" in [e.label for e in at.expander]


# --- notices come with the turn that causes them ----------------------------------------------


def test_fallback_notice_appears_on_the_same_turn(monkeypatch):
    from lisa_companion.conversation.eliza import ElizaEngine
    from lisa_companion.conversation.engine import EngineUnavailable
    from lisa_companion.conversation.fallback import FallbackEngine

    class Down(Engine):
        def _generate(self, message):
            raise EngineUnavailable("connection refused")

    monkeypatch.setattr(
        "lisa_companion.web.engine.build_engine",
        lambda s, notify: (FallbackEngine(Down(), ElizaEngine(), notify), None),
    )
    at = start()
    at.chat_input[0].set_value("I am tired today.").run()
    assert not at.exception
    assert any("isn't available (connection refused)" in unescape(i.value) for i in at.info)


# --- leaving a page does not lose check-in answers ------------------------------------------------


def test_checkin_answers_survive_visiting_other_pages():
    at = start("Check-in")
    at.radio(key="measure").set_value("phq2").run()
    at.radio(key="item-phq2-1").set_value(2).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("History").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert not at.exception
    assert at.radio(key="measure").value == "phq2"
    assert at.radio(key="item-phq2-1").value == 2
    assert at.radio(key="item-phq2-2").value is None
    at.radio(key="item-phq2-2").set_value(1).run()
    button(at, "See my result").click().run()
    assert any("PHQ-2 result: 3" in s.value for s in at.subheader)


def test_item_9_crisis_box_and_difficulty_survive_visiting_other_pages():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [2])
    at.radio(key="difficulty-phq9").set_value(1).run()
    assert len(at.error) == 1
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert at.radio(key="item-phq9-9").value == 2
    assert at.radio(key="difficulty-phq9").value == 1
    assert len(at.error) == 1 and "988" in at.error[0].value


def test_a_new_checkin_starts_empty_even_after_leaving_the_page():
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    button(at, "Start a new check-in").click().run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert all(at.radio(key=f"item-phq9-{n}").value is None for n in range(1, 10))


def test_changing_an_answer_after_a_visit_sticks():
    at = start("Check-in")
    at.radio(key="item-phq9-1").set_value(1).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    at.radio(key="item-phq9-1").set_value(3).run()
    assert at.radio(key="item-phq9-1").value == 3


# --- a history file that changed behind our back -------------------------------------------


def unlock(at):
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not at.exception


def test_replaced_history_file_locks_and_asks_again(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    assert at.dataframe
    vault.delete_vault(isolated_data_dir)
    vault.Vault.create("another passphrase!", isolated_data_dir, fast_kdf)
    at.run()
    assert not at.exception
    assert "vault" not in at.session_state
    assert any("locked" in e.value and "passphrase" in e.value for e in at.error)
    assert not at.dataframe
    assert any(t.label == "History passphrase" for t in at.text_input)


def test_save_into_a_replaced_history_locks_and_asks_again(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    at.sidebar.radio(key="page").set_value("Check-in").run()
    finish_checkin(at, [1] * 9, difficulty=0)
    vault.delete_vault(isolated_data_dir)
    vault.Vault.create("another passphrase!", isolated_data_dir, fast_kdf)
    button(at, "Save this result").click().run()
    assert "vault" not in at.session_state
    assert any("locked" in e.value and "passphrase" in e.value for e in at.error)
    assert not any("Saved to your encrypted history" in s.value for s in at.success)


def test_records_are_reloaded_each_time_history_is_drawn(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    assert len(at.dataframe[0].value) == 1
    other = vault.Vault.open(PASSPHRASE, isolated_data_dir)
    other.add(MEASURES["phq9"].score([1] * 9, 0))
    at.run()
    assert len(at.dataframe[0].value) == 2


# --- idle auto-lock ---------------------------------------------------------------------------


def test_history_locks_itself_after_ten_idle_minutes(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    assert any("10 minutes" in m.value for m in at.markdown)
    unlock(at)
    CLOCK[0] += 599
    at.run()
    assert "vault" in at.session_state and at.dataframe
    CLOCK[0] += 599  # interaction at 599 s reset the timer
    at.run()
    assert "vault" in at.session_state
    CLOCK[0] += 601
    at.run()
    assert "vault" not in at.session_state
    assert not at.dataframe
    assert any("locked" in i.value and "10 minutes" in i.value for i in [*at.info, *at.warning])


def test_idle_lock_also_applies_on_other_pages(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    CLOCK[0] += 700
    at.sidebar.radio(key="page").set_value("Chat").run()
    assert "vault" not in at.session_state


def _can_tick(at):
    return (
        hasattr(at, "_fragment_storage") and "fragment_id" in inspect.signature(at._run).parameters
    )


def idle_tick(at):
    """What the browser does every few seconds while the history is unlocked: rerun the
    idle-watch fragment only, with no user interaction. AppTest has no timers, so this uses its
    private fragment store: tied to the Streamlit version in requirements-dev."""
    if "fragment_id" not in inspect.signature(at._run).parameters:
        pytest.skip("this Streamlit's AppTest cannot rerun a single fragment")
    ids = list(at._fragment_storage._fragments)
    assert len(ids) == 1, "exactly one idle-watch fragment while the history is unlocked"
    at._run(fragment_id=ids[0])
    assert not at.exception
    return at


def test_idle_watch_only_runs_while_the_history_is_unlocked(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    if not _can_tick(at):
        pytest.skip("needs AppTest fragment support")
    assert not at._fragment_storage._fragments
    unlock(at)
    assert len(at._fragment_storage._fragments) == 1


def test_history_locks_with_no_interaction_at_all(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    assert at.dataframe
    CLOCK[0] += 601  # no click, no typing: only the timer fires
    idle_tick(at)
    assert "vault" not in at.session_state
    assert not at.dataframe
    assert not any(b.label == "Lock" for b in at.button)
    assert any(b.label == "Unlock" for b in at.button)
    assert any("locked" in i.value and "10 minutes" in i.value for i in [*at.info, *at.warning])
    assert not at._fragment_storage._fragments  # nothing left running


def test_idle_tick_before_the_timeout_keeps_it_open(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    CLOCK[0] += 599
    idle_tick(at)
    assert "vault" in at.session_state and at.dataframe


def test_idle_ticks_do_not_count_as_activity(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    for _ in range(5):  # five ticks of 100 s: 500 s idle, still open
        CLOCK[0] += 100
        idle_tick(at)
    assert "vault" in at.session_state
    CLOCK[0] += 101  # 601 s since the last interaction, even though ticks kept coming
    idle_tick(at)
    assert "vault" not in at.session_state


def test_idle_lock_keeps_the_chat_and_other_state(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("Chat")
    at.chat_input[0].set_value("hello there").run()
    messages = list(at.session_state.messages)
    assert messages
    at.sidebar.radio(key="page").set_value("History").run()
    unlock(at)
    CLOCK[0] += 601
    idle_tick(at)
    assert "vault" not in at.session_state
    assert list(at.session_state.messages) == messages
    assert at.sidebar.radio(key="page").value == "History"


def test_idle_lock_on_another_page_hides_nothing_it_should_keep(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    at.sidebar.radio(key="page").set_value("Chat").run()
    if not _can_tick(at):
        pytest.skip("needs AppTest fragment support")
    assert len(at._fragment_storage._fragments) == 1  # still watching on every page
    CLOCK[0] += 601
    idle_tick(at)
    assert "vault" not in at.session_state


def _who5_low(at):
    at.radio(key="measure").set_value("who5").run()
    for n in range(1, 6):
        at.radio(key=f"item-who5-{n}").set_value(1)
    at.run()
    button(at, "See my result").click().run()
    assert not at.exception
    return at


def test_checkin_who5_follow_up_has_its_own_wording():
    at = _who5_low(start("Check-in"))
    text = main_text(at)
    assert "WHO-5 result: 5 out of 25 (20 out of 100), Very low wellbeing" in text
    assert any("worth following with a depression screen (PHQ-9)" in i.value for i in at.info)
    assert not any("fuller picture" in i.value for i in at.info)


def test_web_who5_and_phq9_follow_up_are_both_saved(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    assert at.radio(key="measure").value == "phq9"
    # the WHO-5 can be saved from the form, before the PHQ-9 is finished
    assert "Save to my encrypted history" in [e.label for e in at.expander]
    finish_checkin(at, [0] * 9)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    assert "Save these 2 results" in [b.label for b in at.button]
    button(at, "Save these 2 results").click().run()
    assert any("Saved to your encrypted history" in s.value for s in at.success)
    records = vault.Vault.open(PASSPHRASE).records()
    assert [r["measure"] for r in records] == ["who5", "phq9"]


def test_web_who5_can_be_saved_while_the_phq9_is_unfinished(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert [r["measure"] for r in vault.Vault.open(PASSPHRASE).records()] == ["who5"]


def test_web_history_shows_who5_percent(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    at.sidebar.radio(key="page").set_value("History").run()
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not at.exception
    assert "20%" in str(at.dataframe[0].value.to_dict())


def _records():
    return [r["measure"] for r in vault.Vault.open(PASSPHRASE).records()]


def test_web_early_who5_save_is_not_saved_again_with_the_phq9(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["who5"]
    finish_checkin(at, [0] * 9)
    labels = [b.label for b in at.button]
    assert "Save this result" in labels and "Save these 2 results" not in labels
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["who5", "phq9"]


def test_web_who5_saved_on_its_own_page_is_not_carried_to_the_phq9(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    button(at, "Take the PHQ-9 now").click().run()
    finish_checkin(at, [0] * 9)
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["who5", "phq9"]


def test_web_stale_who5_does_not_follow_another_questionnaire(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.radio(key="measure").set_value("gad7").run()
    assert not any("not saved yet" in i.value for i in at.info)
    for n in range(1, 8):
        at.radio(key=f"item-gad7-{n}").set_value(0)
    at.run()
    button(at, "See my result").click().run()
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["gad7"]


def test_web_who5_retake_does_not_carry_the_old_result(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.radio(key="measure").set_value("who5").run()
    assert not any("not saved yet" in i.value for i in at.info)


@pytest.mark.parametrize("other", ["Chat", "History"])
def test_web_held_who5_survives_a_visit_to_another_page(other, fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.sidebar.radio(key="page").set_value(other).run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert not at.exception
    assert any("not saved yet" in i.value for i in at.info)
    finish_checkin(at, [0] * 9)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save these 2 results").click().run()
    assert _records() == ["who5", "phq9"]


def test_web_notice_says_switching_drops_the_held_result():
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    assert any("Switching to another questionnaire drops it" in i.value for i in at.info)


# --- going back from the result, and the crisis rules around it -----------------------------


def crisis_boxes(at):
    return [e.value for e in at.error if "Support is available right now." in e.value]


def reminder_shown(at):
    return any(ends_with_reminder(w.value, "US") for w in at.warning)


def test_item_9_corrected_to_zero_before_submitting_keeps_the_crisis_box_and_adds_a_reminder():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [2])
    assert len(crisis_boxes(at)) == 1
    at.radio(key="item-phq9-9").set_value(0).run()
    assert len(crisis_boxes(at)) == 1  # once shown, it stays shown
    button(at, "See my result").click().run()
    assert not at.exception
    assert any("PHQ-9 result: 0" in s.value for s in at.subheader)
    assert "Please reach out to one of them first." not in main_text(at)  # a normal result
    assert reminder_shown(at)


def test_a_plain_result_has_no_reminder():
    at = finish_checkin(start("Check-in"), [1] * 8 + [0], difficulty=0)
    assert not reminder_shown(at)
    assert not crisis_boxes(at)


def test_change_my_answers_returns_to_the_questions_with_answers_kept():
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=1)
    button(at, "Change my answers").click().run()
    assert not at.exception
    assert [at.radio(key=f"item-phq9-{n}").value for n in range(1, 10)] == [1] * 9
    assert at.radio(key="difficulty-phq9").value == 1
    assert not any("result:" in s.value for s in at.subheader)
    at.radio(key="item-phq9-1").set_value(3).run()
    button(at, "See my result").click().run()
    assert any("PHQ-9 result: 11" in s.value for s in at.subheader)  # the final answers count


def test_back_from_a_crisis_result_then_item_9_zero_still_shows_crisis_and_reminder():
    at = finish_checkin(start("Check-in"), [0] * 8 + [1], difficulty=0)
    assert len(at.error) == 2
    button(at, "Change my answers").click().run()
    assert len(crisis_boxes(at)) == 1  # the answer is still above zero
    at.radio(key="item-phq9-9").set_value(0).run()
    assert len(crisis_boxes(at)) == 1  # corrected, yet the box stays
    button(at, "See my result").click().run()
    assert any("PHQ-9 result: 0" in s.value for s in at.subheader)
    assert "Please reach out to one of them first." not in main_text(at)
    assert reminder_shown(at)


def test_back_then_item_9_positive_again_gives_the_normal_crisis_result_without_reminder():
    at = finish_checkin(start("Check-in"), [0] * 9, difficulty=None)
    button(at, "Change my answers").click().run()
    at.radio(key="item-phq9-9").set_value(2).run()
    at.radio(key="difficulty-phq9").set_value(0).run()
    button(at, "See my result").click().run()
    assert len(at.error) == 2  # top and bottom of the result
    assert "Please reach out to one of them first." in at.error[0].value
    assert "That matters whatever the total score is." in main_text(at)
    assert not reminder_shown(at)


def test_the_flag_survives_leaving_the_page_and_double_back():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [1])
    at.radio(key="item-phq9-9").set_value(0).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert len(crisis_boxes(at)) == 1
    button(at, "See my result").click().run()
    button(at, "Change my answers").click().run()
    button(at, "See my result").click().run()
    assert reminder_shown(at)


def test_a_new_checkin_forgets_the_crisis_flag():
    at = finish_checkin(start("Check-in"), [0] * 8 + [1], difficulty=0)
    button(at, "Start a new check-in").click().run()
    assert not crisis_boxes(at)
    answer_phq9(at, [0] * 9)
    button(at, "See my result").click().run()
    assert not reminder_shown(at)


def test_back_is_not_offered_once_the_result_is_saved(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    assert any(b.label == "Change my answers" for b in at.button)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert not at.exception
    assert not any(b.label == "Change my answers" for b in at.button)


def test_back_goes_to_the_same_questionnaire_after_a_who5_follow_up():
    at = start("Check-in")
    at.radio(key="measure").set_value("who5").run()
    for n in range(1, 6):
        at.radio(key=f"item-who5-{n}").set_value(0)
    at.run()
    button(at, "See my result").click().run()
    button(at, "Take the PHQ-9 now").click().run()
    at = finish_checkin(at, [0] * 8 + [1], difficulty=0)
    button(at, "Change my answers").click().run()
    assert at.radio(key="measure").value == "phq9"
    assert at.radio(key="item-phq9-9").value == 1
    assert "WHO-5" in main_text(at)  # the held WHO-5 result is still held


def test_the_flag_is_per_questionnaire_so_gad7_gets_no_reminder():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [2])
    at.radio(key="measure").set_value("gad7").run()
    assert not crisis_boxes(at)
    for n in range(1, 8):
        at.radio(key=f"item-gad7-{n}").set_value(0)
    at.run()
    button(at, "See my result").click().run()
    assert not reminder_shown(at)
    button(at, "Change my answers").click().run()
    at.radio(key="measure").set_value("phq9").run()
    assert len(crisis_boxes(at)) == 1  # PHQ-9 still remembers


def test_idle_watch_is_set_to_tick_every_few_seconds():
    assert 0 < guard.IDLE_CHECK_SECONDS <= 30
    source = app_path().read_text()
    assert "@st.fragment(run_every=guard.IDLE_CHECK_SECONDS)" in source


def test_lock_notice_shows_on_the_page_the_user_is_on(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    at.sidebar.radio(key="page").set_value("Chat").run()
    CLOCK[0] += 601
    idle_tick(at)
    assert any("locked" in i.value and "10 minutes" in i.value for i in at.info)


def test_watcher_stops_when_the_key_goes_away_another_way(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    del at.session_state["vault"]
    idle_tick(at)
    assert not at._fragment_storage._fragments


def test_real_clock_rises_with_and_without_boottime(monkeypatch):
    monkeypatch.undo()  # the autouse fake clock off
    first = guard.now()
    assert guard.now() >= first
    monkeypatch.delattr("time.CLOCK_BOOTTIME", raising=False)
    assert isinstance(guard.now(), float)


def test_web_delete_mentions_a_reminder_that_is_still_set_up(
    fast_kdf, isolated_data_dir, tmp_path, monkeypatch
):
    from lisa_companion import remind

    home = tmp_path / "home"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    remind.systemd_dir().mkdir(parents=True)
    (remind.systemd_dir() / "lisa-checkin.timer").write_text("t")
    history = vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    history.add(MEASURES["phq9"].score([0] * 9, 0))
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("lisa remind --off" in unescape(s.value) for s in at.success)


def _reminder_home(tmp_path, monkeypatch):
    from lisa_companion import remind

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home" / ".config"))
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    remind.systemd_dir().mkdir(parents=True)
    (remind.systemd_dir() / "lisa-checkin.timer").write_text("t")
    return remind.systemd_dir()


def test_web_delete_with_nothing_to_delete_mentions_the_reminder_too(
    fast_kdf, isolated_data_dir, tmp_path, monkeypatch
):
    _reminder_home(tmp_path, monkeypatch)
    history = vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    history.add(MEASURES["phq9"].score([0] * 9, 0))
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    monkeypatch.setattr(vault, "delete_vault", lambda *a, **k: False)  # gone just before
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("lisa remind --off" in unescape(i.value) for i in at.info)


@pytest.mark.skipif(__import__("os").geteuid() == 0, reason="root ignores modes")
def test_web_delete_survives_an_unreadable_reminder_folder(
    fast_kdf, isolated_data_dir, tmp_path, monkeypatch
):
    folder = _reminder_home(tmp_path, monkeypatch)
    history = vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    history.add(MEASURES["phq9"].score([0] * 9, 0))
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    folder.chmod(0)
    try:
        at.text_input(key="delete-confirm").set_value("DELETE")
        button(at, "Delete my history").click().run()
    finally:
        folder.chmod(0o700)
    assert not at.exception
    assert any("Deleted." in unescape(s.value) for s in at.success)


def test_web_partial_delete_counts_as_deleted_with_a_warning(
    fast_kdf, isolated_data_dir, tmp_path, monkeypatch
):
    _reminder_home(tmp_path, monkeypatch)
    history = vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    history.add(MEASURES["phq9"].score([0] * 9, 0))
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    (isolated_data_dir / ".history.lisa.dir.tmp").mkdir()
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    text = " ".join(unescape(w.value) for w in at.warning)
    assert "history was deleted" in text and "full-disk encryption" in text
    assert "lisa remind --off" in text
    assert "vault" not in at.session_state
    assert not (isolated_data_dir / "history.lisa").exists()


def _position_of_credit_and_first_item(at, credit_text, radio_key):
    children = list(at.main)
    credit = next(
        i
        for i, e in enumerate(children)
        if e.type in ("caption", "markdown") and credit_text in unescape(str(e.value))
    )
    first = next(i for i, e in enumerate(children) if getattr(e, "key", None) == radio_key)
    return credit, first


def test_question_page_shows_the_credit_before_the_first_item():
    at = start("Check-in")
    at.radio(key="measure").set_value("who5").run()
    assert "Notice that higher numbers mean better well-being." in main_text(at)
    credit, first = _position_of_credit_and_first_item(
        at, "Geneva: World Health Organization; 2024", "item-who5-1"
    )
    assert credit < first
    at.radio(key="measure").set_value("phq9").run()
    credit, first = _position_of_credit_and_first_item(at, "Pfizer", "item-phq9-1")
    assert credit < first


def test_who5_answer_labels_show_their_scores_and_others_do_not():
    at = start("Check-in")
    at.radio(key="measure").set_value("who5").run()
    labels = at.radio(key="item-who5-1").options
    assert labels[0] == "0 · At no time" and labels[-1] == "5 · All of the time"
    assert len(labels) == 6
    at.radio(key="measure").set_value("phq9").run()
    assert not any(o[0].isdigit() for o in at.radio(key="item-phq9-1").options)
