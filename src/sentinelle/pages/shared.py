"""Shared UI utilities for Streamlit pages."""

from sentinelle.core.constants import SIGNAL_TYPE_STYLES, URGENCY_STYLES

# Signal icon mapping for Streamlit display
SIGNAL_ICONS: dict[str, str] = {
    k: v["icon"] for k, v in SIGNAL_TYPE_STYLES.items()
}

# French department numbers → associated city/region keywords for geo filtering.
# Each value is a comma-separated string of lowercase terms that should match
# when the user types the department number.
DEPT_KEYWORDS: dict[str, str] = {
    "01": "bourg-en-bresse, ain",
    "02": "laon, aisne",
    "03": "moulins, allier",
    "06": "nice, alpes-maritimes, cannes, antibes",
    "13": "marseille, bouches-du-rhône, bouches-du-rhone, aix-en-provence",
    "14": "caen, calvados",
    "21": "dijon, bourgogne, côte-d'or, cote-d'or, beaune",
    "29": "brest, finistère, finistere, quimper",
    "31": "toulouse, haute-garonne",
    "33": "bordeaux, gironde",
    "34": "montpellier, hérault, herault",
    "35": "rennes, ille-et-vilaine",
    "37": "tours, indre-et-loire",
    "38": "grenoble, isère, isere",
    "41": "blois, loir-et-cher",
    "44": "nantes, loire-atlantique",
    "45": "orléans, orleans, loiret",
    "49": "angers, maine-et-loire",
    "54": "nancy, meurthe-et-moselle",
    "57": "metz, moselle",
    "59": "lille, nord, roubaix, tourcoing",
    "62": "arras, pas-de-calais",
    "67": "strasbourg, bas-rhin",
    "68": "mulhouse, colmar, haut-rhin",
    "69": "lyon, rhône, rhone, villeurbanne",
    "75": "paris, île-de-france, ile-de-france, drouot",
    "76": "rouen, seine-maritime, le havre",
    "78": "versailles, yvelines",
    "83": "toulon, var",
    "84": "avignon, vaucluse",
    "92": "hauts-de-seine, boulogne-billancourt, neuilly",
    "93": "seine-saint-denis, saint-denis",
    "94": "val-de-marne, créteil, creteil",
    "98": "monaco",
}

# Build reverse index: keyword → set of department numbers for quick lookup
_KEYWORD_TO_DEPTS: dict[str, set[str]] = {}
for _dept, _kws in DEPT_KEYWORDS.items():
    for _kw in _kws.split(", "):
        _KEYWORD_TO_DEPTS.setdefault(_kw, set()).add(_dept)


def _expand_geo_terms(geo_lower: str) -> list[str]:
    """Expand a geographic query into a list of search terms.

    If the user types a department number (e.g. "75"), expand it to all
    associated keywords (paris, île-de-france, drouot, ...).
    If the user types a city/region name, also include the department number(s)
    so "paris" matches lots tagged with "75" and vice-versa.
    The original query is always included.
    """
    terms = [geo_lower]

    # Check if the query is a department number
    dept_kws = DEPT_KEYWORDS.get(geo_lower)
    if dept_kws:
        terms.extend(kw.strip() for kw in dept_kws.split(","))

    # Check if the query matches any keyword → add its department number(s)
    matching_depts = _KEYWORD_TO_DEPTS.get(geo_lower, set())
    for dept in matching_depts:
        terms.append(dept)
        # Also add all sibling keywords for that department
        for kw in DEPT_KEYWORDS[dept].split(", "):
            if kw not in terms:
                terms.append(kw)

    return terms


def urgency_badge(lot) -> str:
    """Return a plain text urgency badge for Streamlit display."""
    if lot.urgency_level is None or lot.days_until_sale is None:
        return ""
    style = URGENCY_STYLES.get(lot.urgency_level)
    if not style:
        return ""
    return f"{style['icon']} {lot.days_until_sale}j"


def filter_lots(run, geo: str, urgency_opts: list):
    """Apply geographic and urgency filters to run lots and analyses.

    Geographic filtering supports:
    - City/region names (e.g. "paris", "bourgogne")
    - Department numbers (e.g. "75" → matches paris, drouot, île-de-france)
    - Partial text matching against title, description, and location
    """
    if not run:
        return [], []

    geo_lower = geo.strip().lower()
    urgency_map = {
        "\U0001f534 < 7j (rouge)": "red",
        "\U0001f7e0 7-14j (orange)": "orange",
        "\U0001f7e2 > 14j (vert)": "green",
    }
    selected_levels = {urgency_map[o] for o in urgency_opts if o in urgency_map}

    # Pre-compute expanded search terms for geo filter
    geo_terms = _expand_geo_terms(geo_lower) if geo_lower else []

    filtered_lots = []
    filtered_analyses = []
    for lot, analysis in zip(run.lots, run.analyses):
        if geo_terms:
            haystack = f"{lot.title} {lot.description} {lot.location or ''}".lower()
            if not any(term in haystack for term in geo_terms):
                continue
        if selected_levels and lot.urgency_level not in selected_levels:
            continue
        filtered_lots.append(lot)
        filtered_analyses.append(analysis)

    return filtered_lots, filtered_analyses


# CSS injected into the page
APP_CSS = """<style>
.block-container { padding: 1.5rem 2rem; }
.urgency-red   { background:#fdecea; border-left:4px solid #e74c3c; border-radius:4px; padding:8px 12px; margin:4px 0; }
.urgency-orange{ background:#fef9e7; border-left:4px solid #f39c12; border-radius:4px; padding:8px 12px; margin:4px 0; }
.urgency-green { background:#eafaf1; border-left:4px solid #27ae60; border-radius:4px; padding:8px 12px; margin:4px 0; }
</style>"""
