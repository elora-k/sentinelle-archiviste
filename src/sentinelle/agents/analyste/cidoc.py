"""CIDOC-CRM relationship inference from extracted entities.

Uses proximity, sentence co-occurrence, syntactic dependency paths,
and contextual keyword validation to reduce false positives.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Optional

from sentinelle.core.models import (
    AuctionLot, CIDOCTriple, EntityType, NamedEntity,
)

if TYPE_CHECKING:
    import spacy.tokens

logger = logging.getLogger(__name__)

# Minimum confidence to keep a triple (raised from 0.3 to reduce FPs)
_MIN_CONFIDENCE = 0.45

# CIDOC-CRM relationship patterns: (type1, type2) → predicate
RELATIONSHIP_PATTERNS = {
    (EntityType.PERSON, EntityType.PLACE): "P74_has_current_or_former_residence",
    (EntityType.PERSON, EntityType.ARTIFACT): "P108i_was_produced_by",
    (EntityType.PERSON, EntityType.DATE): "P4_has_time-span",
    (EntityType.EVENT, EntityType.PLACE): "P7_took_place_at",
    (EntityType.EVENT, EntityType.PERSON): "P11_had_participant",
    (EntityType.ARTIFACT, EntityType.PLACE): "P53_has_former_or_current_location",
    (EntityType.ARTIFACT, EntityType.PERSON): "P51_has_former_or_current_owner",
}

# ---------------------------------------------------------------------------
# Layer 3 — contextual keyword sets per predicate
# ---------------------------------------------------------------------------
_CONTEXT_KEYWORDS: dict[str, list[str]] = {
    "P108i_was_produced_by": [
        "par", "de", "attribué", "signé", "peint", "sculpté",
        "oeuvre", "œuvre", "travail", "réalisé", "exécuté",
    ],
    "P74_has_current_or_former_residence": [
        "né à", "résidant", "originaire", "de", "à",
    ],
    "P7_took_place_at": ["à", "en", "lieu"],
    "P51_has_former_or_current_owner": [
        "collection", "provenance", "succession", "appartenu",
        "ancienne", "propriété",
    ],
}

# Pre-compiled patterns (word-boundary aware) for each predicate
_CONTEXT_PATTERNS: dict[str, re.Pattern[str]] = {
    pred: re.compile(
        r"(?:" + "|".join(re.escape(kw) for kw in kws) + r")",
        re.IGNORECASE,
    )
    for pred, kws in _CONTEXT_KEYWORDS.items()
}

# Sentence-splitting regex for fallback when no spaCy Doc is available
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _entities_in_same_sentence_spacy(
    e1: NamedEntity, e2: NamedEntity, doc: spacy.tokens.Doc,
) -> bool:
    """Return True when both entity spans fall within the same spaCy sentence."""
    for sent in doc.sents:
        s, e = sent.start_char, sent.end_char
        e1_inside = s <= e1.start_char < e and s <= (e1.end_char - 1) < e
        e2_inside = s <= e2.start_char < e and s <= (e2.end_char - 1) < e
        if e1_inside and e2_inside:
            return True
        # Early exit: if e1 is in this sentence but e2 is not, and e2 starts
        # after the sentence, they cannot share a later sentence either.
        if e1_inside and e2.start_char >= e:
            return False
    return False


def _entities_in_same_sentence_fallback(
    e1: NamedEntity, e2: NamedEntity, text: str,
) -> bool:
    """Heuristic same-sentence check using '. ' splitting."""
    offset = 0
    for chunk in _SENTENCE_SPLIT_RE.split(text):
        end = offset + len(chunk)
        e1_in = offset <= e1.start_char < end
        e2_in = offset <= e2.start_char < end
        if e1_in and e2_in:
            return True
        if e1_in and e2.start_char >= end:
            return False
        offset = end + 1  # +1 for the split whitespace
    return False


def _syntactic_link_score(
    e1: NamedEntity, e2: NamedEntity, doc: spacy.tokens.Doc,
) -> float:
    """Score [0..1] based on syntactic dependency proximity.

    Returns:
        1.0 — one entity is a direct ancestor of the other
        0.8 — they share a common head within 2 hops
        0.5 — they share a common head within 4 hops
        0.0 — no syntactic link found
    """
    # Find the representative tokens for each entity span
    tok1 = _find_token_for_entity(e1, doc)
    tok2 = _find_token_for_entity(e2, doc)
    if tok1 is None or tok2 is None:
        return 0.0

    # Direct ancestor check
    if _is_ancestor(tok1, tok2, max_depth=5):
        return 1.0
    if _is_ancestor(tok2, tok1, max_depth=5):
        return 1.0

    # Common head within N hops
    heads1 = _ancestor_set(tok1, max_depth=4)
    heads2 = _ancestor_set(tok2, max_depth=4)
    common = heads1 & heads2
    if not common:
        return 0.0

    # Score by the closest shared ancestor
    for depth in range(1, 3):
        h1 = _ancestor_set(tok1, max_depth=depth)
        h2 = _ancestor_set(tok2, max_depth=depth)
        if h1 & h2:
            return 0.8
    return 0.5


def _find_token_for_entity(
    entity: NamedEntity, doc: spacy.tokens.Doc,
) -> Optional[spacy.tokens.Token]:
    """Return the syntactic head token of the span covering *entity*."""
    span = doc.char_span(entity.start_char, entity.end_char, alignment_mode="expand")
    if span is None:
        # Fallback: find the token closest to start_char
        for tok in doc:
            if tok.idx <= entity.start_char < tok.idx + len(tok.text):
                return tok
        return None
    return span.root


def _is_ancestor(
    candidate: spacy.tokens.Token,
    descendant: spacy.tokens.Token,
    max_depth: int = 5,
) -> bool:
    current = descendant
    for _ in range(max_depth):
        if current.head == current:
            break
        current = current.head
        if current == candidate:
            return True
    return False


def _ancestor_set(
    token: spacy.tokens.Token, max_depth: int = 4,
) -> set[spacy.tokens.Token]:
    result: set[spacy.tokens.Token] = {token}
    current = token
    for _ in range(max_depth):
        if current.head == current:
            break
        current = current.head
        result.add(current)
    return result


def _context_window(
    e1: NamedEntity, e2: NamedEntity, text: str, margin: int = 30,
) -> str:
    """Return the text between (and slightly around) two entity spans."""
    lo = max(0, min(e1.start_char, e2.start_char) - margin)
    hi = min(len(text), max(e1.end_char, e2.end_char) + margin)
    return text[lo:hi]


# ---------------------------------------------------------------------------
# Main inference
# ---------------------------------------------------------------------------

def infer_relationships(
    entities: list[NamedEntity],
    text: str,
    max_distance: int = 200,
    doc: Optional[spacy.tokens.Doc] = None,
) -> list[CIDOCTriple]:
    """Infer CIDOC-CRM relationships between entity pairs.

    Applies four validation layers:
      1. Proximity (character distance)
      2. Sentence co-occurrence — heavy penalty for cross-sentence pairs
      3. Syntactic dependency — boost/penalize based on parse tree
      4. Contextual keywords — predicate-specific lexical cues
    """
    triples: list[CIDOCTriple] = []
    seen_triples: set[tuple[str, str, str]] = set()

    for i, e1 in enumerate(entities):
        for e2 in entities[i + 1:]:
            distance = abs(e1.start_char - e2.start_char)
            if distance > max_distance:
                continue

            # Resolve subject / object ordering and predicate
            subj, obj = e1, e2
            pair = (subj.type, obj.type)
            predicate = RELATIONSHIP_PATTERNS.get(pair)
            if not predicate:
                pair = (e2.type, e1.type)
                predicate = RELATIONSHIP_PATTERNS.get(pair)
                if predicate:
                    subj, obj = e2, e1

            if not predicate:
                continue

            # --- Layer 1: proximity-based base confidence ---
            confidence = max(0.1, 1.0 - (distance / max_distance))

            # --- Layer 2: sentence boundary check ---
            if doc is not None:
                same_sent = _entities_in_same_sentence_spacy(e1, e2, doc)
            else:
                same_sent = _entities_in_same_sentence_fallback(e1, e2, text)

            if not same_sent:
                confidence *= 0.3  # heavy cross-sentence penalty

            # --- Layer 3: syntactic dependency validation ---
            if doc is not None:
                syn_score = _syntactic_link_score(e1, e2, doc)
                if syn_score >= 0.8:
                    confidence *= 1.25  # boost for strong syntactic link
                elif syn_score >= 0.5:
                    confidence *= 1.0   # neutral
                else:
                    confidence *= 0.6   # penalize disconnected entities

            # --- Layer 4: contextual keyword validation ---
            ctx_pattern = _CONTEXT_PATTERNS.get(predicate)
            if ctx_pattern is not None:
                window = _context_window(e1, e2, text)
                if ctx_pattern.search(window):
                    confidence *= 1.15  # mild keyword boost
                else:
                    confidence *= 0.7   # penalize missing cues

            # Clamp to [0, 1]
            confidence = min(1.0, max(0.0, confidence))

            if confidence < _MIN_CONFIDENCE:
                continue

            triple_key = (subj.text, predicate, obj.text)
            if triple_key in seen_triples:
                continue
            seen_triples.add(triple_key)

            triples.append(CIDOCTriple(
                subject=subj.text,
                subject_class=subj.cidoc_class.value,
                predicate=predicate,
                object=obj.text,
                object_class=obj.cidoc_class.value,
                confidence=round(confidence, 2),
            ))

    return triples


def infer_transfer_of_custody(
    lot: AuctionLot, entities: list[NamedEntity]
) -> list[CIDOCTriple]:
    """Add E10_Transfer_of_Custody triple for the auction sale event."""
    triples: list[CIDOCTriple] = []

    sale_label = f"Vente {lot.source_site} {lot.auction_date or ''}".strip()

    triples.append(CIDOCTriple(
        subject=sale_label,
        subject_class="E10_Transfer_of_Custody",
        predicate="P30_transferred_custody_of",
        object=lot.title[:80],
        object_class="E22_Human-Made_Object",
        confidence=0.9,
    ))

    if lot.location:
        triples.append(CIDOCTriple(
            subject=sale_label,
            subject_class="E10_Transfer_of_Custody",
            predicate="P7_took_place_at",
            object=lot.location,
            object_class="E53_Place",
            confidence=0.85,
        ))

    house = lot.source_site.replace("_", " ").title()
    if house:
        triples.append(CIDOCTriple(
            subject=sale_label,
            subject_class="E10_Transfer_of_Custody",
            predicate="P14_carried_out_by",
            object=house,
            object_class="E74_Group",
            confidence=0.9,
        ))

    return triples
