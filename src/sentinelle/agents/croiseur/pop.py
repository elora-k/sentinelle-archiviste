"""POP (Plateforme Ouverte du Patrimoine) search for the Croiseur agent."""

import logging

import httpx

from sentinelle.core.models import ArchiveMatch, LotAnalysis

logger = logging.getLogger(__name__)

POP_BASE = "https://api.pop.culture.gouv.fr"


async def search_pop(
    client: httpx.AsyncClient,
    analysis: LotAnalysis,
    *,
    timeout: float = 10,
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
                    f"{POP_BASE}/search/{base}",
                    params={"q": entity, "size": 3},
                    timeout=timeout,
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
                    auteur = src.get("AUTR") or src.get("AUTR2", "")

                    # Score: boost if protection MH mentioned
                    score = 0.55
                    if prot and ("classe" in prot.lower() or "inscrit" in prot.lower()):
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
