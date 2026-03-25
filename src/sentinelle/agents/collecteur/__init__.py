"""Collecteur Agent - Web scraping for archival documents."""

from sentinelle.agents.collecteur.agent import CollecteurAgent
from sentinelle.agents.collecteur.schemas import ScrapedDocument, ScrapedLot

__all__ = ["CollecteurAgent", "ScrapedDocument", "ScrapedLot"]
