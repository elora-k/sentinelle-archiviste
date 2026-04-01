"""CIDOC-CRM relation quality measurement.

This test produces a measurement report of CIDOC relation confidence
distribution. It does NOT assert on false positive rates — that requires
manual review. It DOES include a regression tripwire (mean confidence > 0.3)
to catch catastrophic regressions.

Run with: PYTHONPATH=src pytest tests/test_cidoc_measurement.py -v -s
"""

import pytest

from sentinelle.agents.analyste.agent import Analyste
from sentinelle.core.models import AuctionLot

# ---------------------------------------------------------------------------
# Test fixtures — diverse auction lot scenarios
# ---------------------------------------------------------------------------

@pytest.fixture
def measurement_lots() -> list[AuctionLot]:
    """Diverse lots covering multiple CIDOC relation scenarios."""
    return [
        # Lot 1: Person + Place (should produce P74_has_current_or_former_residence)
        AuctionLot(
            lot_id="M-001",
            title="Manuscrit autographe de Victor Hugo",
            description=(
                "Lettre signee adressee depuis Paris a son editeur. "
                "Provenance: collection particuliere, Bourgogne."
            ),
            source_site="drouot",
        ),
        # Lot 2: Artifact + Person (should produce P108i_was_produced_by)
        AuctionLot(
            lot_id="M-002",
            title="Portrait de Napoleon par Jacques-Louis David",
            description=(
                "huile sur toile, cadre dore d'epoque Empire, "
                "65 x 81 cm, restaurations anciennes"
            ),
            source_site="drouot",
        ),
        # Lot 3: Multiple persons + places
        AuctionLot(
            lot_id="M-003",
            title="Correspondance entre George Sand et Alfred de Musset",
            description=(
                "ensemble de lettres autographes echangees a Venise et Paris, "
                "papier verge, cachets de cire, 12 feuillets"
            ),
            source_site="interencheres",
        ),
        # Lot 4: Minimal text (should produce few/no triples)
        AuctionLot(
            lot_id="M-004",
            title="Lot divers",
            description="objets varies",
            source_site="drouot",
        ),
        # Lot 5: Legacy data pattern — description == title (exercises NER guard)
        AuctionLot(
            lot_id="M-005",
            title="Tableau ecole flamande XVIIe siecle",
            description="Tableau ecole flamande XVIIe siecle",
            source_site="drouot",
        ),
        # Lot 6: Rich provenance with dates
        AuctionLot(
            lot_id="M-006",
            title="Commode en marqueterie attribuee a Andre-Charles Boulle",
            description=(
                "epoque Louis XIV, bois de rose et ebene, bronzes dores, "
                "dessus de marbre brèche d'Alep, provenance château de Versailles"
            ),
            source_site="drouot",
        ),
        # Lot 7: Place-heavy lot
        AuctionLot(
            lot_id="M-007",
            title="Vue de Lyon depuis la colline de Fourviere",
            description=(
                "aquarelle sur papier, ecole lyonnaise XIXe, "
                "cadre en bois naturel, 35 x 50 cm"
            ),
            source_site="interencheres",
        ),
    ]


# ---------------------------------------------------------------------------
# Measurement test
# ---------------------------------------------------------------------------

@pytest.mark.measurement
class TestCIDOCMeasurement:
    """Measure CIDOC relation quality across diverse lots.

    This test outputs a confidence distribution report to stdout.
    Run with -s flag to see the output: pytest -v -s
    """

    def test_cidoc_confidence_distribution(self, measurement_lots):
        """Measure CIDOC relation confidence across the test corpus."""
        analyste = Analyste(config={})

        all_triples = []
        per_lot_results = []

        for lot in measurement_lots:
            analysis = analyste.analyze(lot)
            per_lot_results.append((lot, analysis))
            all_triples.extend(analysis.triples)

        # --- Confidence distribution ---
        buckets = {
            "[0.45-0.55)": 0,
            "[0.55-0.70)": 0,
            "[0.70-0.85)": 0,
            "[0.85-1.00]": 0,
        }
        for t in all_triples:
            if t.confidence < 0.55:
                buckets["[0.45-0.55)"] += 1
            elif t.confidence < 0.70:
                buckets["[0.55-0.70)"] += 1
            elif t.confidence < 0.85:
                buckets["[0.70-0.85)"] += 1
            else:
                buckets["[0.85-1.00]"] += 1

        # --- Per-predicate counts ---
        predicate_counts: dict[str, int] = {}
        for t in all_triples:
            predicate_counts[t.predicate] = predicate_counts.get(t.predicate, 0) + 1

        # --- Low-confidence candidates ---
        low_conf = [t for t in all_triples if t.confidence < 0.55]

        # --- Report ---
        total = len(all_triples)
        print("\n" + "=" * 70)
        print("CIDOC-CRM RELATION QUALITY MEASUREMENT")
        print("=" * 70)

        print(f"\nTotal triples: {total}")
        print(f"Lots analyzed: {len(measurement_lots)}")
        print("  (including 1 legacy lot with description == title)")

        print("\n--- Confidence Distribution ---")
        for bucket, count in buckets.items():
            pct = (count / total * 100) if total else 0
            bar = "#" * int(pct / 2)
            print(f"  {bucket}: {count:3d} ({pct:5.1f}%) {bar}")

        print("\n--- Per-Predicate Counts ---")
        for pred, count in sorted(predicate_counts.items(), key=lambda x: -x[1]):
            print(f"  {pred}: {count}")

        if low_conf:
            print(f"\n--- Low-Confidence Triples (< 0.55) --- [{len(low_conf)} total]")
            for t in low_conf:
                print(
                    f"  [{t.confidence:.2f}] {t.subject} "
                    f"--{t.predicate}--> {t.object}"
                )

        fp_pct = (len(low_conf) / total * 100) if total else 0
        print("\n--- Summary ---")
        print(
            f"  {len(low_conf)} of {total} triples below 0.55 confidence "
            f"(~{fp_pct:.0f}% potential FP)"
        )

        if total:
            mean_conf = sum(t.confidence for t in all_triples) / total
            print(f"  Mean confidence: {mean_conf:.3f}")
        else:
            mean_conf = 0.0
            print("  No triples generated — nothing to measure")

        # --- Per-lot breakdown ---
        print("\n--- Per-Lot Breakdown ---")
        for lot, analysis in per_lot_results:
            n_ent = len(analysis.entities)
            n_tri = len(analysis.triples)
            print(f"  {lot.lot_id}: {n_ent} entities, {n_tri} triples")

        print("=" * 70)

        # --- Regression tripwire ---
        # This is NOT a quality gate (0.3 is deliberately low).
        # It catches catastrophic regressions in inference confidence.
        if total > 0:
            assert mean_conf > 0.3, (
                f"Mean CIDOC confidence {mean_conf:.2f} dropped below 0.3 — "
                f"investigate regression in inference quality"
            )
