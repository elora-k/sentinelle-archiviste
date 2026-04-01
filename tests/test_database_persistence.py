"""Tests for SQLite persistence helpers (alerts + graph snapshots)."""

from sentinelle.core.database import Database
from sentinelle.core.models import PipelineRun


async def _prepare_run(db: Database, run_id: str) -> None:
    run = PipelineRun(run_id=run_id, status="completed")
    await db.save_run(run)


def test_save_and_load_alerts_roundtrip(tmp_path):
    """Alerts should persist and reload with archive links."""
    db = Database(str(tmp_path / "sentinelle.db"))
    db.initialize_sync()
    db.save_run_sync(PipelineRun(run_id="run_db_alerts", status="completed"))

    alerts = [
        {
            "lot_id": "L1",
            "level": "rouge",
            "title": "Alerte test",
            "detail": "Détail",
            "archive_links": [{"archive_name": "Gallica", "url": "https://gallica.bnf.fr"}],
        }
    ]
    db.save_alerts_sync("run_db_alerts", alerts)
    loaded = db.load_alerts_by_run_sync("run_db_alerts")

    assert len(loaded) == 1
    assert loaded[0]["level"] == "rouge"
    assert loaded[0]["archive_links"][0]["archive_name"] == "Gallica"


def test_graph_snapshot_persistence(tmp_path):
    """Latest graph snapshot should be retrievable."""
    db = Database(str(tmp_path / "sentinelle.db"))
    db.initialize_sync()
    db.save_run_sync(PipelineRun(run_id="run_db_graph", status="completed"))

    graphml = (
        "<?xml version='1.0' encoding='utf-8'?>"
        "<graphml xmlns='http://graphml.graphdrawing.org/xmlns'>"
        "<graph edgedefault='directed'></graph></graphml>"
    )
    import asyncio

    asyncio.get_event_loop().run_until_complete(
        db.save_graph_snapshot("run_db_graph", graphml, node_count=0, edge_count=0)
    )
    loaded = db.load_latest_graph_sync()
    assert loaded is not None
    assert "graphml" in loaded
