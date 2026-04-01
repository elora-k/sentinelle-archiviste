"""Noise filtering for NER — domain-specific heuristics for auction text."""

import re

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

ENGLISH_NOISE_PATTERNS = {
    "stained", "velvet", "upholstery", "basane", "brass", "leather",
    "gilt", "carved", "painted", "woven", "embroidered", "lacquered",
    "mahogany", "walnut", "beech", "oak", "rosewood", "ebony",
    "silk", "linen", "cotton", "wool", "canvas", "copper",
    "oblong", "octagonal", "rectangular", "circular",
    "undated", "unsigned", "attributed", "containing",
}

COMMON_FIRST_NAMES = {
    "victor", "jules", "claude", "jean", "pierre", "louis",
    "charles", "marie", "jacques", "françois", "henri", "paul",
}

FRENCH_ADJ_NAT = {
    "normande", "normand", "bretonne", "breton", "lorrain", "lorraine",
    "alsacien", "alsacienne", "bourguignon", "bourguignonne", "provençal",
    "provençale", "gascon", "gasconne", "picard", "picarde",
    "française", "français", "anglaise", "anglais",
}

NATIONALITY_WORDS = {
    "french", "english", "russian", "german", "italian", "spanish",
    "dutch", "flemish", "chinese", "japanese",
}

# Multi-word furniture/object patterns
_FURNITURE_RE = re.compile(
    r"^(suite\s+de|paire\s+de|ensemble\s+de|lot\s+de|set\s+of|pair\s+of)",
    re.IGNORECASE,
)


def is_noise_entity(text: str) -> bool:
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
    # All-caps furniture/object phrases
    if _FURNITURE_RE.match(t):
        return True
    if text.isupper() and any(w in NOISE_WORDS for w in t.split()):
        return True
    # Contains ]. or ): or orphaned ) (parsing artifacts)
    if "]." in t or ")." in t or "]. " in t:
        return True
    # Entity spanning a sentence break
    if re.search(r'\.\s+[A-ZÀ-Ü]', text):
        return True
    # Orphaned closing parenthesis
    if ")" in t and "(" not in t:
        return True
    # Very long (> 60 chars) — probably a sentence fragment
    if len(t) > 60:
        return True
    # Century references: XVIIIe, XIIe, etc.
    if re.match(r'^x[ivlcdmx]+e?$', t, re.IGNORECASE):
        return True
    # Dimension patterns: "42 cm", "L: 42", "65 x 81"
    if re.match(r'^[\d\s,.:xlLhH]+\s*(cm|mm|m)?\s*$', t):
        return True
    # Single common first name without surname
    if t in COMMON_FIRST_NAMES and " " not in text.strip():
        return True
    # Words that are English material/shape/technique terms
    words = set(t.split())
    if words & ENGLISH_NOISE_PATTERNS:
        return True
    # Nationalities/languages
    if t in NATIONALITY_WORDS:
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
    # "non X" is always a negation/adjective phrase
    if t.startswith("non "):
        return True
    # Starts with a bare particle (de, du, des, le, la)
    if re.match(r'^(de|du|des|le|la|les)\s+\w', t) and len(t.split()) <= 3:
        return True
    # French adjective nationalities
    if t in FRENCH_ADJ_NAT:
        return True

    return False
