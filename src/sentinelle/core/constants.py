"""Shared constants for all Sentinelle modules — single source of truth."""

# French month names (used by report + collecteur date parsing)
MOIS_FR: dict[int, str] = {
    1: "janvier",
    2: "février",
    3: "mars",
    4: "avril",
    5: "mai",
    6: "juin",
    7: "juillet",
    8: "août",
    9: "septembre",
    10: "octobre",
    11: "novembre",
    12: "décembre",
}

# Reverse mapping: month name → number (for date parsing)
MOIS_FR_INV: dict[str, int] = {v: k for k, v in MOIS_FR.items()}

# Entity type → display color (used by grapheur + report + app)
ENTITY_TYPE_COLORS: dict[str, str] = {
    "PERSON": "#4CAF50",
    "PLACE": "#2196F3",
    "ORG": "#9C27B0",
    "ARTIFACT": "#FF9800",
    "EVENT": "#b4a7d6",
    "DATE": "#cccccc",
}

# Urgency level styling (used by report + app + pipeline)
URGENCY_STYLES: dict[str, dict[str, str]] = {
    "red": {"label": "rouge", "color": "#e74c3c", "bg": "#fdecea", "icon": "\u23f0"},
    "orange": {"label": "orange", "color": "#f39c12", "bg": "#fef9e7", "icon": "\u23f3"},
    "green": {"label": "vert", "color": "#27ae60", "bg": "#eafaf1", "icon": "\u2705"},
    "past": {"label": "passé", "color": "#999", "bg": "#f5f5f5", "icon": "\u23f1\ufe0f"},
}

# Signal type display properties (used by report + app)
SIGNAL_TYPE_STYLES: dict[str, dict[str, str]] = {
    "recurring_entity": {"bg": "#fff8e1", "border": "#e6ac00", "icon": "\U0001f504"},
    "geographic_cluster": {"bg": "#e8f5e9", "border": "#2e7d32", "icon": "\U0001f5fa\ufe0f"},
    "heritage_alert": {"bg": "#fdecea", "border": "#c62828", "icon": "\u26a0\ufe0f"},
    "archive_dispersion_risk": {"bg": "#fce4ec", "border": "#c2185b", "icon": "\U0001f4dc"},
    "collection_dispersal": {"bg": "#fce4ec", "border": "#ad1457", "icon": "\U0001f3db\ufe0f"},
    "archive_gap": {"bg": "#e3f2fd", "border": "#1565c0", "icon": "\U0001f50d"},
}

# Heritage alert keyword patterns (used by report alerts + grapheur signals)
HERITAGE_KW_MH = r"\b(monument\s+historique|MH|classé|inscrit|ISMH)\b"
HERITAGE_KW_PATRI = (
    r"\b(abbaye|château|église|cathédrale|prieuré|couvent|manoir|chapelle)\b"
)
HERITAGE_KW_PROVENANCE = (
    r"\b(provenance|provenant|collection|ancien(?:ne)?|succession)\b"
)
