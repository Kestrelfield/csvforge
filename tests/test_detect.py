from pathlib import Path

from csvforge import detect

FIXTURES = Path(__file__).parent / "fixtures"


def test_detect_latin1_encoding():
    # These bytes decode identically under cp1252 and latin-1; either is a
    # correct detection (cp1252 is tried first), what matters is the text.
    enc = detect.detect_encoding(FIXTURES / "messy_semicolon_latin1.csv")
    assert enc in ("cp1252", "latin-1")
    text = detect.read_sample_text(FIXTURES / "messy_semicolon_latin1.csv", enc)
    assert "José" in text and "Malmö" in text


def test_detect_utf8_encoding():
    enc = detect.detect_encoding(FIXTURES / "clean.csv")
    assert enc in ("utf-8-sig", "utf-8")


def test_detect_semicolon_delimiter():
    text = detect.read_sample_text(FIXTURES / "messy_semicolon_latin1.csv", "latin-1")
    assert detect.detect_delimiter(text) == ";"


def test_detect_tab_delimiter():
    text = detect.read_sample_text(FIXTURES / "tabs_dup_headers.csv", "utf-8")
    assert detect.detect_delimiter(text) == "\t"


def test_detect_comma_delimiter():
    text = detect.read_sample_text(FIXTURES / "clean.csv", "utf-8")
    assert detect.detect_delimiter(text) == ","
