"""Slim Collecteur agent — orchestrates scrapers."""

import logging
from typing import Optional

from sentinelle.agents.collecteur.demo_data import DEMO_LOTS
from sentinelle.agents.collecteur.parsing import (
    parse_drouot_date,
    parse_estimation,
)
from sentinelle.agents.collecteur.scrapers.drouot import scrape_drouot
from sentinelle.agents.collecteur.scrapers.gazette import scrape_gazette_drouot
from sentinelle.agents.collecteur.scrapers.interencheres import scrape_interencheres
from sentinelle.core.agent import Agent
from sentinelle.core.models import AuctionLot, CollecteurInput, CollecteurOutput

logger = logging.getLogger(__name__)


class Collecteur(Agent[CollecteurInput, CollecteurOutput]):
    """Scrape auction sites for cultural heritage lots."""

    def __init__(self, config: dict):
        self.config = config.get("collecteur", {})
        self.timeout = 30
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.1",
        }

    async def run(self, input: CollecteurInput) -> CollecteurOutput:
        """Agent protocol entry point."""
        lots = await self.collect(demo=input.demo)
        return CollecteurOutput(lots=lots)

    async def collect(self, demo: bool = True) -> list[AuctionLot]:
        """Collect lots from auction sites or demo data."""
        if demo:
            logger.info("Using demo data (8 lots)")
            return list(DEMO_LOTS)

        lots: list[AuctionLot] = []

        ie_config = self.config.get("interencheres", {})
        if ie_config.get("enabled", True):
            ie_lots = await scrape_interencheres(
                ie_config, self.headers, self.timeout
            )
            lots.extend(ie_lots)

        dr_config = self.config.get("drouot", {})
        if dr_config.get("enabled", False):
            dr_lots = await scrape_drouot(dr_config, self.headers, self.timeout)
            lots.extend(dr_lots)

        gd_config = self.config.get("gazette_drouot", {})
        if gd_config.get("enabled", False):
            gd_lots = await scrape_gazette_drouot(
                gd_config, self.headers, self.timeout
            )
            lots.extend(gd_lots)

        logger.info(f"Collected {len(lots)} lots total")
        return lots

    # -- Backward-compat wrappers so tests calling methods still work --------

    def _parse_estimation(
        self, price_text: str
    ) -> tuple[Optional[float], Optional[float]]:
        """Delegate to standalone parse_estimation()."""
        return parse_estimation(price_text)

    def _parse_drouot_date(self, date_text: str) -> Optional[str]:
        """Delegate to standalone parse_drouot_date()."""
        return parse_drouot_date(date_text)
