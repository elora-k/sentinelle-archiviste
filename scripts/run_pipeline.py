#!/usr/bin/env python3
"""Run the Sentinelle pipeline — usable by humans and AI agents.

Usage:
    python scripts/run_pipeline.py                    # Demo mode, no LLM
    python scripts/run_pipeline.py --real              # Real scraping, no LLM
    python scripts/run_pipeline.py --real --llm        # Real scraping + LLM
    python scripts/run_pipeline.py --demo --llm        # Demo + LLM
"""

import argparse
import asyncio
import json
import sys
import time

sys.path.insert(0, "src")

from sentinelle.core.config import load_config
from sentinelle.pipeline import Pipeline


async def main():
    parser = argparse.ArgumentParser(description="Run Sentinelle pipeline")
    parser.add_argument("--real", action="store_true", help="Real scraping (not demo)")
    parser.add_argument("--llm", action="store_true", help="Enable LLM verification")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    args = parser.parse_args()

    config = load_config("config/agents.yaml")
    pipeline = Pipeline(config, use_llm=args.llm)

    t0 = time.time()
    result = await pipeline.run(demo=not args.real)
    elapsed = time.time() - t0

    total_e = sum(len(a.entities) for a in result.analyses)
    total_t = sum(len(a.triples) for a in result.analyses)
    total_m = sum(len(a.archive_matches) for a in result.analyses)
    llm_v = sum(1 for a in result.analyses for e in a.entities if e.verified_by_llm)

    if args.json:
        output = {
            "status": result.status,
            "elapsed_s": round(elapsed, 1),
            "lots": len(result.lots),
            "entities": total_e,
            "llm_verified": llm_v,
            "triples": total_t,
            "matches": total_m,
            "weak_signals": len(result.weak_signals),
            "report_path": result.report_path,
            "graph_path": result.graph_html_path,
            "errors": result.errors,
            "entities_detail": [
                {"lot": a.lot.lot_id, "entities": [
                    {"text": e.text, "type": e.type.value, "cidoc": e.cidoc_class.value,
                     "confidence": e.confidence, "llm": e.verified_by_llm}
                    for e in a.entities
                ]} for a in result.analyses
            ],
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))
    else:
        print(f"\n{'='*60}")
        print(f"Pipeline: {result.status} in {elapsed:.1f}s")
        print(f"Lots: {len(result.lots)} | Entities: {total_e} ({llm_v} LLM)")
        print(f"Triples: {total_t} | Matches: {total_m} | Signals: {len(result.weak_signals)}")
        print(f"Report: {result.report_path}")
        print(f"Graph: {result.graph_html_path}")
        if result.errors:
            print(f"Errors: {result.errors}")
        print(f"{'='*60}\n")

        for a in result.analyses:
            if a.entities:
                print(f"--- {a.lot.title[:60]} ---")
                for e in a.entities:
                    v = " [LLM]" if e.verified_by_llm else ""
                    print(f"  {e.text:35s} {e.type.value:10s} {e.cidoc_class.value}{v}")


if __name__ == "__main__":
    asyncio.run(main())
