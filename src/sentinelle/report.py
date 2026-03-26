"""Generate professional HTML reports for archivists."""

import os
from collections import Counter
from datetime import datetime

from sentinelle.core.models import PipelineRun

MOIS_FR = {
    1: "janvier", 2: "février", 3: "mars", 4: "avril",
    5: "mai", 6: "juin", 7: "juillet", 8: "août",
    9: "septembre", 10: "octobre", 11: "novembre", 12: "décembre",
}


def _date_fr(dt: datetime) -> str:
    return f"{dt.day} {MOIS_FR[dt.month]} {dt.year}"


def generate_report(
    run: PipelineRun,
    output_dir: str = "outputs/reports",
) -> str:
    """Generate HTML report from pipeline run results.

    Returns path to generated HTML file.
    """
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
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

    html = f"""<!DOCTYPE html>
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
<small>{run.run_id} | {_date_fr(datetime.now())}</small>
</h1>

<div class="stats">
<div class="stat"><div class="n">{len(run.lots)}</div><div class="l">Lots surveill\u00e9s</div></div>
<div class="stat"><div class="n">{len(all_entities)}</div><div class="l">Entit\u00e9s identifi\u00e9es</div></div>
<div class="stat"><div class="n">{len(all_triples)}</div><div class="l">Triplets CIDOC-CRM</div></div>
<div class="stat"><div class="n">{len(all_matches)}</div><div class="l">Concordances</div></div>
</div>

{_section_lots(run)}
{_section_entities(all_entities, type_counts, cidoc_counts)}
{_section_triples(all_triples)}
{_section_matches(all_matches)}
{_section_signals(run.weak_signals)}
{_section_graph(run.graph_html_path)}

<footer>
Rapport g\u00e9n\u00e9r\u00e9 par <strong>Sentinelle Archivistique</strong> \u2014 veille patrimoniale multi-agents.<br>
{_date_fr(datetime.now())}.
</footer>
</div>
</body>
</html>"""

    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

    return path


def _section_lots(run: PipelineRun) -> str:
    if not run.lots:
        return '<h2>1. Lots surveill\u00e9s</h2><p style="color:#888;text-align:center">Aucun lot.</p>'

    rows = ""
    for lot in run.lots:
        est = "\u2014"
        if lot.estimation_min and lot.estimation_max:
            est = f"{lot.estimation_min:,.0f} \u2013 {lot.estimation_max:,.0f} \u20ac"

        title_html = (
            f'<a href="{lot.source_url}">{lot.title}</a>' if lot.source_url else lot.title
        )
        desc = lot.description[:120] + "\u2026" if len(lot.description) > 120 else lot.description

        rows += (
            f"<tr><td>{title_html}</td><td>{desc}</td>"
            f"<td>{est}</td><td>{lot.location or '—'}</td>"
            f"<td>{lot.source_site}</td></tr>"
        )

    return f"""<h2>1. Lots surveill\u00e9s</h2>
<table><thead><tr><th>Titre</th><th>Description</th><th>Estimation</th><th>Lieu</th><th>Source</th></tr></thead>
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
            f"<tr><td>{e.text}</td>"
            f"<td><span class='tag tag-{e.type.value}'>{e.type.value}</span></td>"
            f"<td>{e.cidoc_class.value}</td>"
            f"<td>{e.confidence:.0%}{llm_badge}</td></tr>"
        )

    # CIDOC map
    from sentinelle.core.models import ENTITY_TO_CIDOC

    cidoc_map_rows = ""
    for etype, count in type_counts.most_common():
        cidoc = ENTITY_TO_CIDOC.get(etype, "\u2014")
        cidoc_val = cidoc.value if hasattr(cidoc, "value") else str(cidoc)
        cidoc_map_rows += f"<tr><td>{etype}</td><td>{cidoc_val}</td><td>{count}</td></tr>"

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
            f"<tr><td>{t.subject}</td><td>{t.predicate}</td>"
            f"<td>{t.object}</td><td>{t.confidence:.0%}</td></tr>"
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
        link = f'<a href="{m.url}">Voir sur {m.archive_name}</a>' if m.url else ""
        creator = f"<br>Auteur: {m.archive_creator}" if m.archive_creator else ""
        ark = f"<br>ARK: <code>{m.ark_id}</code>" if m.ark_id else ""
        # data.bnf.fr enrichment
        authority = ""
        if hasattr(m, "authority_uri") and m.authority_uri:
            authority = f'<br>URI: <a href="{m.authority_uri}">{m.authority_uri}</a>'
        dates = ""
        if hasattr(m, "birth_year") and m.birth_year:
            death = getattr(m, "death_year", "?")
            dates = f"<br>Dates: {m.birth_year}-{death}"
        cards += f"""<div class="match">
<span class="score">{m.match_score:.0%}</span>
<strong>{m.archive_title}</strong><br>
<small>{m.archive_name}</small>
{creator}{dates}
{ark}{authority}
<br>{link}
</div>"""

    return f'<h2>5. Concordances archivistiques</h2><p>{len(matches)} concordance(s).</p>{cards}'


def _section_signals(signals: list) -> str:
    if not signals:
        return (
            '<h2>6. Signaux faibles</h2>'
            '<p style="color:#888;text-align:center">Aucun signal.</p>'
        )

    items = ""
    for s in signals:
        entities_str = ", ".join(s.entities[:8])
        if len(s.entities) > 8:
            entities_str += f" \u2026 (+{len(s.entities) - 8})"
        items += (
            f'<div class="signal"><strong>{s.description}</strong>'
            f"<br><small>{entities_str}</small></div>"
        )

    return f"<h2>6. Signaux faibles</h2>{items}"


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
<p>Visualisation interactive des entités, documents et correspondances archivistiques.</p>
<div style="border:1px solid #d4c5a9; border-radius:6px; overflow:hidden; margin:12px 0;">
<iframe src="knowledge_graph.html" style="width:100%; height:600px; border:none;" title="Graphe"></iframe>
</div>
<p><small><a href="knowledge_graph.html">Ouvrir en plein écran</a></small></p>"""
    except Exception:
        abs_path = os.path.abspath(graph_path)
        return f"""<h2>7. Graphe de connaissances</h2>
<p><a href="file://{abs_path}">Ouvrir le graphe interactif</a></p>"""
