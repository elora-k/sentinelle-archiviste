"""Tests for heritage alert detection and archive links."""

from sentinelle.core.models import ArchiveMatch, LotAnalysis, PipelineRun
from sentinelle.report.alerts import detect_alerts


def test_detect_alerts_includes_archive_links(demo_lot_urgent):
    """Urgent alert should include archive links from reconciliation output."""
    analysis = LotAnalysis(
        lot=demo_lot_urgent,
        archive_matches=[
            ArchiveMatch(
                archive_name="Gallica",
                archive_title="Notice test",
                match_score=0.8,
                ark_id="ark:/12148/bpt6k123",
                url="https://gallica.bnf.fr/ark:/12148/bpt6k123",
            )
        ],
    )
    run = PipelineRun(run_id="run_alerts_01", lots=[demo_lot_urgent], analyses=[analysis])

    alerts = detect_alerts(run)

    assert alerts
    assert any(a.get("archive_links") for a in alerts)
    first_links = alerts[0].get("archive_links", [])
    assert first_links
    assert first_links[0]["archive_name"] == "Gallica"


def test_detect_alerts_sorted_by_urgency(demo_lot, demo_lot_urgent):
    """Red alerts must come before yellow informational alerts."""
    demo_lot_urgent.estimation_max = 50_000
    demo_lot.estimation_max = 20_000
    run = PipelineRun(run_id="run_alerts_02", lots=[demo_lot_urgent, demo_lot], analyses=[])

    alerts = detect_alerts(run)
    levels = [a["level"] for a in alerts]

    assert "rouge" in levels
    assert levels[0] == "rouge"
