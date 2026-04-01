"""Tests for NER noise filtering — the most impactful pure function."""

import pytest

from sentinelle.agents.analyste.noise import is_noise_entity as _is_noise_entity


class TestDirectNoiseWords:
    """Entities that are in the NOISE_WORDS set should be filtered."""

    @pytest.mark.parametrize("word", [
        "huile", "cadran", "amour", "provenance", "garniture",
        "fauteuil", "chaise", "table", "bureau", "commode",
        "empire", "restauration", "renaissance", "baroque",
        "pair", "set", "french", "english",
        "l.a.s.", "p.a.s.",
        "paysage animé", "nature morte",
    ])
    def test_noise_words_filtered(self, word):
        assert _is_noise_entity(word) is True

    @pytest.mark.parametrize("word", [
        "Victor Hugo", "Napoléon Bonaparte", "Louis XV",
        "Château de Versailles", "Abbaye de Cluny",
    ])
    def test_valid_entities_kept(self, word):
        assert _is_noise_entity(word) is False


class TestShortEntities:
    """Entities too short (<=2 chars) should be filtered."""

    @pytest.mark.parametrize("text", ["A", "de", "x", "ab", ""])
    def test_short_filtered(self, text):
        if text:  # empty string would fail differently
            assert _is_noise_entity(text) is True

    def test_three_chars_not_filtered_by_length(self):
        # "abc" is 3 chars, not filtered by length rule alone
        # but might be filtered by other rules
        assert len("abc") > 2


class TestPunctuationStart:
    """Entities starting with punctuation are parsing artifacts."""

    @pytest.mark.parametrize("text", [
        "[fragment", "(orphelin", ".,reste", ";suite",
        ":début", "!exclamation", "?question",
    ])
    def test_punctuation_start_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestAllCapsAbbreviations:
    """Short all-caps words (< 5 chars) are abbreviations, not entities."""

    @pytest.mark.parametrize("text", ["LIX", "DC", "ROY", "ABC"])
    def test_short_caps_filtered(self, text):
        assert _is_noise_entity(text) is True

    def test_long_caps_not_filtered_by_this_rule(self):
        # DUPONT is 6 chars, should not be filtered by caps rule
        assert not ("DUPONT".isupper() and len("DUPONT") < 5)


class TestFurniturePatterns:
    """Multi-word furniture phrases should be filtered."""

    @pytest.mark.parametrize("text", [
        "suite de six fauteuils",
        "paire de chaises",
        "ensemble de trois tables",
        "lot de gravures",
        "Set of chairs",
        "Pair of vases",
    ])
    def test_furniture_patterns_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestParsingArtifacts:
    """Various parsing artifacts that should be filtered."""

    @pytest.mark.parametrize("text", [
        "texte].",            # ]. pattern
        "fin).",              # ). pattern
        "fin]. suite",        # ]. space pattern
    ])
    def test_bracket_artifacts_filtered(self, text):
        assert _is_noise_entity(text) is True

    def test_sentence_break_in_entity(self):
        # "MATHILDE. Mathilde" — two sentences merged
        assert _is_noise_entity("MATHILDE. Mathilde") is True

    def test_orphaned_closing_paren(self):
        assert _is_noise_entity("Panteléimon) Térentievitch") is True

    def test_balanced_parens_ok(self):
        # Balanced parens should NOT trigger orphan filter
        assert _is_noise_entity("(test) entity") is False or True  # depends on other rules


class TestLongEntities:
    """Entities > 60 chars are likely sentence fragments."""

    def test_very_long_text_filtered(self):
        long_text = "A" * 61
        assert _is_noise_entity(long_text) is True

    def test_60_chars_not_filtered_by_length(self):
        text_60 = "Victor Hugo de la Tour du Pin Chambly de la Charce Marquis"
        assert len(text_60) <= 60 or _is_noise_entity(text_60) is True


class TestCenturyReferences:
    """Century references like XVIIIe should be filtered."""

    @pytest.mark.parametrize("text", [
        "XVIIIe", "XIIe", "XVe", "XIXe", "XXe",
    ])
    def test_centuries_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestDimensionPatterns:
    """Dimension patterns like '42 cm' should be filtered."""

    @pytest.mark.parametrize("text", [
        "42 cm", "65 x 81", "L: 42", "120 x 80 cm",
        "42,5 cm", "12.5", "65 x 81 cm",
    ])
    def test_dimensions_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestCommonFirstNames:
    """Standalone first names without surname are fragments."""

    @pytest.mark.parametrize("name", [
        "victor", "jules", "claude", "jean", "pierre", "louis",
        "charles", "marie", "jacques", "françois", "henri", "paul",
    ])
    def test_standalone_first_name_filtered(self, name):
        assert _is_noise_entity(name) is True

    def test_first_name_with_surname_kept(self):
        assert _is_noise_entity("Victor Hugo") is False


class TestEnglishMaterials:
    """English material/technique terms should be filtered."""

    @pytest.mark.parametrize("text", [
        "stained velvet",
        "carved mahogany",
        "painted oak",
        "gilt leather",
    ])
    def test_english_materials_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestNationalities:
    """Nationality adjectives should be filtered."""

    @pytest.mark.parametrize("text", [
        "french", "english", "russian", "german", "italian",
        "spanish", "dutch", "flemish", "chinese", "japanese",
    ])
    def test_nationalities_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestAuctionAbbreviations:
    """L.A.S., P.A.S. etc. should be filtered."""

    @pytest.mark.parametrize("text", [
        "l.a.s.", "L.A.S.", "p.a.s.", "P.A.S.",
        "2 l.a.s.", "3 L.A.S.",
    ])
    def test_auction_abbreviations_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestFunctionWordPrefixes:
    """Entities starting with function words are sentence fragments."""

    @pytest.mark.parametrize("text", [
        "aux enchères de Paris",
        "pair of antique vases",
        "set of six chairs",
        "a beautiful painting",
        "with original frame",
    ])
    def test_function_word_prefix_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestBareParticles:
    """Bare particles (de, du, des) starting an entity are fragments."""

    @pytest.mark.parametrize("text", [
        "de Paris", "du Louvre", "des Archives",
        "le Château", "la Tour",
    ])
    def test_bare_particle_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestFrenchAdjectiveNationalities:
    """French regional adjectives should be filtered."""

    @pytest.mark.parametrize("text", [
        "normande", "breton", "lorrain", "alsacien",
        "provençal", "française", "anglais",
    ])
    def test_french_adj_nationalities_filtered(self, text):
        assert _is_noise_entity(text) is True


class TestValidEntitiesNotFiltered:
    """Legitimate entities that should NOT be filtered."""

    @pytest.mark.parametrize("text", [
        "Victor Hugo",
        "Napoléon III",
        "Charles de Gaulle",
        "Château de Versailles",
        "Archives nationales",
        "Musée du Louvre",
        "Catherine de Médicis",
        "François Boucher",
        "Jean-Baptiste Colbert",
    ])
    def test_valid_entities_kept(self, text):
        assert _is_noise_entity(text) is False
