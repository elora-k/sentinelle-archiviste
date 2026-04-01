"""Heritage alert detection — pure domain logic, no presentation."""

import re

from sentinelle.core.constants import (
    HERITAGE_KW_MH,
    HERITAGE_KW_PATRI,
    HERITAGE_KW_PROVENANCE,
)
from sentinelle.core.models import PipelineRun

_KW_MH = re.compile(HERITAGE_KW_MH, re.IGNORECASE)
_KW_PATRI = re.compile(HERITAGE_KW_PATRI, re.IGNORECASE)
_KW_PROVENANCE = re.compile(HERITAGE_KW_PROVENANCE, re.IGNORECASE)
_SEUIL_ESTIMATION = 10_000  # EUR


def detect_alerts(run: PipelineRun, estimation_threshold: float = 10_000) -> list[dict]:
    """Detect heritage alerts from lot data. Returns list of alert dicts."""
    alerts: list[dict] = []

    matches_by_lot_id: dict[str, list[dict[str, str]]] = {}
    for analysis in run.analyses:
        links: list[dict[str, str]] = []
        for match in analysis.archive_matches:
            if not match.url:
                continue
            links.append(
                {
                    "archive_name": match.archive_name,
                    "url": match.url,
                    "ark_id": match.ark_id or "",
                }
            )
        matches_by_lot_id[analysis.lot.lot_id] = links

    for lot in run.lots:
        raw = f"{lot.title} {lot.description}"
        archive_links = matches_by_lot_id.get(lot.lot_id, [])

        # Preemption urgency (red = <7j, orange = 7-14j)
        if lot.urgency_level == "red" and lot.days_until_sale is not None:
            alerts.append(
                {
                    "level": "rouge",
                    "color": "#e74c3c",
                    "bg": "#fdecea",
                    "icon": "\u23f0",
                    "title": (f"URGENCE PREEMPTION — {lot.days_until_sale}j : {lot.title[:70]}"),
                    "detail": (
                        f"Vente dans {lot.days_until_sale} jour(s). "
                        "Droit de preemption : action immediate requise "
                        "(note DRAC \u2192 ministere)."
                    ),
                    "lot_id": lot.lot_id,
                    "archive_links": archive_links,
                }
            )
        elif lot.urgency_level == "orange" and lot.days_until_sale is not None:
            alerts.append(
                {
                    "level": "orange",
                    "color": "#f39c12",
                    "bg": "#fef9e7",
                    "icon": "\u23f3",
                    "title": (f"Preemption \u2014 {lot.days_until_sale}j : {lot.title[:70]}"),
                    "detail": (
                        f"Vente dans {lot.days_until_sale} jours. "
                        "Fenetre de preemption : preparer la note argumentee."
                    ),
                    "lot_id": lot.lot_id,
                    "archive_links": archive_links,
                }
            )

        # MH alert (red)
        if _KW_MH.search(raw):
            alerts.append(
                {
                    "level": "rouge",
                    "color": "#e74c3c",
                    "bg": "#fdecea",
                    "icon": "\u26a0\ufe0f",
                    "title": f"ALERTE MH : {lot.title[:80]}",
                    "detail": (
                        "Ce lot mentionne un classement ou inscription au titre "
                        "des Monuments Historiques. Droit de preemption possible."
                    ),
                    "lot_id": lot.lot_id,
                    "archive_links": archive_links,
                }
            )

        # Patrimoine + provenance (orange)
        elif _KW_PATRI.search(raw) and _KW_PROVENANCE.search(raw):
            alerts.append(
                {
                    "level": "orange",
                    "color": "#f39c12",
                    "bg": "#fef9e7",
                    "icon": "\U0001f3db\ufe0f",
                    "title": f"Patrimoine : {lot.title[:80]}",
                    "detail": (
                        "Lot a forte valeur patrimoniale avec mention de provenance. "
                        "Verification recommandee."
                    ),
                    "lot_id": lot.lot_id,
                    "archive_links": archive_links,
                }
            )

        # High estimation (yellow)
        if lot.estimation_max and lot.estimation_max >= estimation_threshold:
            alerts.append(
                {
                    "level": "jaune",
                    "color": "#f1c40f",
                    "bg": "#fef9e7",
                    "icon": "\U0001f4b0",
                    "title": (
                        f"Estimation elevee : "
                        f"{lot.estimation_max:,.0f} EUR \u2014 {lot.title[:60]}"
                    ),
                    "detail": (
                        "Estimation superieure a 10 000 EUR. " "Surveillance renforcee conseillee."
                    ),
                    "lot_id": lot.lot_id,
                    "archive_links": archive_links,
                }
            )

    # Sort: rouge first, then orange, then jaune
    order = {"rouge": 0, "orange": 1, "jaune": 2}
    alerts.sort(key=lambda a: order.get(a["level"], 9))
    return alerts
