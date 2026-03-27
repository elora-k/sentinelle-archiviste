"""Generate professional HTML reports for archivists."""

import html as html_mod
import os
import re
from collections import Counter
from datetime import datetime
from typing import Optional

from sentinelle.core.models import PipelineRun

MOIS_FR = {
    1: "janvier", 2: "février", 3: "mars", 4: "avril",
    5: "mai", 6: "juin", 7: "juillet", 8: "août",
    9: "septembre", 10: "octobre", 11: "novembre", 12: "décembre",
}

# Heritage alert keywords
_KW_MH = re.compile(
    r"\b(monument\s+historique|MH|classé|inscrit|ISMH)\b", re.IGNORECASE
)
_KW_PATRI = re.compile(
    r"\b(abbaye|château|église|cathédrale|prieuré|couvent|manoir|chapelle)\b",
    re.IGNORECASE,
)
_KW_PROVENANCE = re.compile(
    r"\b(provenance|provenant|collection|ancien(ne)?|succession)\b",
    re.IGNORECASE,
)
_SEUIL_ESTIMATION = 10_000  # EUR

__version__ = "2.1.0"


def _date_fr(dt: datetime) -> str:
    return f"{dt.day} {MOIS_FR[dt.month]} {dt.year}"


def _esc(text: str) -> str:
    """Escape user data for safe HTML injection."""
    return html_mod.escape(str(text)) if text else ""


# ---------------------------------------------------------------------------
# Heritage alerts
# ---------------------------------------------------------------------------

def _detect_alerts(run: PipelineRun) -> list[dict]:
    """Detect heritage alerts from lot data. Returns list of alert dicts."""
    alerts: list[dict] = []

    for lot in run.lots:
        raw = f"{lot.title} {lot.description}"

        # Preemption urgency (red = <7j, orange = 7-14j)
        if lot.urgency_level == "red" and lot.days_until_sale is not None:
            alerts.append({
                "level": "rouge",
                "color": "#e74c3c",
                "bg": "#fdecea",
                "icon": "\u23f0",
                "title": (
                    f"URGENCE PREEMPTION — {lot.days_until_sale}j : {lot.title[:70]}"
                ),
                "detail": (
                    f"Vente dans {lot.days_until_sale} jour(s). "
                    "Droit de preemption : action immediate requise "
                    "(note DRAC → ministere)."
                ),
                "lot_id": lot.lot_id,
            })
        elif lot.urgency_level == "orange" and lot.days_until_sale is not None:
            alerts.append({
                "level": "orange",
                "color": "#f39c12",
                "bg": "#fef9e7",
                "icon": "\u23f3",
                "title": (
                    f"Preemption — {lot.days_until_sale}j : {lot.title[:70]}"
                ),
                "detail": (
                    f"Vente dans {lot.days_until_sale} jours. "
                    "Fenetre de preemption : preparer la note argumentee."
                ),
                "lot_id": lot.lot_id,
            })

        # MH alert (red)
        if _KW_MH.search(raw):
            alerts.append({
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
            })

        # Patrimoine + provenance (orange)
        elif _KW_PATRI.search(raw) and _KW_PROVENANCE.search(raw):
            alerts.append({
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
            })

        # High estimation (yellow)
        if lot.estimation_max and lot.estimation_max >= _SEUIL_ESTIMATION:
            alerts.append({
                "level": "jaune",
                "color": "#f1c40f",
                "bg": "#fef9e7",
                "icon": "\U0001f4b0",
                "title": (
                    f"Estimation elevee : "
                    f"{lot.estimation_max:,.0f} EUR — {lot.title[:60]}"
                ),
                "detail": (
                    "Estimation superieure a 10 000 EUR. "
                    "Surveillance renforcee conseillee."
                ),
                "lot_id": lot.lot_id,
            })

    # Sort: rouge first, then orange, then jaune
    order = {"rouge": 0, "orange": 1, "jaune": 2}
    alerts.sort(key=lambda a: order.get(a["level"], 9))
    return alerts


def _section_alerts(alerts: list[dict]) -> str:
    if not alerts:
        return ""

    cards = ""
    for a in alerts:
        cards += (
            f'<div style="background:{a["bg"]}; border-left:5px solid {a["color"]}; '
            f'border-radius:6px; padding:12px 16px; margin:8px 0;">'
            f'<strong style="color:{a["color"]}">{a["icon"]} {_esc(a["title"])}</strong>'
            f'<br><small>{_esc(a["detail"])}</small></div>'
        )

    return f"""<h2 style="color:#e74c3c">Alertes patrimoniales</h2>
<p>{len(alerts)} alerte(s) detectee(s).</p>
{cards}"""


# ---------------------------------------------------------------------------
# Executive summary
# ---------------------------------------------------------------------------

def _section_summary(
    run: PipelineRun,
    all_entities: list,
    all_matches: list,
    alerts: list[dict],
) -> str:
    """Executive summary block for archivists."""
    n_lots = len(run.lots)
    n_entities = len(all_entities)
    n_matches = len(all_matches)
    n_signals = len(run.weak_signals)
    n_alerts = len(alerts)
    n_urgent = sum(1 for l in run.lots if l.urgency_level in ("red", "orange"))

    # Find most notable lots (most entities)
    lot_entity_counts: Counter[str] = Counter()
    for a in run.analyses:
        lot_entity_counts[a.lot.title] += len(a.entities)

    top_lots_lines = ""
    for title, count in lot_entity_counts.most_common(3):
        top_lots_lines += (
            f"<li><strong>{_esc(title[:80])}</strong> "
            f"&mdash; {count} entite(s)</li>"
        )

    # Find lots with highest estimations
    top_est_lines = ""
    lots_with_est = [
        l for l in run.lots if l.estimation_max and l.estimation_max > 0
    ]
    lots_with_est.sort(key=lambda l: l.estimation_max or 0, reverse=True)
    for lot in lots_with_est[:3]:
        top_est_lines += (
            f"<li><strong>{_esc(lot.title[:80])}</strong> "
            f"&mdash; {lot.estimation_max:,.0f} EUR</li>"
        )

    notable_section = ""
    if top_lots_lines:
        notable_section += (
            "<p><strong>Lots les plus documentes :</strong></p>"
            f"<ul>{top_lots_lines}</ul>"
        )
    if top_est_lines:
        notable_section += (
            "<p><strong>Estimations les plus elevees :</strong></p>"
            f"<ul>{top_est_lines}</ul>"
        )

    alert_note = ""
    if n_urgent > 0:
        alert_note += (
            f'<p style="color:#e74c3c"><strong>\u23f0 {n_urgent} lot(s) en '
            f"fen\u00eatre de pr\u00e9emption</strong> — action requise, voir calendrier ci-dessous.</p>"
        )
    if n_alerts > 0:
        alert_note += (
            f'<p style="color:#e74c3c"><strong>{n_alerts} alerte(s) '
            f"patrimoniale(s)</strong> d\u00e9tect\u00e9e(s) — voir ci-dessous.</p>"
        )

    return f"""<div style="background:#fff; border:2px solid #8b4513; border-radius:8px; padding:20px; margin:20px 0;">
<h2 style="margin-top:0; color:#8b4513">Resume executif</h2>
<p>Cette veille a analyse <strong>{n_lots} lot(s)</strong> issus des ventes aux encheres.
L'extraction automatique a identifie <strong>{n_entities} entite(s)</strong> nommees
(personnes, lieux, organisations, artefacts), dont <strong>{n_matches} concordance(s)</strong>
avec les archives publiques (Gallica, data.bnf.fr).
<strong>{n_signals} signal(aux) faible(s)</strong> ont ete detecte(s) dans le graphe
de connaissances.</p>
{alert_note}
{notable_section}
</div>"""


# ---------------------------------------------------------------------------
# Main report generator
# ---------------------------------------------------------------------------

def generate_report(
    run: PipelineRun,
    output_dir: str = "outputs/reports",
    mode: Optional[str] = None,
    llm_active: bool = False,
) -> str:
    """Generate HTML report from pipeline run results.

    Returns path to generated HTML file.
    """
    os.makedirs(output_dir, exist_ok=True)
    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"rapport_{timestamp}.html")

    # Gather stats
    all_entities = []
    all_triples = []
    all_matches = []
    type_counts: Counter[str] = Counter()
    cidoc_counts: Counter[str] = Counter()

    for a in run.analyses:
        for e in a.entities:
            all_entities.append(e)
            type_counts[e.type.value] += 1
            cidoc_counts[e.cidoc_class.value] += 1
        all_triples.extend(a.triples)
        all_matches.extend(a.archive_matches)

    # Detect heritage alerts
    alerts = _detect_alerts(run)

    # Metadata for footer
    mode_label = mode or "demo"
    llm_label = "actif" if llm_active else "inactif"

    report_html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Rapport Archivistique — Sentinelle</title>
<style>
:root {{ --primary: #2c3e50; --accent: #8b4513; --bg: #faf8f5; --border: #d4c5a9; --text: #333; --green: #27ae60; --orange: #f39c12; --red: #e74c3c; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: Georgia, 'Times New Roman', serif; background: var(--bg); color: var(--text); line-height: 1.6; }}
.container {{ max-width: 1100px; margin: 0 auto; padding: 40px 30px; }}
h1 {{ font-size: 1.8em; color: var(--primary); border-bottom: 3px solid var(--accent); padding-bottom: 8px; margin-bottom: 8px; }}
h1 small {{ display: block; font-size: 0.45em; color: #888; font-weight: normal; margin-top: 4px; }}
h2 {{ font-size: 1.3em; color: var(--accent); margin: 35px 0 12px; border-bottom: 1px solid var(--border); padding-bottom: 4px; }}
.stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 18px 0; }}
.stat {{ background: #fff; border: 1px solid var(--border); border-radius: 6px; padding: 14px; text-align: center; }}
.stat .n {{ font-size: 2em; font-weight: bold; color: var(--accent); }}
.stat .l {{ font-size: 0.8em; color: #666; }}
table {{ width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 0.88em; }}
thead {{ background: var(--primary); color: #fff; }}
th {{ padding: 8px 10px; text-align: left; }}
td {{ padding: 7px 10px; border-bottom: 1px solid var(--border); }}
tr:hover {{ background: #f5f0e8; }}
.tag {{ display: inline-block; padding: 1px 6px; border-radius: 3px; font-size: 0.78em; font-weight: 600; }}
.tag-PERSON {{ background: #fff3cd; color: #856404; }}
.tag-PLACE {{ background: #d4edda; color: #155724; }}
.tag-ORG {{ background: #f8d7da; color: #721c24; }}
.tag-ARTIFACT {{ background: #ffeeba; color: #856404; }}
.tag-EVENT {{ background: #e2d5f1; color: #4a235a; }}
.tag-DATE {{ background: #e2e3e5; color: #383d41; }}
.match {{ background: #fff; border: 1px solid var(--border); border-left: 4px solid var(--accent); border-radius: 4px; padding: 12px; margin: 8px 0; }}
.match .score {{ float: right; font-size: 1.1em; font-weight: bold; }}
.signal {{ background: #fff8e1; border: 1px solid #ffcc02; border-radius: 6px; padding: 12px; margin: 8px 0; }}
footer {{ margin-top: 40px; padding-top: 15px; border-top: 2px solid var(--border); font-size: 0.82em; color: #888; text-align: center; }}
@media print {{ body {{ background: #fff; }} .container {{ padding: 15px; }} }}
</style>
</head>
<body>
<div class="container">

<h1>Rapport de Veille Archivistique
<small>{_esc(run.run_id)} | {_date_fr(now)}</small>
</h1>

{_section_alerts(alerts)}

{_section_summary(run, all_entities, all_matches, alerts)}

<div class="stats">
<div class="stat"><div class="n">{len(run.lots)}</div><div class="l">Lots surveill\u00e9s</div></div>
<div class="stat"><div class="n">{len(all_entities)}</div><div class="l">Entit\u00e9s identifi\u00e9es</div></div>
<div class="stat"><div class="n">{len(all_triples)}</div><div class="l">Triplets CIDOC-CRM</div></div>
<div class="stat"><div class="n">{len(all_matches)}</div><div class="l">Concordances</div></div>
</div>

{_section_preemption(run)}
{_section_lots(run)}
{_section_entities(all_entities, type_counts, cidoc_counts)}
{_section_triples(all_triples)}
{_section_matches(all_matches)}
{_section_signals(run.weak_signals)}
{_section_graph(run.graph_html_path)}

<footer>
<p>Rapport g\u00e9n\u00e9r\u00e9 par <strong>Sentinelle Archivistique</strong> v{__version__} \u2014 veille patrimoniale multi-agents.</p>
<p>Mode : {_esc(mode_label)} | LLM : {llm_label} | G\u00e9n\u00e9r\u00e9 le {_date_fr(now)} \u00e0 {now.strftime("%H:%M")}.</p>
<p style="margin-top:12px; font-size:0.92em; color:#666; text-align:left; max-width:800px; margin-left:auto; margin-right:auto;">
<strong>Rappel juridique :</strong> Les objets class\u00e9s ou inscrits au titre des Monuments Historiques
sont soumis au droit de pr\u00e9emption de l\u2019\u00c9tat (art. L.&nbsp;123-1 du Code du patrimoine).
Les archives publiques sont inalienables et imprescriptibles (art. L.&nbsp;212-1 du Code du patrimoine).
</p>
</footer>
</div>
</body>
</html>"""

    with open(path, "w", encoding="utf-8") as f:
        f.write(report_html)

    return path


_URGENCY_STYLE = {
    "red":    ("rouge",  "#e74c3c", "#fdecea", "\u23f0"),
    "orange": ("orange", "#f39c12", "#fef9e7", "\u23f3"),
    "green":  ("vert",   "#27ae60", "#eafaf1", "\u2705"),
    "past":   ("pass\u00e9", "#999", "#f5f5f5", "\u23f1\ufe0f"),
}


def _urgency_badge(lot) -> str:
    if lot.urgency_level is None or lot.days_until_sale is None:
        return "\u2014"
    label, color, _, icon = _URGENCY_STYLE.get(
        lot.urgency_level, ("?", "#999", "#fff", "")
    )
    days = lot.days_until_sale
    text = f"{days}j" if days >= 0 else f"{abs(days)}j"
    return (
        f'<span style="background:{color};color:#fff;padding:2px 7px;'
        f'border-radius:4px;font-size:0.82em;white-space:nowrap;">'
        f'{icon} {text}</span>'
    )


def _section_preemption(run: PipelineRun) -> str:
    """Section dédiée aux alertes de préemption classées par urgence."""
    lots_with_date = [l for l in run.lots if l.urgency_level and l.urgency_level != "past"]
    if not lots_with_date:
        return ""

    order = {"red": 0, "orange": 1, "green": 2}
    lots_sorted = sorted(lots_with_date, key=lambda l: (order.get(l.urgency_level, 9), l.days_until_sale or 999))

    rows = ""
    dash = "\u2014"
    for lot in lots_sorted:
        label, color, bg, icon = _URGENCY_STYLE.get(lot.urgency_level, ("?", "#999", "#fff", ""))
        days = lot.days_until_sale
        est = dash
        if lot.estimation_min and lot.estimation_max:
            est = f"{lot.estimation_min:,.0f}\u2013{lot.estimation_max:,.0f}\u202f\u20ac"
        date_str = _esc(lot.auction_date or dash)
        title_esc = _esc(lot.title)
        url_esc = _esc(lot.source_url)
        title_html = f'<a href="{url_esc}">{title_esc}</a>' if lot.source_url else title_esc
        rows += (
            f'<tr style="background:{bg}">'
            f'<td><span style="background:{color};color:#fff;padding:2px 8px;border-radius:4px;font-weight:bold;">'
            f'{icon} {days}j</span></td>'
            f'<td>{title_html}</td>'
            f'<td>{date_str}</td>'
            f'<td>{_esc(lot.location or dash)}</td>'
            f'<td>{est}</td></tr>'
        )

    return f"""<h2 style="color:#e74c3c">Calendrier de pr\u00e9emption</h2>
<p>Lots class\u00e9s par urgence (\u003c7j = rouge, 7\u201314j = orange, \u003e14j = vert).</p>
<p style="font-size:0.88em;color:#666;">Rappel : le droit de pr\u00e9emption s\u2019exerce <strong>au moment de l\u2019adjudication</strong>.
D\u00e9lai proc\u00e9dure : note argumentee \u2192 DRAC \u2192 minist\u00e8re (art. L.123-1 Code du patrimoine).</p>
<table><thead><tr><th>D\u00e9lai</th><th>Lot</th><th>Date vente</th><th>Lieu</th><th>Estimation</th></tr></thead>
<tbody>{rows}</tbody></table>"""


def _section_lots(run: PipelineRun) -> str:
    if not run.lots:
        return '<h2>1. Lots surveill\u00e9s</h2><p style="color:#888;text-align:center">Aucun lot.</p>'

    rows = ""
    dash = "\u2014"
    for lot in run.lots:
        est = dash
        if lot.estimation_min and lot.estimation_max:
            est = f"{lot.estimation_min:,.0f} \u2013 {lot.estimation_max:,.0f} \u20ac"

        title_esc = _esc(lot.title)
        url_esc = _esc(lot.source_url)
        title_html = (
            f'<a href="{url_esc}">{title_esc}</a>' if lot.source_url else title_esc
        )
        raw_desc = lot.description[:120] + "\u2026" if len(lot.description) > 120 else lot.description
        desc = _esc(raw_desc)

        rows += (
            f"<tr><td>{title_html}</td><td>{desc}</td>"
            f"<td>{est}</td><td>{_esc(lot.location or dash)}</td>"
            f"<td>{_urgency_badge(lot)}</td>"
            f"<td>{_esc(lot.source_site)}</td></tr>"
        )

    return f"""<h2>1. Lots surveill\u00e9s</h2>
<table><thead><tr><th>Titre</th><th>Description</th><th>Estimation</th><th>Lieu</th><th>D\u00e9lai</th><th>Source</th></tr></thead>
<tbody>{rows}</tbody></table>"""


def _section_entities(
    entities: list,
    type_counts: Counter[str],
    cidoc_counts: Counter[str],
) -> str:
    if not entities:
        return (
            '<h2>2. Entit\u00e9s identifi\u00e9es</h2>'
            '<p style="color:#888;text-align:center">Aucune entit\u00e9.</p>'
        )

    # Deduplicate for display
    seen: set[tuple[str, str]] = set()
    rows = ""
    for e in entities:
        key = (e.text, e.type.value)
        if key in seen:
            continue
        seen.add(key)
        llm_badge = " \u2713" if e.verified_by_llm else ""
        rows += (
            f"<tr><td>{_esc(e.text)}</td>"
            f"<td><span class='tag tag-{_esc(e.type.value)}'>{_esc(e.type.value)}</span></td>"
            f"<td>{_esc(e.cidoc_class.value)}</td>"
            f"<td>{e.confidence:.0%}{llm_badge}</td></tr>"
        )

    # CIDOC map
    from sentinelle.core.models import ENTITY_TO_CIDOC

    cidoc_map_rows = ""
    for etype, count in type_counts.most_common():
        cidoc = ENTITY_TO_CIDOC.get(etype, "\u2014")
        cidoc_val = cidoc.value if hasattr(cidoc, "value") else str(cidoc)
        cidoc_map_rows += f"<tr><td>{_esc(etype)}</td><td>{_esc(cidoc_val)}</td><td>{count}</td></tr>"

    return f"""<h2>2. Entit\u00e9s identifi\u00e9es</h2>
<p>{len(seen)} entit\u00e9s uniques.</p>
<table><thead><tr><th>Entit\u00e9</th><th>Type</th><th>CIDOC-CRM</th><th>Confiance</th></tr></thead>
<tbody>{rows}</tbody></table>

<h2>3. Cartographie CIDOC-CRM</h2>
<table><thead><tr><th>Type NER</th><th>Classe CIDOC-CRM</th><th>Nombre</th></tr></thead>
<tbody>{cidoc_map_rows}</tbody></table>"""


def _section_triples(triples: list) -> str:
    if not triples:
        return (
            '<h2>4. Relations CIDOC-CRM</h2>'
            '<p style="color:#888;text-align:center">Aucune relation.</p>'
        )

    rows = ""
    for t in triples[:50]:
        rows += (
            f"<tr><td>{_esc(t.subject)}</td><td>{_esc(t.predicate)}</td>"
            f"<td>{_esc(t.object)}</td><td>{t.confidence:.0%}</td></tr>"
        )

    more = (
        f"<p><em>\u2026 et {len(triples) - 50} relations suppl\u00e9mentaires.</em></p>"
        if len(triples) > 50
        else ""
    )

    return f"""<h2>4. Relations CIDOC-CRM</h2>
<p>{len(triples)} relations s\u00e9mantiques.</p>
<table><thead><tr><th>Sujet</th><th>Pr\u00e9dicat</th><th>Objet</th><th>Confiance</th></tr></thead>
<tbody>{rows}</tbody></table>{more}"""


def _section_matches(matches: list) -> str:
    if not matches:
        return (
            '<h2>5. Concordances archivistiques</h2>'
            '<p style="color:#888;text-align:center">Aucune concordance.</p>'
        )

    cards = ""
    for m in matches:
        url_esc = _esc(m.url)
        link = (
            f'<a href="{url_esc}">Voir sur {_esc(m.archive_name)}</a>'
            if m.url else ""
        )
        creator = (
            f"<br>Auteur: {_esc(m.archive_creator)}" if m.archive_creator else ""
        )
        ark = f"<br>ARK: <code>{_esc(m.ark_id)}</code>" if m.ark_id else ""
        authority = ""
        if m.authority_uri:
            uri_esc = _esc(m.authority_uri)
            authority = f'<br>URI: <a href="{uri_esc}">{uri_esc}</a>'
        dates = ""
        if m.birth_year:
            death = m.death_year or "?"
            dates = f"<br>Dates: {_esc(m.birth_year)}-{_esc(str(death))}"
        cards += f"""<div class="match">
<span class="score">{m.match_score:.0%}</span>
<strong>{_esc(m.archive_title)}</strong><br>
<small>{_esc(m.archive_name)}</small>
{creator}{dates}
{ark}{authority}
<br>{link}
</div>"""

    return f'<h2>5. Concordances archivistiques</h2><p>{len(matches)} concordance(s).</p>{cards}'


_SIGNAL_STYLE = {
    "recurring_entity":       ("#fff8e1", "#e6ac00", "\U0001f504"),
    "geographic_cluster":     ("#e8f5e9", "#2e7d32", "\U0001f5fa\ufe0f"),
    "heritage_alert":         ("#fdecea", "#c62828", "\u26a0\ufe0f"),
    "archive_dispersion_risk":("#fce4ec", "#c2185b", "\U0001f4dc"),
    "collection_dispersal":   ("#fce4ec", "#ad1457", "\U0001f3db\ufe0f"),
    "archive_gap":            ("#e3f2fd", "#1565c0", "\U0001f50d"),
}


def _section_signals(signals: list) -> str:
    if not signals:
        return (
            '<h2>6. Signaux faibles</h2>'
            '<p style="color:#888;text-align:center">Aucun signal.</p>'
        )

    items = ""
    for s in signals:
        bg, border, icon = _SIGNAL_STYLE.get(s.signal_type, ("#fff8e1", "#e6ac00", "\U0001f4a1"))
        entities_str = ", ".join(_esc(e) for e in s.entities[:8])
        if len(s.entities) > 8:
            entities_str += f" \u2026 (+{len(s.entities) - 8})"
        items += (
            f'<div style="background:{bg};border-left:4px solid {border};'
            f'border-radius:6px;padding:10px 14px;margin:8px 0;">'
            f'<strong>{icon} {_esc(s.description)}</strong>'
            f"<br><small style='color:#555'>{entities_str}</small></div>"
        )

    return f"<h2>6. Signaux faibles</h2><p>{len(signals)} signal(aux) d\u00e9tect\u00e9(s).</p>{items}"


def _section_graph(graph_path: str | None) -> str:
    if not graph_path or not os.path.exists(graph_path):
        return ('<h2>7. Graphe de connaissances</h2>'
                '<p style="color:#888;text-align:center">Non disponible.</p>')

    try:
        # Copy graph to reports dir for relative access
        import shutil
        reports_dir = os.path.dirname(os.path.abspath(graph_path)).replace("graphs", "reports")
        graph_copy = os.path.join(reports_dir, "knowledge_graph.html")
        if os.path.abspath(graph_path) != os.path.abspath(graph_copy):
            os.makedirs(reports_dir, exist_ok=True)
            shutil.copy2(graph_path, graph_copy)

        return f"""<h2>7. Graphe de connaissances</h2>
<p>Visualisation interactive des entit\u00e9s, documents et correspondances archivistiques.</p>
<div style="border:1px solid #d4c5a9; border-radius:6px; overflow:hidden; margin:12px 0;">
<iframe src="knowledge_graph.html" style="width:100%; height:600px; border:none;" title="Graphe"></iframe>
</div>
<p><small><a href="knowledge_graph.html">Ouvrir en plein \u00e9cran</a></small></p>"""
    except Exception:
        abs_path = os.path.abspath(graph_path)
        return f"""<h2>7. Graphe de connaissances</h2>
<p><a href="file://{_esc(abs_path)}">Ouvrir le graphe interactif</a></p>"""
