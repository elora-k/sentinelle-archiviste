"""Agent Croiseur — Reconciliation with public archives (Gallica, data.bnf.fr, POP)."""

import asyncio
import logging
from typing import Optional

import httpx
import xmltodict

from sentinelle.core.models import ArchiveMatch, LotAnalysis

logger = logging.getLogger(__name__)


class Croiseur:
    """Search public archives for matches with auction lot entities."""

    GALLICA_SRU = "https://gallica.bnf.fr/SRU"
    BNF_SPARQL_ENDPOINT = "https://data.bnf.fr/sparql"
    POP_BASE = "https://api.pop.culture.gouv.fr"

    SPARQL_PERSON_TEMPLATE = """
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX bnf-onto: <http://data.bnf.fr/ontology/bnf-onto/>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
SELECT ?person ?name ?birth ?death ?viaf WHERE {{
  ?person a foaf:Person ;
          foaf:name ?name .
  OPTIONAL {{ ?person bnf-onto:firstYear ?birth }}
  OPTIONAL {{ ?person bnf-onto:lastYear ?death }}
  OPTIONAL {{ ?person owl:sameAs ?viaf . FILTER(contains(str(?viaf), "viaf.org")) }}
  FILTER(contains(lcase(?name), "{name_lower}"))
}} LIMIT 3
""".strip()

    def __init__(self, config: dict):
        self.config = config.get("reconciliation", {})
        self.gallica_enabled = self.config.get("gallica", {}).get("enabled", True)
        self.min_score = self.config.get("match_threshold", 0.5)
        self.timeout = self.config.get("gallica", {}).get("timeout", 15)

        bnf_cfg = self.config.get("bnf_sparql", {})
        self.bnf_sparql_enabled = bnf_cfg.get("enabled", False)
        self.bnf_sparql_endpoint = bnf_cfg.get("endpoint", self.BNF_SPARQL_ENDPOINT)
        self.bnf_sparql_timeout = bnf_cfg.get("timeout", 15)

        pop_cfg = self.config.get("pop", {})
        self.pop_enabled = pop_cfg.get("enabled", True)
        self.pop_timeout = pop_cfg.get("timeout", 10)

    async def reconcile(self, analyses: list[LotAnalysis]) -> list[LotAnalysis]:
        """Add archive matches to each lot analysis — parallel execution."""
        # Semaphore: max 3 concurrent lot reconciliations (avoids hammering APIs)
        sem = asyncio.Semaphore(3)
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
                    gallica_matches = await self._search_gallica(client, analysis)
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
                    bnf_matches = await self._search_bnf_sparql(client, analysis)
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
                    pop_matches = await self._search_pop(client, analysis)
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

    # ------------------------------------------------------------------
    # data.bnf.fr SPARQL
    # ------------------------------------------------------------------

    async def _search_bnf_sparql(
        self, client: httpx.AsyncClient, analysis: LotAnalysis
    ) -> list[ArchiveMatch]:
        """Query data.bnf.fr SPARQL endpoint for PERSON entities."""
        matches: list[ArchiveMatch] = []
        persons = [e.text for e in analysis.entities if e.type.value == "PERSON"]

        for person in persons[:3]:
            name_lower = person.lower().replace('"', '\\"')
            sparql_query = self.SPARQL_PERSON_TEMPLATE.format(name_lower=name_lower)

            try:
                r = await client.get(
                    self.bnf_sparql_endpoint,
                    params={"query": sparql_query, "format": "application/json"},
                    timeout=self.bnf_sparql_timeout,
                )
                r.raise_for_status()
                data = r.json()
            except Exception as e:
                logger.debug(f"BnF SPARQL error for '{person}': {e}")
                continue

            bindings = data.get("results", {}).get("bindings", [])
            for binding in bindings:
                person_uri = binding.get("person", {}).get("value", "")
                name = binding.get("name", {}).get("value", "")
                birth = binding.get("birth", {}).get("value", "")
                death = binding.get("death", {}).get("value", "")
                viaf = binding.get("viaf", {}).get("value", "")

                matches.append(ArchiveMatch(
                    archive_name="data.bnf.fr",
                    archive_title=name,
                    archive_creator=name,
                    match_score=round(self._bnf_name_score(person, name), 2),
                    ark_id=person_uri if "ark:" in person_uri else None,
                    url=person_uri,
                    query_used=f'SPARQL person: "{person}"',
                    authority_uri=person_uri,
                    birth_year=birth or None,
                    death_year=death or None,
                ))

                if viaf:
                    matches.append(ArchiveMatch(
                        archive_name="data.bnf.fr",
                        archive_title=name,
                        archive_creator=name,
                        match_score=round(self._bnf_name_score(person, name), 2),
                        url=viaf,
                        query_used=f'SPARQL person: "{person}"',
                        authority_uri=viaf,
                        birth_year=birth or None,
                        death_year=death or None,
                    ))

        return matches

    @staticmethod
    def _bnf_name_score(query_name: str, found_name: str) -> float:
        """Compute a simple similarity score between query and BnF name."""
        q_tokens = set(query_name.lower().split())
        f_tokens = set(found_name.lower().split())
        if not q_tokens:
            return 0.3
        overlap = len(q_tokens & f_tokens) / len(q_tokens)
        return 0.4 + overlap * 0.6

    # ------------------------------------------------------------------
    # POP — Plateforme Ouverte du Patrimoine
    # ------------------------------------------------------------------

    async def _search_pop(
        self, client: httpx.AsyncClient, analysis: LotAnalysis
    ) -> list[ArchiveMatch]:
        """Query POP (Joconde, Palissy) for ARTIFACT and PERSON entities."""
        matches: list[ArchiveMatch] = []
        entities = [
            e.text for e in analysis.entities
            if e.type.value in ("ARTIFACT", "PERSON", "PLACE")
        ]

        for entity in entities[:2]:
            for base, label in [("joconde", "Joconde"), ("palissy", "Palissy")]:
                try:
                    r = await client.get(
                        f"{self.POP_BASE}/search/{base}",
                        params={"q": entity, "size": 3},
                        timeout=self.pop_timeout,
                    )
                    if r.status_code != 200:
                        continue
                    data = r.json()
                    hits = data.get("hits", {}).get("hits", [])
                    for hit in hits:
                        src = hit.get("_source", {})
                        title = (
                            src.get("TICO") or src.get("TITR") or
                            src.get("DENO") or src.get("OBJET", "")
                        )
                        if not title:
                            continue
                        ref = src.get("REF", "")
                        prot = src.get("PROT", "")
                        loca = src.get("LOCA") or src.get("LIEU", "")
                        auteur = src.get("AUTR") or src.get("AUTR2", "")
                        museo = src.get("MUSEO", "")

                        # Score: boost if protection MH mentioned
                        score = 0.55
                        if prot and ("classé" in prot.lower() or "inscrit" in prot.lower()):
                            score = 0.85

                        url = (
                            f"https://www.pop.culture.gouv.fr/notice/{base}/{ref}"
                            if ref else ""
                        )
                        matches.append(ArchiveMatch(
                            archive_name=f"POP-{label}",
                            archive_title=title,
                            archive_creator=auteur,
                            match_score=score,
                            url=url,
                            query_used=f"POP {label}: {entity}",
                            authority_uri=url or None,
                        ))
                except Exception as e:
                    logger.debug(f"POP {base} error for '{entity}': {e}")

        return matches

    # ------------------------------------------------------------------
    # Gallica SRU
    # ------------------------------------------------------------------

    async def _search_gallica(
        self, client: httpx.AsyncClient, analysis: LotAnalysis
    ) -> list[ArchiveMatch]:
        """Search Gallica for matches using lot title and person entities."""
        matches = []

        title_words = [w for w in analysis.lot.title.split() if len(w) > 4]
        if title_words:
            query = f'dc.title any "{" ".join(title_words[:5])}"'
            results = await self._sru_search(client, query)
            for r in results:
                score = self._calc_score(analysis.lot.title, r)
                if score >= self.min_score:
                    matches.append(self._to_match(r, score, query))

        persons = [e.text for e in analysis.entities if e.type.value == "PERSON"]
        for person in persons[:3]:
            query = f'dc.creator any "{person}"'
            results = await self._sru_search(client, query)
            for r in results:
                if any(m.ark_id == r.get("ark_id") for m in matches):
                    continue
                score = self._calc_score(analysis.lot.title, r, person)
                if score >= self.min_score:
                    matches.append(self._to_match(r, score, query))

        return matches

    async def _sru_search(self, client: httpx.AsyncClient, query: str) -> list[dict]:
        """Execute SRU query against Gallica."""
        try:
            r = await client.get(self.GALLICA_SRU, params={
                "operation": "searchRetrieve",
                "version": "1.2",
                "query": query,
                "maximumRecords": "5",
                "recordSchema": "info:srw/schema/1/dcxml-v1.1",
            })
            r.raise_for_status()
            return self._parse_sru_response(r.text)
        except Exception as e:
            logger.debug(f"Gallica SRU error: {e}")
            return []

    def _parse_sru_response(self, xml_text: str) -> list[dict]:
        """Parse SRU XML response."""
        try:
            data = xmltodict.parse(xml_text)
            records = (
                data.get("searchRetrieveResponse", {})
                .get("records", {})
                .get("record", [])
            )
            if isinstance(records, dict):
                records = [records]

            results = []
            for rec in records:
                dc = rec.get("recordData", {}).get(
                    "srw_dc:dc", rec.get("recordData", {})
                )
                if not dc:
                    continue

                title = dc.get("dc:title", "")
                if isinstance(title, list):
                    title = title[0] if title else ""

                creator = dc.get("dc:creator", "")
                if isinstance(creator, list):
                    creator = ", ".join(creator)

                date_val = dc.get("dc:date", "")
                if isinstance(date_val, list):
                    date_val = date_val[0] if date_val else ""

                identifier = dc.get("dc:identifier", "")
                if isinstance(identifier, list):
                    ark = next(
                        (i for i in identifier if "ark:" in str(i)),
                        identifier[0] if identifier else "",
                    )
                    identifier = str(ark)

                results.append({
                    "title": str(title),
                    "creator": str(creator),
                    "date": str(date_val),
                    "ark_id": str(identifier),
                })

            return results
        except Exception as e:
            logger.debug(f"SRU parse error: {e}")
            return []

    def _calc_score(self, lot_title: str, record: dict, creator: str = "") -> float:
        """Calculate match confidence score."""
        score = 0.3

        lot_words = set(lot_title.lower().split())
        rec_words = set(record.get("title", "").lower().split())
        if lot_words:
            overlap = len(lot_words & rec_words) / len(lot_words)
            score += overlap * 0.4

        if creator and creator.lower() in record.get("creator", "").lower():
            score += 0.3

        return min(1.0, score)

    def _to_match(self, record: dict, score: float, query: str) -> ArchiveMatch:
        """Convert SRU record to ArchiveMatch."""
        ark = record.get("ark_id", "")
        url = f"https://gallica.bnf.fr/{ark}" if "ark:" in ark else ""

        return ArchiveMatch(
            archive_name="Gallica",
            archive_title=record.get("title", ""),
            archive_creator=record.get("creator", ""),
            archive_date=record.get("date", ""),
            match_score=round(score, 2),
            ark_id=ark if "ark:" in ark else None,
            url=url,
            query_used=query,
        )
