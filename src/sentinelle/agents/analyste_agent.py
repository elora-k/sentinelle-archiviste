"""Agent Analyste — NER extraction + CIDOC-CRM mapping + LLM verification."""

import json
import logging
import re
import sys
from typing import Optional

import spacy

from sentinelle.core.llm import LocalLLM
from sentinelle.core.models import (
    AuctionLot, CIDOCClass, CIDOCTriple, ENTITY_TO_CIDOC,
    EntityType, LotAnalysis, NamedEntity,
)

logger = logging.getLogger(__name__)

FRENCH_MARKERS = {"de", "du", "des", "le", "la", "les", "un", "une", "en", "et", "sur", "avec", "pour", "dans"}

ENGLISH_NOISE_PATTERNS = {
    "stained", "velvet", "upholstery", "basane", "brass", "leather",
    "gilt", "carved", "painted", "woven", "embroidered", "lacquered",
    "mahogany", "walnut", "beech", "oak", "rosewood", "ebony",
    "silk", "linen", "cotton", "wool", "canvas", "copper",
    "oblong", "octagonal", "rectangular", "circular",
    "undated", "unsigned", "attributed", "containing",
}

ROMAN_NUMERAL_RE = re.compile(r'\b(I{1,3}|IV|VI{0,3}|IX|X{1,3}|XI{1,3}|XII|XVI?I{0,3})\b')
PARTICLE_RE = re.compile(r"\b(d'|de |von |van |le |la |du |des )\b", re.IGNORECASE)

# Stylistic prefixes: "époque Louis XVI" → Louis XVI is NOT a person here
STYLE_PREFIXES = {
    "époque", "style", "goût", "manière", "école", "atelier", "période", "règne",
}

# Regex for "collection [NAME]" pattern
COLLECTION_RE = re.compile(r'\bcollection\s+', re.IGNORECASE)

MONTH_NAMES = {
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
}

# spaCy label → our EntityType
SPACY_LABEL_MAP = {
    "PER": EntityType.PERSON,
    "LOC": EntityType.PLACE,
    "GPE": EntityType.PLACE,
    "ORG": EntityType.ORG,
    "MISC": EntityType.ARTIFACT,
    "EVENT": EntityType.EVENT,
}

# Words that spaCy misclassifies as named entities in auction contexts
NOISE_WORDS = {
    # French common nouns misclassified
    "huile", "cadran", "amour", "provenance", "garniture", "estampille",
    "chapiteau", "hauteur", "manques", "plan", "circa", "socle", "vue",
    "dimensions", "restaurations", "format", "encadré", "épreuve",
    "mouvement", "décor", "lettre", "pages", "carton", "collection",
    "paire", "paysage", "tableau", "pendule", "sculpture", "buste",
    "toile", "bronze", "marbre", "pierre", "bois", "papier",
    "estimation", "lot", "vente", "enchère", "adjugé",
    # Furniture / decorative objects (all-caps in Drouot titles)
    "suite", "fauteuil", "fauteuils", "chaise", "chaises", "table", "bureau",
    "buffet", "armoire", "commode", "secrétaire", "console", "guéridon",
    "canapé", "divan", "ottomane", "tabouret", "bergère",
    # English common words (Drouot translates to English)
    "pair", "set", "french", "english", "russian", "undated",
    "oblong", "autograph", "manuscript",
    # Generic labels
    "november", "circa", "lix", "roy", "desseins", "registre",
    # Period/style names (not persons)
    "empire", "restauration", "renaissance", "baroque", "rococo",
    "art nouveau", "art déco", "néoclassique",
    # Painting/genre descriptions
    "paysage animé", "paysage anime", "nature morte",
    # Dimension patterns
    "l:", "h:", "l :", "h :",
    # Auction catalog abbreviations
    "l.a.s.", "p.a.s.", "l.a.", "p.a.", "l.s.", "p.s.",
}

# Multi-word furniture/object patterns that get ALL-CAPS in lot titles
_FURNITURE_RE = re.compile(
    r"^(suite\s+de|paire\s+de|ensemble\s+de|lot\s+de|set\s+of|pair\s+of)",
    re.IGNORECASE,
)


def _is_noise_entity(text: str) -> bool:
    """Check if entity text is noise (common words, too generic, fragments)."""
    t = text.lower().strip()
    # Direct match
    if t in NOISE_WORDS:
        return True
    # Too short (single chars, initials)
    if len(t) <= 2:
        return True
    # Starts with punctuation or brackets
    if t[0] in "[(.,;:!?])-":
        return True
    # All caps single word under 4 chars (abbreviations like LIX, DC)
    if text.isupper() and len(text) < 5 and " " not in text:
        return True
    # All-caps furniture/object phrases ("SUITE DE SIX FAUTEUILS", "SIX FAUTEUILS")
    if _FURNITURE_RE.match(t):
        return True
    if text.isupper() and any(w in NOISE_WORDS for w in t.split()):
        return True
    # Contains ]. or ): or orphaned ) (parsing artifacts)
    if "]." in t or ")." in t or "]. " in t:
        return True
    # Entity spanning a sentence break ("MATHILDE. Mathilde" — two sentences merged)
    if re.search(r'\.\s+[A-ZÀ-Ü]', text):
        return True
    # Orphaned closing parenthesis inside entity (e.g. "Panteléimon) Térentievitch")
    if ")" in t and "(" not in t:
        return True
    # Very long (> 60 chars) — probably a sentence fragment, not an entity
    if len(t) > 60:
        return True
    # Century references: XVIIIe, XIIe, XIXe, etc.
    if re.match(r'^x[ivlcdm]+e?$', t, re.IGNORECASE):
        return True
    # Dimension patterns: "42 cm", "L: 42", "65 x 81"
    if re.match(r'^[\d\s,.:xlLhH]+\s*(cm|mm|m)?\s*$', t):
        return True
    # Single common first name without surname (fragment of a split entity)
    COMMON_FIRST_NAMES = {"victor", "jules", "claude", "jean", "pierre", "louis",
                          "charles", "marie", "jacques", "françois", "henri", "paul"}
    if t in COMMON_FIRST_NAMES and " " not in text.strip():
        return True
    # Words that are English material/shape/technique terms
    words = set(t.split())
    if words & ENGLISH_NOISE_PATTERNS:
        return True
    # Nationalities/languages
    if t in {"french", "english", "russian", "german", "italian", "spanish",
             "dutch", "flemish", "chinese", "japanese"}:
        return True
    # Auction catalog abbreviations (L.A.S. = Lettre Autographe Signée)
    if re.match(r'^[\d\s]*l\.?a\.?s\.?', t, re.IGNORECASE):
        return True
    if re.match(r'^[\d\s]*p\.?a\.?s\.?', t, re.IGNORECASE):
        return True
    # Starts with function words (sentence fragments)
    for prefix in ("aux ", "pair of ", "set of ", "a ", "an ", "the ", "with "):
        if t.startswith(prefix) and len(t.split()) > 2:
            return True
    # "non X" is always a negation/adjective phrase, not an entity
    if t.startswith("non "):
        return True
    # Starts with a bare particle (de, du, des, le, la) — fragment, not a real entity
    if re.match(r'^(de|du|des|le|la|les)\s+\w', t) and len(t.split()) <= 3:
        return True
    # French adjective nationalities (often misclassified as PERSON)
    FRENCH_ADJ_NAT = {
        "normande", "normand", "bretonne", "breton", "lorrain", "lorraine",
        "alsacien", "alsacienne", "bourguignon", "bourguignonne", "provençal",
        "provençale", "gascon", "gasconne", "picard", "picarde",
        "française", "français", "anglaise", "anglais",
    }
    if t in FRENCH_ADJ_NAT:
        return True
    return False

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


class Analyste:
    """Extract and classify entities from auction lot descriptions."""

    def __init__(self, config: dict, llm: Optional[LocalLLM] = None):
        self.config = config.get("ner", {})
        self.llm = llm
        self.nlp = None
        self.model_name = self.config.get("spacy_model", "fr_core_news_sm")

    def load_models(self):
        """Load spaCy model."""
        if self.nlp is not None:
            return

        try:
            self.nlp = spacy.load(self.model_name)
            logger.info(f"spaCy model loaded: {self.model_name}")
        except OSError:
            import subprocess
            logger.info(f"Downloading {self.model_name}...")
            subprocess.check_call([sys.executable, "-m", "spacy", "download", self.model_name])
            self.nlp = spacy.load(self.model_name)

    def analyze(self, lot: AuctionLot) -> LotAnalysis:
        """Analyze a single auction lot: extract entities, map CIDOC-CRM, infer relations."""
        self.load_models()

        text = f"{lot.title}. {lot.description}"

        # Step 1: spaCy NER
        entities = self._extract_entities(text)

        # Merge fragmented names (e.g. "Charles COCHON de" + "LAPPARENT")
        entities = self._merge_adjacent_entities(entities, text)

        # Post-process: fix misclassifications
        entities = self._reclassify_entities(entities, source_text=text)

        # Step 1b: Extract provenance entities via regex
        entities = self._extract_provenance_entities(entities, text)

        # Step 2: LLM verification (if available)
        if self.llm and self.llm.available:
            entities = self._verify_with_llm(entities, text)

        # Step 3: Infer CIDOC-CRM relationships
        triples = self._infer_relationships(entities, text)

        # Step 3b: Add E10_Transfer_of_Custody triple for the sale itself
        triples.extend(self._infer_transfer_of_custody(lot, entities))

        # Step 4: LLM validation of relations (if available)
        if self.llm and self.llm.available and triples:
            triples = self._validate_relations_with_llm(triples, text)

        logger.info(
            f"Analyzed {lot.lot_id}: {len(entities)} entities, {len(triples)} relations"
        )

        return LotAnalysis(lot=lot, entities=entities, triples=triples)

    def analyze_batch(self, lots: list[AuctionLot]) -> list[LotAnalysis]:
        """Analyze multiple lots."""
        return [self.analyze(lot) for lot in lots]

    def _extract_entities(self, text: str) -> list[NamedEntity]:
        """Extract entities using spaCy."""
        doc = self.nlp(text)
        entities = []
        seen = set()

        for ent in doc.ents:
            # Filter noise
            if _is_noise_entity(ent.text):
                continue

            # Deduplicate
            key = (ent.text.lower(), ent.label_)
            if key in seen:
                continue
            seen.add(key)

            etype = SPACY_LABEL_MAP.get(ent.label_, EntityType.ARTIFACT)
            cidoc = ENTITY_TO_CIDOC.get(etype.value, CIDOCClass.E22_OBJECT)

            # Variable confidence based on entity length and word count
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

        return entities

    def _merge_adjacent_entities(self, entities: list[NamedEntity], text: str) -> list[NamedEntity]:
        """Merge adjacent entities of same type into a single entity.

        Fixes: 'Charles COCHON de' + 'LAPPARENT' → 'Charles COCHON de LAPPARENT'
        """
        if len(entities) < 2:
            return entities

        # Sort by position
        sorted_ents = sorted(entities, key=lambda e: e.start_char)
        merged = []
        skip = set()

        for i, e1 in enumerate(sorted_ents):
            if i in skip:
                continue

            # Look for adjacent entity to merge with
            for j in range(i + 1, min(i + 3, len(sorted_ents))):
                if j in skip:
                    continue
                e2 = sorted_ents[j]

                # Check adjacency: gap between end of e1 and start of e2
                gap = e2.start_char - e1.end_char
                if gap > 5:
                    break  # Too far apart

                # Check same type or both could be PERSON
                same_type = e1.type == e2.type
                both_could_be_person = (
                    e1.type in (EntityType.PERSON, EntityType.ARTIFACT, EntityType.ORG) and
                    e2.type in (EntityType.PERSON, EntityType.ARTIFACT, EntityType.ORG)
                )

                if same_type or both_could_be_person:
                    # Merge: take the text between start of e1 and end of e2
                    merged_text = text[e1.start_char:e2.end_char]

                    # Only merge if result looks like a name (not too long, no weird chars)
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

    def _reclassify_entities(
        self, entities: list[NamedEntity], source_text: str = ""
    ) -> list[NamedEntity]:
        """Post-process: fix misclassified entities using heuristic rules."""
        for e in entities:
            text = e.text.strip()
            alpha = re.sub(r'[^A-Za-z]', '', text)

            # Style prefix filter: "époque Louis XVI" → reclassify as DATE
            if source_text and e.start_char is not None and e.start_char > 0:
                lookback_start = max(0, e.start_char - 15)
                preceding = source_text[lookback_start:e.start_char].strip().lower()
                preceding_word = preceding.split()[-1] if preceding.split() else ""
                if preceding_word in STYLE_PREFIXES:
                    e.type = EntityType.DATE
                    e.cidoc_class = ENTITY_TO_CIDOC.get("DATE", e.cidoc_class)
                    e.confidence = min(e.confidence, 0.7)
                    continue

            # Collection pattern: "collection Barthou" → Barthou is a PERSON
            if source_text and e.start_char is not None:
                if COLLECTION_RE.search(
                    source_text[max(0, e.start_char - 15):e.start_char + len(e.text)]
                ):
                    e.type = EntityType.PERSON
                    e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Known book/artwork titles that spaCy misclassifies as PERSON
            KNOWN_TITLES = {"chevalier des touches", "les misérables", "la langue des calculs"}
            if e.text.lower() in KNOWN_TITLES and e.type == EntityType.PERSON:
                e.type = EntityType.ARTIFACT
                e.cidoc_class = ENTITY_TO_CIDOC.get("ARTIFACT", e.cidoc_class)

            # ALL_CAPS + >4 letters + classified as ARTIFACT → likely PERSON
            if (e.type == EntityType.ARTIFACT and alpha.isupper() and len(alpha) > 4):
                e.type = EntityType.PERSON
                e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # "Firstname LASTNAME" pattern: contains an all-caps word >3 chars → PERSON
            if e.type == EntityType.ARTIFACT:
                caps_words = [w for w in text.split() if w.isupper() and len(w) > 3]
                if caps_words:
                    e.type = EntityType.PERSON
                    e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Contains name particle (d', de, von, van) + classified as ARTIFACT → PERSON
            if e.type == EntityType.ARTIFACT and PARTICLE_RE.search(text):
                e.type = EntityType.PERSON
                e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Name + Roman numeral → PERSON (monarchs: CATHERINE II, Louis XVI)
            words = text.split()
            if (len(words) >= 2 and ROMAN_NUMERAL_RE.fullmatch(words[-1])
                and words[0][0].isupper() and e.type != EntityType.PERSON):
                e.type = EntityType.PERSON
                e.cidoc_class = ENTITY_TO_CIDOC.get("PERSON", e.cidoc_class)

            # Month name + number → DATE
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

            # "Commune de X", "Ville de X", "Département de X" → ORG (administrative entity)
            if re.match(r'^(commune|ville|département|arrondissement|mairie)\s+de\s+', text, re.IGNORECASE):
                e.type = EntityType.ORG
                e.cidoc_class = ENTITY_TO_CIDOC.get("ORG", e.cidoc_class)

            # "Monuments Historiques" → ORG
            INSTITUTION_KW = {"monuments historiques", "archives nationales",
                              "archives départementales", "bibliothèque nationale",
                              "musée", "académie"}
            if any(kw in text.lower() for kw in INSTITUTION_KW) and e.type == EntityType.PLACE:
                e.type = EntityType.ORG
                e.cidoc_class = ENTITY_TO_CIDOC.get("ORG", e.cidoc_class)

            # "tapisserie d'Aubusson" contains particle but is an ARTIFACT, not PERSON
            ARTIFACT_KW = {"tapisserie", "faïence", "porcelaine", "broderie",
                           "manuscrit", "gravure", "estampe", "enluminure"}
            if any(kw in text.lower() for kw in ARTIFACT_KW):
                e.type = EntityType.ARTIFACT
                e.cidoc_class = ENTITY_TO_CIDOC.get("ARTIFACT", e.cidoc_class)

            # "Campagne de X", "Siège de X", "Bataille de X" → EVENT
            if re.match(r'^(campagne|siège|bataille|expédition|guerre)\s+', text, re.IGNORECASE):
                e.type = EntityType.EVENT
                e.cidoc_class = ENTITY_TO_CIDOC.get("EVENT", e.cidoc_class)

            # PLACE classified as PERSON if it's a single word starting lowercase (spaCy error on Cyrillic/Slavic names)
            # Names like "Dufart" classified as PLACE → reclassify if no geographic context
            if (e.type == EntityType.PLACE and not any(
                geo in text.lower() for geo in ["rue ", "boulevard", "avenue", "mont", "lac", "mer ", "île"]
            ) and len(text.split()) == 1 and text[0].isupper() and len(text) > 3):
                # Could be a proper name misclassified — keep as PLACE but lower confidence
                e.confidence = min(e.confidence, 0.6)

        return entities

    def _extract_provenance_entities(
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
                if raw.lower() in existing or _is_noise_entity(raw):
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

    def _infer_transfer_of_custody(
        self, lot: AuctionLot, entities: list[NamedEntity]
    ) -> list[CIDOCTriple]:
        """Add E10_Transfer_of_Custody triple for the auction sale event."""
        triples = []

        # The sale itself: lot → E10_Transfer_of_Custody
        sale_label = f"Vente {lot.source_site} {lot.auction_date or ''}".strip()

        # P30_transferred_custody_of: sale → lot title
        triples.append(CIDOCTriple(
            subject=sale_label,
            subject_class="E10_Transfer_of_Custody",
            predicate="P30_transferred_custody_of",
            object=lot.title[:80],
            object_class="E22_Human-Made_Object",
            confidence=0.9,
        ))

        # P7_took_place_at: sale → location (if known)
        if lot.location:
            triples.append(CIDOCTriple(
                subject=sale_label,
                subject_class="E10_Transfer_of_Custody",
                predicate="P7_took_place_at",
                object=lot.location,
                object_class="E53_Place",
                confidence=0.85,
            ))

        # P14_carried_out_by: sale → auction house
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

    def _detect_language(self, text: str) -> str:
        """Simple language detection heuristic."""
        words = set(text.lower().split()[:30])
        french_count = len(words & FRENCH_MARKERS)
        return "fr" if french_count >= 3 else "en"

    def _verify_with_llm(self, entities: list[NamedEntity], text: str) -> list[NamedEntity]:
        """Use LLM to verify ALL entities in one batch call (fast)."""
        if not entities:
            return entities

        # Build a single prompt with all entities
        entity_list = "\n".join(
            f"  {i+1}. \"{e.text}\" -> {e.type.value}"
            for i, e in enumerate(entities)
        )

        messages = [
            {"role": "system", "content": "Tu es un expert en patrimoine culturel et archivistique."},
            {"role": "user", "content": f"""Voici des entites extraites automatiquement d'une description de lot d'encheres.
Certaines sont correctes, d'autres sont du bruit (mots communs, fragments).

Texte source (extrait): "{text[:500]}"

Entites detectees:
{entity_list}

Pour chaque entite, reponds UNIQUEMENT avec un JSON array. Chaque element:
{{"id": numero, "keep": true/false, "type": "PERSON|PLACE|ORG|ARTIFACT|EVENT|DATE", "confidence": 0.0-1.0}}

Supprime les faux positifs (mots communs, fragments de phrase, articles).
Corrige le type si necessaire (ex: un nom de ville classe comme PERSON -> PLACE)."""},
        ]

        response = self.llm.chat(messages, max_tokens=300)

        if not response:
            # LLM failed, return all entities as-is
            return entities

        # Parse response
        try:
            start = response.find("[")
            end = response.rfind("]") + 1
            if start >= 0 and end > start:
                corrections = json.loads(response[start:end])
            else:
                return entities
        except (json.JSONDecodeError, ValueError):
            return entities

        # Apply corrections
        verified = []
        correction_map = {c.get("id", 0): c for c in corrections if isinstance(c, dict)}

        for i, entity in enumerate(entities):
            c = correction_map.get(i + 1)
            if c is None:
                verified.append(entity)  # No LLM opinion, keep
                continue

            if not c.get("keep", True):
                continue  # LLM says drop

            # Apply type correction
            new_type_str = c.get("type", entity.type.value)
            try:
                new_type = EntityType(new_type_str)
                entity.type = new_type
                entity.cidoc_class = ENTITY_TO_CIDOC.get(new_type.value, entity.cidoc_class)
            except ValueError:
                pass

            entity.verified_by_llm = True
            entity.confidence = c.get("confidence", 0.9)
            verified.append(entity)

        logger.info(f"LLM batch verified: {len(verified)}/{len(entities)} entities kept")
        return verified

    def _infer_relationships(
        self, entities: list[NamedEntity], text: str, max_distance: int = 200
    ) -> list[CIDOCTriple]:
        """Infer CIDOC-CRM relationships between entity pairs by proximity."""
        triples = []
        seen_triples: set[tuple[str, str, str]] = set()

        for i, e1 in enumerate(entities):
            for e2 in entities[i + 1:]:
                distance = abs(e1.start_char - e2.start_char)
                if distance > max_distance:
                    continue

                # Check both orderings
                subj, obj = e1, e2
                pair = (subj.type, obj.type)
                predicate = RELATIONSHIP_PATTERNS.get(pair)
                if not predicate:
                    pair = (e2.type, e1.type)
                    predicate = RELATIONSHIP_PATTERNS.get(pair)
                    if predicate:
                        subj, obj = e2, e1  # Swap to match pattern

                if predicate:
                    confidence = max(0.1, 1.0 - (distance / max_distance))

                    # Filter out low-confidence triples (too far apart)
                    if confidence < 0.3:
                        continue

                    # Deduplicate: same subject+object+predicate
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

    def _validate_relations_with_llm(
        self, triples: list[CIDOCTriple], text: str
    ) -> list[CIDOCTriple]:
        """Use LLM to validate/correct inferred CIDOC-CRM relations in one batch call."""
        if not triples:
            return triples

        relation_list = "\n".join(
            f"{i+1}. {t.subject} --[{t.predicate}]--> {t.object}"
            for i, t in enumerate(triples)
        )

        messages = [
            {"role": "system", "content": "Tu es expert en ontologie CIDOC-CRM pour le patrimoine culturel."},
            {"role": "user", "content": f"""Voici des relations extraites d'une description de lot d'enchères. Valide chacune.

Texte: "{text[:500]}"

Relations à valider:
{relation_list}

Pour chaque relation, réponds en JSON array:
[{{"id": 1, "valid": true/false, "predicate": "P53_has_...", "reason": "..."}}]

Prédicats CIDOC-CRM valides:
- P74_has_current_or_former_residence (personne → lieu)
- P53_has_former_or_current_location (objet → lieu)
- P108i_was_produced_by (personne → objet créé)
- P4_has_time-span (entité → date/période)
- P7_took_place_at (événement → lieu)
- P11_had_participant (événement → personne)
- P51_has_former_or_current_owner (objet → personne/org)"""},
        ]

        response = self.llm.chat(messages, max_tokens=400)

        if not response:
            return triples

        try:
            start = response.find("[")
            end = response.rfind("]") + 1
            if start >= 0 and end > start:
                validations = json.loads(response[start:end])
            else:
                return triples
        except (json.JSONDecodeError, ValueError):
            return triples

        validation_map = {v.get("id", 0): v for v in validations if isinstance(v, dict)}
        validated = []

        for i, triple in enumerate(triples):
            v = validation_map.get(i + 1)
            if v is None:
                validated.append(triple)  # No LLM opinion, keep
                continue

            if not v.get("valid", True):
                continue  # LLM says invalid, drop

            # Allow LLM to correct the predicate
            new_predicate = v.get("predicate")
            if new_predicate and new_predicate != triple.predicate:
                triple.predicate = new_predicate

            validated.append(triple)

        logger.info(
            f"LLM relation validation: {len(validated)}/{len(triples)} relations kept"
        )
        return validated
