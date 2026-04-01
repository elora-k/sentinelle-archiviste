"""data.bnf.fr SPARQL search for the Croiseur agent."""

import logging

import httpx

from sentinelle.core.models import ArchiveMatch, LotAnalysis

logger = logging.getLogger(__name__)

BNF_SPARQL_ENDPOINT = "https://data.bnf.fr/sparql"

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


async def search_bnf_sparql(
    client: httpx.AsyncClient,
    analysis: LotAnalysis,
    *,
    endpoint: str = BNF_SPARQL_ENDPOINT,
    timeout: float = 15,
) -> list[ArchiveMatch]:
    """Query data.bnf.fr SPARQL endpoint for PERSON entities."""
    matches: list[ArchiveMatch] = []
    persons = [e.text for e in analysis.entities if e.type.value == "PERSON"]

    for person in persons[:3]:
        name_lower = person.lower().replace('"', '\\"')
        sparql_query = SPARQL_PERSON_TEMPLATE.format(name_lower=name_lower)

        try:
            r = await client.get(
                endpoint,
                params={"query": sparql_query, "format": "application/json"},
                timeout=timeout,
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
                match_score=round(_bnf_name_score(person, name), 2),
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
                    match_score=round(_bnf_name_score(person, name), 2),
                    url=viaf,
                    query_used=f'SPARQL person: "{person}"',
                    authority_uri=viaf,
                    birth_year=birth or None,
                    death_year=death or None,
                ))

    return matches


def _bnf_name_score(query_name: str, found_name: str) -> float:
    """Compute a simple similarity score between query and BnF name."""
    q_tokens = set(query_name.lower().split())
    f_tokens = set(found_name.lower().split())
    if not q_tokens:
        return 0.3
    overlap = len(q_tokens & f_tokens) / len(q_tokens)
    return 0.4 + overlap * 0.6
