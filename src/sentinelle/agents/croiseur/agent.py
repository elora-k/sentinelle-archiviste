"""Agent Croiseur — Reconciliation with public archives (Gallica, data.bnf.fr, POP)."""

import asyncio
import logging

import httpx

from sentinelle.core.agent import Agent
from sentinelle.core.models import ArchiveMatch, CroiseurInput, CroiseurOutput, LotAnalysis

from sentinelle.agents.croiseur.bnf_sparql import search_bnf_sparql, BNF_SPARQL_ENDPOINT
from sentinelle.agents.croiseur.gallica import search_gallica
from sentinelle.agents.croiseur.pop import search_pop

logger = logging.getLogger(__name__)


class Croiseur(Agent[CroiseurInput, CroiseurOutput]):
    """Search public archives for matches with auction lot entities."""

    def __init__(self, config: dict):
        self.config = config.get("reconciliation", {})
        self.gallica_enabled = self.config.get("gallica", {}).get("enabled", True)
        self.min_score = self.config.get("match_threshold", 0.5)
        self.timeout = self.config.get("gallica", {}).get("timeout", 15)

        bnf_cfg = self.config.get("bnf_sparql", {})
        self.bnf_sparql_enabled = bnf_cfg.get("enabled", False)
        self.bnf_sparql_endpoint = bnf_cfg.get("endpoint", BNF_SPARQL_ENDPOINT)
        self.bnf_sparql_timeout = bnf_cfg.get("timeout", 15)

        pop_cfg = self.config.get("pop", {})
        self.pop_enabled = pop_cfg.get("enabled", True)
        self.pop_timeout = pop_cfg.get("timeout", 10)

    async def run(self, input: CroiseurInput) -> CroiseurOutput:
        """Agent protocol entry point."""
        analyses = await self.reconcile(input.analyses)
        return CroiseurOutput(analyses=analyses)

    async def reconcile(self, analyses: list[LotAnalysis]) -> list[LotAnalysis]:
        """Add archive matches to each lot analysis — parallel execution."""
        # Semaphore: max 5 concurrent lot reconciliations
        sem = asyncio.Semaphore(5)
        async with httpx.AsyncClient(
            timeout=self.timeout, follow_redirects=True
        ) as client:
            tasks = [self._reconcile_one(client, sem, a) for a in analyses]
            results = await asyncio.gather(*tasks)

        total = sum(len(a.archive_matches) for a in results)
        logger.info(f"Reconciliation complete: {total} total matches")
        return list(results)

    async def _reconcile_one(
        self,
        client: httpx.AsyncClient,
        sem: asyncio.Semaphore,
        analysis: LotAnalysis,
    ) -> LotAnalysis:
        """Reconcile a single lot analysis against all enabled sources."""
        async with sem:
            matches: list[ArchiveMatch] = []

            if self.gallica_enabled:
                try:
                    gallica_matches = await search_gallica(
                        client, analysis, min_score=self.min_score
                    )
                    matches.extend(gallica_matches)
                    if gallica_matches:
                        logger.info(
                            f"{analysis.lot.lot_id}: {len(gallica_matches)} Gallica matches"
                        )
                except Exception as e:
                    logger.warning(
                        f"Gallica reconciliation failed for {analysis.lot.lot_id}: {e}"
                    )

            if self.bnf_sparql_enabled:
                try:
                    bnf_matches = await search_bnf_sparql(
                        client,
                        analysis,
                        endpoint=self.bnf_sparql_endpoint,
                        timeout=self.bnf_sparql_timeout,
                    )
                    matches.extend(bnf_matches)
                    if bnf_matches:
                        logger.info(
                            f"{analysis.lot.lot_id}: {len(bnf_matches)} data.bnf.fr matches"
                        )
                except Exception as e:
                    logger.warning(
                        f"BnF SPARQL reconciliation failed for {analysis.lot.lot_id}: {e}"
                    )

            if self.pop_enabled:
                try:
                    pop_matches = await search_pop(
                        client,
                        analysis,
                        timeout=self.pop_timeout,
                    )
                    matches.extend(pop_matches)
                    if pop_matches:
                        logger.info(
                            f"{analysis.lot.lot_id}: {len(pop_matches)} POP matches"
                        )
                except Exception as e:
                    logger.warning(
                        f"POP reconciliation failed for {analysis.lot.lot_id}: {e}"
                    )

            analysis.archive_matches = matches
            return analysis
