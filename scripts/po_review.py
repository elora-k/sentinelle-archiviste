#!/usr/bin/env python3
"""PO Archiviste automated review — analyzes pipeline output quality.

Reads the latest pipeline results and produces a structured quality review.
Designed to be called by AI agents for iterative improvement.

Usage:
    python scripts/po_review.py                # Human-readable review
    python scripts/po_review.py --json         # JSON output for AI parsing
"""

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, "src")


def review_latest_run() -> dict:
    """Analyze the latest pipeline run output."""
    review = {
        "report_found": False,
        "graph_found": False,
        "ner_quality": {},
        "cidoc_quality": {},
        "signals_quality": {},
        "issues": [],
        "score": 0,
        "max_score": 100,
    }

    # Find latest report
    reports = sorted(glob.glob("outputs/reports/rapport_*.html"), reverse=True)
    if reports:
        review["report_found"] = True
        review["report_path"] = reports[0]

        with open(reports[0], "r", encoding="utf-8") as f:
            html = f.read()

        # Check report sections exist
        sections = [
            "Lots surveillés", "Entités identifiées", "CIDOC-CRM",
            "Relations", "Concordances", "Signaux faibles", "Graphe",
        ]
        for s in sections:
            if s in html or s.lower() in html.lower():
                review["score"] += 5
            else:
                review["issues"].append(f"Section manquante: {s}")

        # Check for French dates
        import re
        if re.search(r"\d+ (janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre) \d{4}", html):
            review["score"] += 5
        else:
            review["issues"].append("Dates pas en français")

    else:
        review["issues"].append("Aucun rapport trouvé dans outputs/reports/")

    # Find graph
    graph_path = "outputs/graphs/knowledge_graph.html"
    if os.path.exists(graph_path):
        review["graph_found"] = True
        review["score"] += 10

        with open(graph_path, "r", encoding="utf-8") as f:
            graph_html = f.read()

        # Check graph has content
        if "vis-network" in graph_html or "vis.Network" in graph_html:
            review["score"] += 5
        else:
            review["issues"].append("Graphe Pyvis: pas de réseau vis.js détecté")
    else:
        review["issues"].append("Graphe non trouvé: outputs/graphs/knowledge_graph.html")

    # Run pipeline to get detailed metrics
    try:
        import asyncio
        from sentinelle.core.config import load_config
        from sentinelle.pipeline import Pipeline

        config = load_config("config/agents.yaml")
        pipeline = Pipeline(config, use_llm=False)
        result = asyncio.run(asyncio.wait_for(pipeline.run(demo=True), timeout=180))

        # NER quality analysis
        all_entities = []
        for a in result.analyses:
            for e in a.entities:
                all_entities.append({
                    "text": e.text, "type": e.type.value,
                    "cidoc": e.cidoc_class.value, "confidence": e.confidence,
                })

        review["ner_quality"]["total_entities"] = len(all_entities)
        review["ner_quality"]["unique_types"] = len(set(e["type"] for e in all_entities))

        # Check for known bad patterns
        noise_patterns = [
            lambda e: len(e["text"]) <= 2,
            lambda e: e["text"].lower() in {"french", "english", "undated", "oblong"},
            lambda e: "stained" in e["text"].lower(),
            lambda e: e["text"].startswith("Pair of"),
            lambda e: e["text"].startswith("Set of"),
            lambda e: "L.A.S." in e["text"],
        ]
        noise_count = sum(1 for e in all_entities if any(p(e) for p in noise_patterns))
        review["ner_quality"]["noise_entities"] = noise_count
        review["ner_quality"]["noise_rate"] = f"{noise_count/max(len(all_entities),1):.0%}"

        if noise_count == 0:
            review["score"] += 20
        elif noise_count <= 2:
            review["score"] += 15
        elif noise_count <= 5:
            review["score"] += 10

        # CIDOC quality
        all_triples = []
        for a in result.analyses:
            all_triples.extend(a.triples)

        review["cidoc_quality"]["total_triples"] = len(all_triples)
        high_conf = sum(1 for t in all_triples if t.confidence >= 0.6)
        review["cidoc_quality"]["high_confidence"] = high_conf
        review["cidoc_quality"]["high_conf_rate"] = f"{high_conf/max(len(all_triples),1):.0%}"

        if len(all_triples) > 0:
            review["score"] += 10
        if high_conf / max(len(all_triples), 1) > 0.5:
            review["score"] += 5

        # Weak signals
        review["signals_quality"]["count"] = len(result.weak_signals)
        review["signals_quality"]["types"] = [s.signal_type for s in result.weak_signals]
        if len(result.weak_signals) >= 2:
            review["score"] += 10

        # Pipeline errors
        if not result.errors:
            review["score"] += 10
        else:
            review["issues"].extend(result.errors)

    except Exception as e:
        review["issues"].append(f"Pipeline test failed: {e}")

    review["grade"] = (
        "A" if review["score"] >= 80 else
        "B" if review["score"] >= 60 else
        "C" if review["score"] >= 40 else
        "D" if review["score"] >= 20 else "F"
    )

    return review


def main():
    parser = argparse.ArgumentParser(description="PO Archiviste review")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    review = review_latest_run()

    if args.json:
        print(json.dumps(review, indent=2, ensure_ascii=False))
    else:
        print(f"\n{'='*50}")
        print(f"PO REVIEW — Grade: {review['grade']} ({review['score']}/{review['max_score']})")
        print(f"{'='*50}")
        print(f"\nReport: {'✓' if review['report_found'] else '✗'}")
        print(f"Graph: {'✓' if review['graph_found'] else '✗'}")

        if review.get("ner_quality"):
            nq = review["ner_quality"]
            print(f"\nNER: {nq.get('total_entities', 0)} entities, {nq.get('noise_rate', '?')} noise")

        if review.get("cidoc_quality"):
            cq = review["cidoc_quality"]
            print(f"CIDOC: {cq.get('total_triples', 0)} triples, {cq.get('high_conf_rate', '?')} high-confidence")

        if review.get("signals_quality"):
            sq = review["signals_quality"]
            print(f"Signals: {sq.get('count', 0)} ({', '.join(sq.get('types', []))})")

        if review["issues"]:
            print(f"\nIssues ({len(review['issues'])}):")
            for issue in review["issues"]:
                print(f"  - {issue}")


if __name__ == "__main__":
    main()
