"""The Streamlit floor must support every privacy flag ``lisa web`` passes."""

import re
from pathlib import Path

import pytest

from lisa_companion.web import launch

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"
# client.showErrorDetails="none" first shipped in Streamlit 1.41.0; 1.40 only knew true/false.
SHOW_ERROR_DETAILS_FLOOR = (1, 41)


def option(command, name):
    return command[command.index(name) + 1]


def test_error_details_are_hidden_by_the_launch_command():
    assert option(launch.streamlit_command(8501), "--client.showErrorDetails") == "none"


def test_web_extra_floor_supports_error_details_none():
    # Plain text, not tomllib: the package supports Python 3.10, which has no tomllib.
    match = re.search(
        r'^optional-dependencies\.web\s*=\s*\["streamlit>=(\d+)\.(\d+)(?:\.\d+)?"\]',
        PYPROJECT.read_text(),
        re.MULTILINE,
    )
    assert match, "optional-dependencies.web must be a single streamlit>=X.Y requirement"
    assert (int(match[1]), int(match[2])) >= SHOW_ERROR_DETAILS_FLOOR


def test_installed_streamlit_takes_a_string_for_error_details():
    config = pytest.importorskip("streamlit.config")
    option_ = config._config_options_template["client.showErrorDetails"]
    assert option_.type is str  # a bool option would reject "none" at startup
