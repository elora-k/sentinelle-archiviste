"""Tests for estimation price parsing — handles French number formatting."""

import pytest

from sentinelle.agents.collecteur_agent import Collecteur


@pytest.fixture
def collecteur():
    return Collecteur(config={})


class TestRangeParsing:
    """Parse 'min - max' estimation strings."""

    @pytest.mark.parametrize("text, expected", [
        ("6 000 - 8 000 €", (6000.0, 8000.0)),
        ("300 - 500 €", (300.0, 500.0)),
        ("1 200 - 1 500 EUR", (1200.0, 1500.0)),
        ("100–200 €", (100.0, 200.0)),  # en-dash
        ("10 000 - 15 000 €", (10000.0, 15000.0)),
    ])
    def test_range_parsed(self, collecteur, text, expected):
        result = collecteur._parse_estimation(text)
        assert result == expected


class TestSingleValueParsing:
    """Parse single-value estimations."""

    @pytest.mark.parametrize("text, expected", [
        ("300 €", (300.0, 300.0)),
        ("1 500 EUR", (1500.0, 1500.0)),
        ("50€", (50.0, 50.0)),
    ])
    def test_single_value_parsed(self, collecteur, text, expected):
        result = collecteur._parse_estimation(text)
        assert result == expected


class TestNoEstimation:
    """Strings that indicate no estimation."""

    @pytest.mark.parametrize("text", [
        "", "Aucune", "aucune", "Sur demande", "sur demande", "NC", "nc",
    ])
    def test_no_estimation(self, collecteur, text):
        assert collecteur._parse_estimation(text) == (None, None)


class TestSpecialSpaces:
    """French uses narrow no-break space (\\u202f) as thousands separator."""

    def test_narrow_no_break_space(self, collecteur):
        text = "6\u202f000 - 8\u202f000 €"
        assert collecteur._parse_estimation(text) == (6000.0, 8000.0)

    def test_no_break_space(self, collecteur):
        text = "6\u00a0000 - 8\u00a0000 €"
        assert collecteur._parse_estimation(text) == (6000.0, 8000.0)

    def test_thin_space(self, collecteur):
        text = "6\u2009000 - 8\u2009000 €"
        assert collecteur._parse_estimation(text) == (6000.0, 8000.0)
