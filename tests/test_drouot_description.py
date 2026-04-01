"""Tests for Drouot description splitting and NER dedup guard."""


from sentinelle.agents.collecteur.scrapers.drouot import _parse_drouot_html
from sentinelle.core.models import AuctionLot

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_drouot_html(lot_id: int, h3_text: str) -> str:
    """Build minimal Drouot-style HTML with a single lot."""
    return f"""
    <div id="lot-{lot_id}">
        <a href="/fr/lots/{lot_id}">Link</a>
        <h3>{h3_text}</h3>
        <div class="text-gray-400 mt-4">live27 mars | 15:30</div>
        <p class="text-paragraph-price-xs">6 000 - 8 000 EUR</p>
    </div>
    """


# ---------------------------------------------------------------------------
# Description splitting tests
# ---------------------------------------------------------------------------

class TestDrouotDescriptionSplitting:
    """Verify that _parse_drouot_html splits title from description correctly."""

    def test_comma_split_standard(self):
        """Standard French auction format: title, medium, dimensions."""
        html = _make_drouot_html(
            1, "1 - Tableau huile sur toile, ecole francaise XVIIIe, 65 x 81 cm"
        )
        lots = _parse_drouot_html(html)
        assert len(lots) == 1
        lot = lots[0]
        assert lot.title == "Tableau huile sur toile"
        assert lot.description == "ecole francaise XVIIIe, 65 x 81 cm"
        assert lot.title not in lot.description

    def test_manuscrit_with_details(self):
        """Manuscript with editor and page count."""
        html = _make_drouot_html(
            2,
            "2 - Manuscrit autographe signe de Victor Hugo, lettre a son editeur, 2 pages in-4",
        )
        lots = _parse_drouot_html(html)
        assert len(lots) == 1
        lot = lots[0]
        assert lot.title == "Manuscrit autographe signe de Victor Hugo"
        assert "lettre a son editeur" in lot.description
        assert "2 pages in-4" in lot.description

    def test_no_comma(self):
        """No comma at all — description should be empty."""
        html = _make_drouot_html(3, "3 - Manuscrit autographe Victor Hugo")
        lots = _parse_drouot_html(html)
        assert len(lots) == 1
        lot = lots[0]
        assert lot.title == "Manuscrit autographe Victor Hugo"
        assert lot.description == ""

    def test_short_first_segment(self):
        """First segment too short (< 10 chars) — no split, empty description."""
        html = _make_drouot_html(4, "4 - Lot rare, manuscrit du XIIe siecle")
        lots = _parse_drouot_html(html)
        assert len(lots) == 1
        lot = lots[0]
        # "Lot rare" is 8 chars, falls below threshold
        assert lot.description == ""
        assert "Lot rare" in lot.title

    def test_comma_in_proper_name(self):
        """Known limitation: comma inside a proper name phrase splits incorrectly.

        "Portrait de Louis XVI, roi de France, huile sur toile" splits at
        the first comma after "XVI", losing "roi de France" from the title.
        This test documents current (imperfect) behavior, not ideal behavior.
        """
        # Known limitation: comma-first split breaks on proper names containing
        # commas. See ADR follow-ups for smarter splitting approach.
        html = _make_drouot_html(
            5, "5 - Portrait de Louis XVI, roi de France, huile sur toile"
        )
        lots = _parse_drouot_html(html)
        assert len(lots) == 1
        lot = lots[0]
        # Current behavior: splits at first comma after "XVI"
        assert lot.title == "Portrait de Louis XVI"
        assert "roi de France" in lot.description
        assert "huile sur toile" in lot.description
        # At minimum, the title contains the subject's name
        assert "Louis XVI" in lot.title

    def test_description_never_duplicates_title(self):
        """For any lot with a successful comma split, description != title."""
        html = _make_drouot_html(
            6, "6 - Grande toile ancienne, huile sur panneau, cadre dore"
        )
        lots = _parse_drouot_html(html)
        assert len(lots) == 1
        lot = lots[0]
        assert lot.description != lot.title
        assert not lot.description.startswith(lot.title)


# ---------------------------------------------------------------------------
# NER dedup guard tests
# ---------------------------------------------------------------------------

def _build_ner_text(lot: AuctionLot) -> str:
    """Replicate the NER text construction logic from analyste/agent.py."""
    if not lot.description:
        return lot.title
    elif lot.description.startswith(lot.title):
        return lot.description
    else:
        return f"{lot.title}. {lot.description}"


class TestNERDedupGuard:
    """Verify the NER dedup guard prevents doubled text."""

    def test_empty_description(self):
        """Empty description — text should be title only."""
        lot = AuctionLot(lot_id="T1", title="Tableau ancien", description="")
        text = _build_ner_text(lot)
        assert text == "Tableau ancien"
        assert text.count("Tableau ancien") == 1

    def test_description_starts_with_title(self):
        """Legacy data: description contains title as prefix — use description only."""
        lot = AuctionLot(
            lot_id="T2",
            title="Tableau ancien",
            description="Tableau ancien, huile sur toile, XVIIIe siecle",
        )
        text = _build_ner_text(lot)
        assert text == "Tableau ancien, huile sur toile, XVIIIe siecle"
        assert text.count("Tableau ancien") == 1

    def test_description_equals_title(self):
        """Legacy data: description is exact copy of title."""
        lot = AuctionLot(
            lot_id="T3",
            title="Manuscrit autographe",
            description="Manuscrit autographe",
        )
        text = _build_ner_text(lot)
        # startswith matches exact equality too
        assert text == "Manuscrit autographe"
        assert text.count("Manuscrit autographe") == 1

    def test_genuinely_different_description(self):
        """Normal case: description is supplementary info — concatenate."""
        lot = AuctionLot(
            lot_id="T4",
            title="Tableau huile sur toile",
            description="ecole francaise XVIIIe, 65 x 81 cm",
        )
        text = _build_ner_text(lot)
        assert text == "Tableau huile sur toile. ecole francaise XVIIIe, 65 x 81 cm"
        assert "Tableau huile sur toile" in text
        assert "ecole francaise XVIIIe" in text

    def test_no_title_duplication_in_any_case(self):
        """The title should never appear twice in the NER text."""
        cases = [
            AuctionLot(lot_id="C1", title="Test Title", description=""),
            AuctionLot(lot_id="C2", title="Test Title", description="Test Title"),
            AuctionLot(lot_id="C3", title="Test Title", description="Test Title, extra info"),
            AuctionLot(lot_id="C4", title="Test Title", description="Different content"),
        ]
        for lot in cases:
            text = _build_ner_text(lot)
            assert text.count(lot.title) == 1, (
                f"Title '{lot.title}' appears {text.count(lot.title)} times "
                f"in text '{text}' for lot {lot.lot_id}"
            )
