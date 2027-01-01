"""The Streamlit floor must support every privacy flag ``lisa web`` passes."""

import re
from pathlib import Path

import pytest

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"
# client.showErrorDetails="none" first shipped in Streamlit 1.41.0; 1.40 only knew true/false.
SHOW_ERROR_DETAILS_FLOOR = (1, 41)


def test_web_extra_floor_supports_error_details_none():
    # Plain text, not tomllib: the package supports Python 3.10, which has no tomllib.
    match = re.search(
        r'^(?:optional-dependencies\.)?web\s*=\s*\[[^\]]*"streamlit\s*>=\s*(\d+)\.(\d+)[^"]*"',
        PYPROJECT.read_text(),
        re.MULTILINE,
    )
    assert match, "the web extra must pin streamlit with a >=X.Y floor"
    assert (int(match[1]), int(match[2])) >= SHOW_ERROR_DETAILS_FLOOR


def test_installed_streamlit_takes_a_string_for_error_details():
    config = pytest.importorskip("streamlit.config")
    # Private Streamlit API: skip (not fail) if a future release renames it.
    template = getattr(config, "_config_options_template", None)
    if template is None or "client.showErrorDetails" not in template:
        pytest.skip("streamlit.config._config_options_template layout changed")
    option_ = template["client.showErrorDetails"]
    assert option_.type is str  # a bool option would reject "none" at startup
