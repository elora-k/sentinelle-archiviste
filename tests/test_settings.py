"""Tests for typed configuration settings."""

import pytest

from sentinelle.core.settings import AppSettings


class TestAppSettings:
    """Test loading and validating AppSettings."""

    def test_defaults(self):
        """Default settings should be valid."""
        s = AppSettings()
        assert s.mlx.model_path == "mlx-community/Qwen2.5-3B-Instruct-4bit"
        assert s.collecteur.interencheres.base_url == "https://www.interencheres.com"
        assert s.ner.spacy_model == "fr_core_news_sm"
        assert s.reconciliation.gallica.enabled is True
        assert s.report.urgency_red_days == 7
        assert s.report.urgency_orange_days == 14

    def test_from_yaml(self):
        """Load from actual agents.yaml config file."""
        s = AppSettings.from_yaml("config/agents.yaml")
        assert s.collecteur.drouot.enabled is True
        assert s.collecteur.drouot.base_url == "https://drouot.com"
        assert s.ner.cidoc.version == "7.2"
        assert s.reconciliation.gallica.sru_endpoint == "https://gallica.bnf.fr/SRU"
        assert s.reconciliation.pop.enabled is True

    def test_extra_keys_ignored(self):
        """YAML has keys not in our model (htr, workflow, human_loop) — should not fail."""
        s = AppSettings.from_yaml("config/agents.yaml")
        assert s is not None  # No ValidationError

    def test_to_dict_roundtrip(self):
        """to_dict should produce a dict compatible with legacy code."""
        s = AppSettings.from_yaml("config/agents.yaml")
        d = s.to_dict()
        assert isinstance(d, dict)
        assert "collecteur" in d
        assert "ner" in d
        assert d["collecteur"]["drouot"]["base_url"] == "https://drouot.com"

    def test_missing_yaml_uses_defaults(self):
        """Missing YAML file should return default settings with warning."""
        s = AppSettings.from_yaml("nonexistent/path.yaml")
        assert s.mlx.model_path == "mlx-community/Qwen2.5-3B-Instruct-4bit"

    def test_override_values(self):
        """Settings can be overridden via constructor."""
        from sentinelle.core.settings import MLXSettings
        s = AppSettings(mlx=MLXSettings(max_tokens=1024, temperature=0.5))
        assert s.mlx.max_tokens == 1024
        assert s.mlx.temperature == 0.5
