"""NER extraction using spaCy — entity extraction, merging, reclassification."""

import logging
import re
import sys
from typing import Optional

import spacy

from sentinelle.agents.analyste.noise import is_noise_entity
from sentinelle.core.models import (
    AuctionLot, CIDOCClass, ENTITY_TO_CIDOC, EntityType, NamedEntity,
)

logger = logging.getLogger(__name__)

FRENCH_MARKERS = {"de", "du", "des", "le", "la", "les", "un", "une", "en", "et", "sur", "avec", "pour", "dans"}

# spaCy label → our EntityType
SPACY_LABEL_MAP = {
    "PER": EntityType.PERSON,
    "LOC": EntityType.PLACE,
    "GPE": EntityType.PLACE,
    "ORG": EntityType.ORG,
    "MISC": EntityType.ARTIFACT,
    "EVENT": EntityType.EVENT,
}

ROMAN_NUMERAL_RE = re.compile(r'\b(I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XII|XVI?I{0,3})\b')
PARTICLE_RE = re.compile(r"\b(d'|de |von |van |le |la |du |des )\b", re.IGNORECASE)
COLLECTION_RE = re.compile(r'\bcollection\s+', re.IGNORECASE)

STYLE_PREFIXES = {
    "époque", "style", "goût", "manière", "école", "atelier", "période", "règne",
}

MONTH_NAMES = {
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
}

# Provenance extraction patterns
_PROVENANCE_RE = re.compile(
    r"[Pp]rovenance\s*[:\-]\s*([A-ZÀ-Ü][^.;]+?)(?:\.|;|\n|$)"
)
_SUCCESSION_RE = re.compile(
    r"(?:succession|descendance)\s+(?:de\s+)?(?:la\s+famil+e\s+)?([A-ZÀ-Ü][\wÀ-ÿ\-' ]{2,40}?)(?:\s*[,.]|$)",
    re.IGNORECASE,
)
_COLLECTION_PROV_RE = re.compile(
    r"(?:ancienne\s+)?collection\s+([A-ZÀ-Ü][\wÀ-ÿ\-' ]{2,30}?)(?:\s*[,.]|\s+(?:vendue|dispersée|de (?:M\.|M\s|monsieur))|$)",
    re.IGNORECASE,
)


class NEREngine:
    """spaCy-based NER extraction for auction lot text."""

    def __init__(self, model_name: str = "fr_core_news_sm"):
        self.model_name = model_name
        self.nlp: Optional[spacy.language.Language] = None

    def load(self) -> None:
        """Load spaCy model (auto-downloads if missing)."""
        if self.nlp is not None:
            return
        try:
            self.nlp = spacy.load(self.model_name)
            logger.info("spaCy model loaded: %s", self.model_name)
        except OSError:
            import subprocess
            logger.info("Downloading %s...", self.model_name)
            subprocess.check_call([sys.executable, "-m", "spacy", "download", self.model_name])
            self.nlp = spacy.load(self.model_name)

    def extract_entities(self, text: str) -> list[NamedEntity]:
        """Extract entities using spaCy."""
        entities, _ = self.extract_entities_with_doc(text)
        return entities

    def extract_entities_with_doc(
        self, text: str,
    ) -> tuple[list[NamedEntity], "spacy.tokens.Doc"]:
        """Extract entities and return the spaCy Doc for downstream use.

        Returns:
            (entities, doc) — the entity list and the parsed Doc object so
            callers (e.g. CIDOC inference) can use sentence boundaries and
            dependency trees.
        """
        self.load()
        doc = self.nlp(text)
        entities: list[NamedEntity] = []
        seen: set[tuple[str, str]] = set()

        for ent in doc.ents:
            if is_noise_entity(ent.text):
                continue

            key = (ent.text.lower(), ent.label_)
            if key in seen:
                continue
            seen.add(key)

            etype = SPACY_LABEL_MAP.get(ent.label_, EntityType.ARTIFACT)
            cidoc = ENTITY_TO_CIDOC.get(etype.value, CIDOCClass.E22_OBJECT)

            word_count = len(ent.text.strip().split())
            if len(ent.text.strip()) < 3:
                confidence = 0.5
            elif word_count > 2:
                confidence = 0.9
            elif word_count == 1:
                confidence = 0.7
            else:
                confidence = 0.85

            entities.append(NamedEntity(
                text=ent.text,
                type=etype,
                cidoc_class=cidoc,
                confidence=confidence,
                start_char=ent.start_char,
                end_char=ent.end_char,
            ))

        return entities, doc

    def merge_adjacent_entities(
        self, entities: list[NamedEntity], text: str
    ) -> list[NamedEntity]:
        """Merge adjacent entities of same type into a single entity."""
        if len(entities) < 2:
            return entities

        sorted_ents = sorted(entities, key=lambda e: e.start_char)
        merged = []
        skip: set[int] = set()

        for i, e1 in enumerate(sorted_ents):
            if i in skip:
                continue

            for j in range(i + 1, min(i + 3, len(sorted_ents))):
                if j in skip:
                    continue
                e2 = sorted_ents[j]

                gap = e2.start_char - e1.end_char
                if gap > 5:
                    break

                same_type = e1.type == e2.type
                both_could_be_person = (
                    e1.type in (EntityType.PERSON, EntityType.ARTIFACT, EntityType.ORG)
                    and e2.type in (EntityType.PERSON, EntityType.ARTIFACT, EntityType.ORG)
                )

                if same_type or both_could_be_person:
                    merged_text = text[e1.start_char:e2.end_char]
                    if len(merged_text) <= 50 and '\n' not in merged_text:
                        e1 = NamedEntity(
                            text=merged_text,
                            type=EntityType.PERSON if both_could_be_person else e1.type,
                            cidoc_class=ENTITY_TO_CIDOC.get("PERSON") if both_could_be_person else e1.cidoc_class,
                            confidence=min(e1.confidence, e2.confidence),
                            start_char=e1.start_char,
                            end_char=e2.end_char,
                        )
                        skip.add(j)

            merged.append(e1)

        return merged

    def reclassify_entities(
        self, entities: list[NamedEntity], source_text: str = ""
    ) -> list[NamedEntity]:
        """Post-process: fix misclassified entities using heuristic rules."""
        for e in entities:
            text = e.text.strip()
            alpha = re.sub(r'[^A-Za-z]', '', text)

            # Style prefix filter
            if source_text and e.start_char is not None and e.start_char > 0:
                lookback_start = max(0, e.start_char - 15)
                preceding = source_text[lookback_start:e.start_char].strip().lower()
                preceding_word = preceding.split()[-1] if preceding.split() else ""
                if preceding_word in STYLE_PREFIXES:
                    e.type = EntityType.DATE
                    e.cidoc_class = ENTITY_TO_CIDOC.get("DATE", e.cidoc_class)
                    e.confidence = min(e.confidence, 0.7)
                    continue

            # Collection pattern
            if source_text and e.start_char is not None:
                if COLLECTION_RE.search(
                    source_text[max(0, e.start_char - 15):e.start_char + len(e.text)]
                ):
                    e.type = EntityType.PERSON
                    e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Known book/artwork titles
            KNOWN_TITLES = {"chevalier des touches", "les misérables", "la langue des calculs"}
            if e.text.lower() in KNOWN_TITLES and e.type == EntityType.PERSON:
                e.type = EntityType.ARTIFACT
                e.cidoc_class = ENTITY_TO_CIDOC.get("ARTIFACT", e.cidoc_class)

            # ALL_CAPS + >4 letters + ARTIFACT → likely PERSON
            if e.type == EntityType.ARTIFACT and alpha.isupper() and len(alpha) > 4:
                e.type = EntityType.PERSON
                e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # "Firstname LASTNAME" pattern
            if e.type == EntityType.ARTIFACT:
                caps_words = [w for w in text.split() if w.isupper() and len(w) > 3]
                if caps_words:
                    e.type = EntityType.PERSON
                    e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Contains name particle + ARTIFACT → PERSON
            if e.type == EntityType.ARTIFACT and PARTICLE_RE.search(text):
                e.type = EntityType.PERSON
                e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Name + Roman numeral → PERSON
            words = text.split()
            if (len(words) >= 2 and ROMAN_NUMERAL_RE.fullmatch(words[-1])
                    and words[0][0].isupper() and e.type != EntityType.PERSON):
                e.type = EntityType.PERSON
                e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Month name → DATE
            first_word = words[0].lower() if words else ""
            if first_word in MONTH_NAMES and e.type != EntityType.DATE:
                e.type = EntityType.DATE
                e.cidoc_class = ENTITY_TO_CIDOC.get("DATE", e.cidoc_class)

            # Title/function keywords → ORG
            TITLE_KW = {"commissaire", "ministre", "préfet", "directeur",
                         "secrétaire", "commissioner", "minister", "inspector"}
            if any(kw in text.lower() for kw in TITLE_KW) and e.type == EntityType.ARTIFACT:
                e.type = EntityType.ORG
                e.cidoc_class = ENTITY_TO_CIDOC.get("ORG", e.cidoc_class)

            # Administrative entity → ORG
            if re.match(r'^(commune|ville|département|arrondissement|mairie)\s+de\s+', text, re.IGNORECASE):
                e.type = EntityType.ORG
                e.cidoc_class = ENTITY_TO_CIDOC.get("ORG", e.cidoc_class)

            # Institutions → ORG
            INSTITUTION_KW = {"monuments historiques", "archives nationales",
                              "archives départementales", "bibliothèque nationale",
                              "musée", "académie"}
            if any(kw in text.lower() for kw in INSTITUTION_KW) and e.type == EntityType.PLACE:
                e.type = EntityType.ORG
                e.cidoc_class = ENTITY_TO_CIDOC.get("ORG", e.cidoc_class)

            # Artifact keywords override particle-based PERSON reclassification
            ARTIFACT_KW = {"tapisserie", "faïence", "porcelaine", "broderie",
                           "manuscrit", "gravure", "estampe", "enluminure"}
            if any(kw in text.lower() for kw in ARTIFACT_KW):
                e.type = EntityType.ARTIFACT
                e.cidoc_class = ENTITY_TO_CIDOC.get("ARTIFACT", e.cidoc_class)

            # Event patterns
            if re.match(r'^(campagne|siège|bataille|expédition|guerre)\s+', text, re.IGNORECASE):
                e.type = EntityType.EVENT
                e.cidoc_class = ENTITY_TO_CIDOC.get("EVENT", e.cidoc_class)

            # PLACE single word, no geographic context → lower confidence
            if (e.type == EntityType.PLACE and not any(
                geo in text.lower() for geo in ["rue ", "boulevard", "avenue", "mont", "lac", "mer ", "île"]
            ) and len(text.split()) == 1 and text[0].isupper() and len(text) > 3):
                e.confidence = min(e.confidence, 0.6)

        return entities

    def extract_provenance_entities(
        self, entities: list[NamedEntity], text: str
    ) -> list[NamedEntity]:
        """Extract provenance references via regex (not caught by spaCy)."""
        existing = {e.text.lower() for e in entities}
        new_entities: list[NamedEntity] = []

        patterns = [
            (_PROVENANCE_RE, EntityType.PERSON),
            (_SUCCESSION_RE, EntityType.PERSON),
            (_COLLECTION_PROV_RE, EntityType.PERSON),
        ]

        for pat, etype in patterns:
            for m in pat.finditer(text):
                raw = m.group(1).strip().rstrip("., ")
                if not raw or len(raw) < 3 or len(raw) > 60:
                    continue
                if raw.lower() in existing or is_noise_entity(raw):
                    continue
                cidoc = ENTITY_TO_CIDOC.get(etype.value, CIDOCClass.E21_PERSON)
                new_entities.append(NamedEntity(
                    text=raw,
                    type=etype,
                    cidoc_class=cidoc,
                    confidence=0.75,
                    start_char=m.start(1),
                    end_char=m.end(1),
                ))
                existing.add(raw.lower())

        return entities + new_entities

    def detect_language(self, text: str) -> str:
        """Simple language detection heuristic."""
        words = set(text.lower().split()[:30])
        french_count = len(words & FRENCH_MARKERS)
        return "fr" if french_count >= 3 else "en"
