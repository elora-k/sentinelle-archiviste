"""Gallica SRU search for the Croiseur agent."""

import logging

import httpx
import xmltodict

from sentinelle.core.models import ArchiveMatch, LotAnalysis

logger = logging.getLogger(__name__)

GALLICA_SRU = "https://gallica.bnf.fr/SRU"

# ---------------------------------------------------------------------------
# Language detection (standalone heuristic, duplicated from NER to avoid
# circular imports between analyste and croiseur packages)
# ---------------------------------------------------------------------------

FRENCH_MARKERS: set[str] = {
    "de", "du", "des", "le", "la", "les", "un", "une",
    "en", "et", "sur", "avec", "pour", "dans",
}


def _detect_language(text: str) -> str:
    """Return 'fr' or 'en' using a simple French-marker heuristic."""
    words = set(text.lower().split()[:30])
    french_count = len(words & FRENCH_MARKERS)
    return "fr" if french_count >= 3 else "en"


# ---------------------------------------------------------------------------
# English → French art / auction term translation
# ---------------------------------------------------------------------------

EN_FR_ART_TERMS: dict[str, str] = {
    # media & techniques
    "painting": "peinture",
    "drawing": "dessin",
    "sculpture": "sculpture",
    "manuscript": "manuscrit",
    "furniture": "mobilier",
    "tapestry": "tapisserie",
    "portrait": "portrait",
    "landscape": "paysage",
    "engraving": "gravure",
    "watercolor": "aquarelle",
    "watercolour": "aquarelle",
    "etching": "eau-forte",
    "lithograph": "lithographie",
    "print": "estampe",
    "photograph": "photographie",
    "ceramic": "céramique",
    "pottery": "poterie",
    "porcelain": "porcelaine",
    "jewellery": "bijou",
    "jewelry": "bijou",
    "textile": "textile",
    "miniature": "miniature",
    "fresco": "fresque",
    "mosaic": "mosaïque",
    "altarpiece": "retable",
    "reliquary": "reliquaire",
    # materials
    "bronze": "bronze",
    "marble": "marbre",
    "ivory": "ivoire",
    "silver": "argent",
    "gold": "or",
    "wood": "bois",
    "stone": "pierre",
    "canvas": "toile",
    "paper": "papier",
    "parchment": "parchemin",
    # compound expressions (checked before single words)
    "oil on canvas": "huile sur toile",
    "oil painting": "huile sur toile",
    "pen and ink": "plume et encre",
    # descriptors
    "antique": "ancien",
    "century": "siècle",
    "signed": "signé",
    "attributed": "attribué",
    "school": "école",
    "style": "style",
    "period": "époque",
    "rare": "rare",
    "original": "original",
    # auction / provenance
    "auction": "vente",
    "estate": "succession",
    "collection": "collection",
    "provenance": "provenance",
    "lot": "lot",
    "catalog": "catalogue",
    "catalogue": "catalogue",
}

# Pre-sorted by descending length so multi-word expressions are matched first.
_EN_PHRASES_BY_LENGTH: list[tuple[str, str]] = sorted(
    EN_FR_ART_TERMS.items(), key=lambda kv: -len(kv[0])
)


def _translate_query_terms(words: list[str]) -> list[str]:
    """Translate a list of English words/phrases into French art terms.

    Returns translated terms for words found in the dictionary, and drops
    common English stop-words that have no useful French equivalent.
    Proper nouns (capitalised words) are kept as-is since names transcend
    language boundaries.
    """
    # Join words to enable multi-word phrase matching
    text = " ".join(w.lower() for w in words)
    translated: list[str] = []
    consumed: set[int] = set()  # character positions already matched

    # First pass: match multi-word phrases
    for en, fr in _EN_PHRASES_BY_LENGTH:
        if " " not in en:
            continue
        idx = text.find(en)
        while idx != -1:
            positions = set(range(idx, idx + len(en)))
            if not positions & consumed:
                translated.append(fr)
                consumed |= positions
            idx = text.find(en, idx + 1)

    # Second pass: translate remaining individual words
    en_stop = {"a", "an", "the", "of", "and", "or", "in", "on", "by", "with", "for", "from", "to"}
    for word in words:
        low = word.lower()
        # Skip stop-words
        if low in en_stop:
            continue
        # Skip words whose positions were already consumed by phrase matching
        word_start = text.find(low)
        if word_start != -1 and set(range(word_start, word_start + len(low))) & consumed:
            continue
        # Translate if possible
        if low in EN_FR_ART_TERMS:
            translated.append(EN_FR_ART_TERMS[low])
        elif word[0].isupper() and len(word) > 2:
            # Proper noun — keep as-is (person/place names)
            translated.append(word)
        elif len(word) > 4:
            # Unknown long word — keep it, might be a proper noun or cognate
            translated.append(word)

    return translated


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def search_gallica(
    client: httpx.AsyncClient,
    analysis: LotAnalysis,
    *,
    min_score: float = 0.5,
) -> list[ArchiveMatch]:
    """Search Gallica for matches using lot title and person entities.

    For English titles the query terms are translated to French and the
    search is broadened to ``dc.subject`` in addition to ``dc.title``.
    """
    matches: list[ArchiveMatch] = []
    title = analysis.lot.title
    lang = _detect_language(title)

    if lang == "fr":
        # ---- French title: current behaviour unchanged ----
        title_words = [w for w in title.split() if len(w) > 4]
        if title_words:
            query = f'dc.title any "{" ".join(title_words[:5])}"'
            results = await _sru_search(client, query)
            for r in results:
                score = _calc_score(title, r)
                if score >= min_score:
                    matches.append(_to_match(r, score, query))
    else:
        # ---- English title: translate and broaden search ----
        raw_words = [w for w in title.split() if len(w) > 3]
        fr_terms = _translate_query_terms(raw_words)

        if fr_terms:
            # Strategy 1: dc.title with translated terms
            query_title = f'dc.title any "{" ".join(fr_terms[:6])}"'
            results = await _sru_search(client, query_title)
            for r in results:
                score = _calc_score(title, r)
                if score >= min_score:
                    matches.append(_to_match(r, score, query_title))

            # Strategy 2: dc.subject with translated terms (broader)
            query_subject = f'dc.subject any "{" ".join(fr_terms[:6])}"'
            results = await _sru_search(client, query_subject)
            for r in results:
                if any(m.ark_id == r.get("ark_id") for m in matches):
                    continue
                score = _calc_score(title, r)
                if score >= min_score:
                    matches.append(_to_match(r, score, query_subject))

        # Strategy 3: proper nouns as-is in dc.title (names are universal)
        proper_nouns = [w for w in title.split() if w[0].isupper() and len(w) > 2]
        # Exclude words that are just capitalised English dictionary words
        en_common = {
            "The", "And", "Oil", "Canvas", "Portrait", "Landscape",
            "Still", "Life", "After", "From", "With", "Signed",
        }
        proper_nouns = [w for w in proper_nouns if w not in en_common]
        if proper_nouns:
            query_names = f'dc.title any "{" ".join(proper_nouns[:4])}"'
            results = await _sru_search(client, query_names)
            for r in results:
                if any(m.ark_id == r.get("ark_id") for m in matches):
                    continue
                score = _calc_score(title, r)
                if score >= min_score:
                    matches.append(_to_match(r, score, query_names))

    # ---- Person entity searches (language-independent) ----
    persons = [e.text for e in analysis.entities if e.type.value == "PERSON"]
    for person in persons[:3]:
        query = f'dc.creator any "{person}"'
        results = await _sru_search(client, query)
        for r in results:
            if any(m.ark_id == r.get("ark_id") for m in matches):
                continue
            score = _calc_score(title, r, person)
            if score >= min_score:
                matches.append(_to_match(r, score, query))

    return matches


async def _sru_search(client: httpx.AsyncClient, query: str) -> list[dict]:
    """Execute SRU query against Gallica."""
    try:
        r = await client.get(GALLICA_SRU, params={
            "operation": "searchRetrieve",
            "version": "1.2",
            "query": query,
            "maximumRecords": "5",
            "recordSchema": "info:srw/schema/1/dcxml-v1.1",
        })
        r.raise_for_status()
        return _extract_gallica_matches(r.text)
    except Exception as e:
        logger.debug(f"Gallica SRU error: {e}")
        return []


def _extract_gallica_matches(xml_text: str) -> list[dict]:
    """Parse SRU XML response into a list of record dicts."""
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


def _calc_score(lot_title: str, record: dict, creator: str = "") -> float:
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


def _to_match(record: dict, score: float, query: str) -> ArchiveMatch:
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
