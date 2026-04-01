"""Tests for Drouot date parsing — handles French month names."""

import pytest
from datetime import date

from sentinelle.agents.collecteur_agent import Collecteur


@pytest.fixture
def collecteur():
    return Collecteur(config={})


class TestDrouotDateParsing:
    """Parse various Drouot date format strings."""

    @pytest.mark.parametrize("text, month, day", [
        ("live27 mars | 15:30", 3, 27),
        ("online Jusqu'au 29 mars | 19:05", 3, 29),
        ("live15 avril | 14:00", 4, 15),
        ("1 décembre | 10:00", 12, 1),
        ("live 5 janvier | 20:00", 1, 5),
    ])
    def test_basic_date_extraction(self, collecteur, text, month, day):
        result = collecteur._parse_drouot_date(text)
        assert result is not None
        parts = result.split("-")
        assert int(parts[1]) == month
        assert int(parts[2]) == day

    def test_returns_iso_format(self, collecteur):
        result = collecteur._parse_drouot_date("live15 avril | 14:00")
        assert result is not None
        # Should be YYYY-MM-DD
        parts = result.split("-")
        assert len(parts) == 3
        assert len(parts[0]) == 4  # year
        assert len(parts[1]) == 2  # month
        assert len(parts[2]) == 2  # day

    def test_no_date_returns_none(self, collecteur):
        assert collecteur._parse_drouot_date("no date here") is None
        assert collecteur._parse_drouot_date("") is None

    def test_past_month_wraps_to_next_year(self, collecteur):
        """If the month is in the past, assume next year."""
        today = date.today()
        # Pick a month that is definitely in the past
        if today.month > 1:
            past_month_names = [
                "janvier", "février", "mars", "avril", "mai", "juin",
                "juillet", "août", "septembre", "octobre", "novembre", "décembre",
            ]
            past_month = past_month_names[0]  # January is past if we're after January
            if today.month > 1:
                result = collecteur._parse_drouot_date(f"live15 {past_month} | 10:00")
                if result:
                    year = int(result.split("-")[0])
                    assert year == today.year + 1

    def test_all_french_months(self, collecteur):
        months = [
            "janvier", "février", "mars", "avril",
            "mai", "juin", "juillet", "août",
            "septembre", "octobre", "novembre", "décembre",
        ]
        for i, month in enumerate(months, 1):
            result = collecteur._parse_drouot_date(f"live15 {month} | 14:00")
            assert result is not None, f"Failed to parse month: {month}"
            parsed_month = int(result.split("-")[1])
            assert parsed_month == i, f"Expected month {i} for {month}, got {parsed_month}"
