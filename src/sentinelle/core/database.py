"""SQLite persistence layer for Sentinelle Archivistique."""

import asyncio
import json
import logging
from pathlib import Path
from typing import Optional

import aiosqlite

from sentinelle.core.models import (
    AgentMetric,
    ArchiveMatch,
    AuctionLot,
    CIDOCClass,
    EntityType,
    LotAnalysis,
    NamedEntity,
    PipelineRun,
)

logger = logging.getLogger(__name__)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    report_path TEXT,
    graph_html_path TEXT,
    stats_json TEXT,
    errors_json TEXT,
    agent_metrics_json TEXT DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS lots (
    lot_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    estimation_min REAL,
    estimation_max REAL,
    location TEXT,
    auction_date TEXT,
    days_until_sale INTEGER,
    urgency_level TEXT,
    source_url TEXT DEFAULT '',
    source_site TEXT DEFAULT '',
    scraped_at TEXT,
    PRIMARY KEY (lot_id, run_id)
);

CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    text TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    cidoc_class TEXT NOT NULL,
    confidence REAL DEFAULT 0.85,
    verified_by_llm INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS archive_matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    archive_name TEXT NOT NULL,
    archive_title TEXT DEFAULT '',
    archive_creator TEXT DEFAULT '',
    archive_date TEXT DEFAULT '',
    match_score REAL DEFAULT 0.0,
    ark_id TEXT,
    url TEXT DEFAULT '',
    authority_uri TEXT,
    birth_year TEXT,
    death_year TEXT
);

CREATE TABLE IF NOT EXISTS graph_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    graphml_data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    node_count INTEGER DEFAULT 0,
    edge_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    lot_id TEXT NOT NULL,
    level TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    archive_links_json TEXT DEFAULT '[]'
);
"""


class Database:
    """Async SQLite persistence layer."""

    def __init__(self, db_path: str = "data/sentinelle.db") -> None:
        self.db_path = Path(db_path)

    async def initialize(self) -> None:
        """Create tables and enable WAL mode."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript("PRAGMA journal_mode=WAL;")
            await db.executescript(_SCHEMA_SQL)
            await db.execute("PRAGMA foreign_keys=ON;")
            async with db.execute("PRAGMA table_info(runs)") as cursor:
                run_columns = {row[1] for row in await cursor.fetchall()}
            if "agent_metrics_json" not in run_columns:
                await db.execute("ALTER TABLE runs ADD COLUMN agent_metrics_json TEXT DEFAULT '[]'")
            await db.commit()
        logger.info("Database initialized at %s", self.db_path)

    async def save_run(self, run: PipelineRun) -> None:
        """Persist a PipelineRun atomically across all tables."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode=WAL;")
            async with db.execute("BEGIN"):
                pass
            try:
                await db.execute(
                    """
                    INSERT OR REPLACE INTO runs
                        (run_id, started_at, completed_at, status,
                         report_path, graph_html_path, stats_json, errors_json, agent_metrics_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run.run_id,
                        run.started_at,
                        run.completed_at,
                        run.status,
                        run.report_path,
                        run.graph_html_path,
                        json.dumps(run.stats),
                        json.dumps(run.errors),
                        json.dumps([m.model_dump() for m in run.agent_metrics]),
                    ),
                )

                # Insert lots from analyses (authoritative source with urgency data)
                lot_ids_written: set[str] = set()
                for analysis in run.analyses:
                    lot = analysis.lot
                    if lot.lot_id not in lot_ids_written:
                        await db.execute(
                            """
                            INSERT OR REPLACE INTO lots
                                (lot_id, run_id, title, description,
                                 estimation_min, estimation_max, location,
                                 auction_date, days_until_sale, urgency_level,
                                 source_url, source_site, scraped_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                lot.lot_id,
                                run.run_id,
                                lot.title,
                                lot.description,
                                lot.estimation_min,
                                lot.estimation_max,
                                lot.location,
                                lot.auction_date,
                                lot.days_until_sale,
                                lot.urgency_level,
                                lot.source_url,
                                lot.source_site,
                                lot.scraped_at,
                            ),
                        )
                        lot_ids_written.add(lot.lot_id)

                    # Entities
                    for entity in analysis.entities:
                        await db.execute(
                            """
                            INSERT INTO entities
                                (lot_id, run_id, text, entity_type, cidoc_class,
                                 confidence, verified_by_llm)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                lot.lot_id,
                                run.run_id,
                                entity.text,
                                entity.type.value,
                                entity.cidoc_class.value,
                                entity.confidence,
                                int(entity.verified_by_llm),
                            ),
                        )

                    # Archive matches
                    for match in analysis.archive_matches:
                        await db.execute(
                            """
                            INSERT INTO archive_matches
                                (lot_id, run_id, archive_name, archive_title,
                                 archive_creator, archive_date, match_score,
                                 ark_id, url, authority_uri, birth_year, death_year)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                lot.lot_id,
                                run.run_id,
                                match.archive_name,
                                match.archive_title,
                                match.archive_creator,
                                match.archive_date,
                                match.match_score,
                                match.ark_id,
                                match.url,
                                match.authority_uri,
                                match.birth_year,
                                match.death_year,
                            ),
                        )

                await db.commit()
                logger.info("Run %s saved (%d analyses)", run.run_id, len(run.analyses))
            except Exception:
                await db.rollback()
                raise

    async def load_run(self, run_id: str) -> Optional[PipelineRun]:
        """Reconstruct a complete PipelineRun from the database."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row

            # Load run metadata
            async with db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)) as cursor:
                row = await cursor.fetchone()
            if row is None:
                return None

            run = PipelineRun(
                run_id=row["run_id"],
                started_at=row["started_at"],
                completed_at=row["completed_at"],
                status=row["status"],
                report_path=row["report_path"],
                graph_html_path=row["graph_html_path"],
                stats=json.loads(row["stats_json"] or "{}"),
                errors=json.loads(row["errors_json"] or "[]"),
            )
            try:
                metrics_payload = json.loads(row["agent_metrics_json"] or "[]")
            except (KeyError, IndexError, TypeError):
                metrics_payload = []
            run.agent_metrics = [AgentMetric(**item) for item in metrics_payload]

            # Load lots
            async with db.execute("SELECT * FROM lots WHERE run_id = ?", (run_id,)) as cursor:
                lot_rows = await cursor.fetchall()

            # Load entities grouped by lot_id
            async with db.execute("SELECT * FROM entities WHERE run_id = ?", (run_id,)) as cursor:
                entity_rows = await cursor.fetchall()

            entities_by_lot: dict[str, list[NamedEntity]] = {}
            for er in entity_rows:
                lot_id = er["lot_id"]
                entity = NamedEntity(
                    text=er["text"],
                    type=EntityType(er["entity_type"]),
                    cidoc_class=CIDOCClass(er["cidoc_class"]),
                    confidence=er["confidence"],
                    verified_by_llm=bool(er["verified_by_llm"]),
                )
                entities_by_lot.setdefault(lot_id, []).append(entity)

            # Load archive matches grouped by lot_id
            async with db.execute(
                "SELECT * FROM archive_matches WHERE run_id = ?", (run_id,)
            ) as cursor:
                match_rows = await cursor.fetchall()

            matches_by_lot: dict[str, list[ArchiveMatch]] = {}
            for mr in match_rows:
                lot_id = mr["lot_id"]
                match = ArchiveMatch(
                    archive_name=mr["archive_name"],
                    archive_title=mr["archive_title"],
                    archive_creator=mr["archive_creator"],
                    archive_date=mr["archive_date"],
                    match_score=mr["match_score"],
                    ark_id=mr["ark_id"],
                    url=mr["url"],
                    authority_uri=mr["authority_uri"],
                    birth_year=mr["birth_year"],
                    death_year=mr["death_year"],
                )
                matches_by_lot.setdefault(lot_id, []).append(match)

            # Assemble analyses
            analyses: list[LotAnalysis] = []
            for lr in lot_rows:
                lot = AuctionLot(
                    lot_id=lr["lot_id"],
                    title=lr["title"],
                    description=lr["description"] or "",
                    estimation_min=lr["estimation_min"],
                    estimation_max=lr["estimation_max"],
                    location=lr["location"],
                    auction_date=lr["auction_date"],
                    days_until_sale=lr["days_until_sale"],
                    urgency_level=lr["urgency_level"],
                    source_url=lr["source_url"] or "",
                    source_site=lr["source_site"] or "",
                    scraped_at=lr["scraped_at"] or "",
                )
                run.lots.append(lot)
                analyses.append(
                    LotAnalysis(
                        lot=lot,
                        entities=entities_by_lot.get(lot.lot_id, []),
                        archive_matches=matches_by_lot.get(lot.lot_id, []),
                    )
                )

            run.analyses = analyses
            return run

    async def list_runs(self, limit: int = 20) -> list[dict]:
        """Return recent runs with lot counts."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT r.run_id, r.started_at, r.completed_at, r.status,
                       COUNT(l.lot_id) AS lot_count
                FROM runs r
                LEFT JOIN lots l ON l.run_id = r.run_id
                GROUP BY r.run_id
                ORDER BY r.started_at DESC
                LIMIT ?
                """,
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def load_latest_run(self) -> Optional[PipelineRun]:
        """Return the most recently completed run."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("""
                SELECT run_id FROM runs
                WHERE status IN ('completed', 'completed_with_errors')
                ORDER BY started_at DESC
                LIMIT 1
                """) as cursor:
                row = await cursor.fetchone()
            if row is None:
                return None
        return await self.load_run(row["run_id"])

    async def save_graph_snapshot(
        self,
        run_id: str,
        graphml: str,
        node_count: int,
        edge_count: int,
    ) -> None:
        """Persist a GraphML snapshot for the given run."""
        from datetime import datetime

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO graph_snapshots
                    (run_id, graphml_data, created_at, node_count, edge_count)
                VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, graphml, datetime.now().isoformat(), node_count, edge_count),
            )
            await db.commit()

    async def load_latest_graph(self) -> Optional[str]:
        """Return the most recent GraphML string."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT graphml_data FROM graph_snapshots ORDER BY created_at DESC LIMIT 1"
            ) as cursor:
                row = await cursor.fetchone()
            if row is None:
                return None
            return row["graphml_data"]

    async def save_alerts(self, run_id: str, alerts: list[dict]) -> None:
        """Persist report alerts for a run."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM alerts WHERE run_id = ?", (run_id,))
            for alert in alerts:
                await db.execute(
                    """
                    INSERT INTO alerts
                        (run_id, lot_id, level, title, detail, archive_links_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        alert.get("lot_id", ""),
                        alert.get("level", ""),
                        alert.get("title", ""),
                        alert.get("detail", ""),
                        json.dumps(alert.get("archive_links", [])),
                    ),
                )
            await db.commit()

    async def load_alerts_by_run(self, run_id: str) -> list[dict]:
        """Load persisted alerts for a run."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT lot_id, level, title, detail, archive_links_json
                FROM alerts
                WHERE run_id = ?
                ORDER BY id ASC
                """,
                (run_id,),
            ) as cursor:
                rows = await cursor.fetchall()
        return [
            {
                "lot_id": row["lot_id"],
                "level": row["level"],
                "title": row["title"],
                "detail": row["detail"],
                "archive_links": json.loads(row["archive_links_json"] or "[]"),
            }
            for row in rows
        ]

    # ── Sync wrappers for Streamlit (nest_asyncio already applied) ────────────

    def save_run_sync(self, run: PipelineRun) -> None:
        """Sync wrapper — safe under nest_asyncio."""
        asyncio.get_event_loop().run_until_complete(self.save_run(run))

    def initialize_sync(self) -> None:
        """Sync wrapper — safe under nest_asyncio."""
        asyncio.get_event_loop().run_until_complete(self.initialize())

    def load_run_sync(self, run_id: str) -> Optional[PipelineRun]:
        """Sync wrapper — safe under nest_asyncio."""
        return asyncio.get_event_loop().run_until_complete(self.load_run(run_id))

    def list_runs_sync(self, limit: int = 20) -> list[dict]:
        """Sync wrapper — safe under nest_asyncio."""
        return asyncio.get_event_loop().run_until_complete(self.list_runs(limit=limit))

    def load_latest_run_sync(self) -> Optional[PipelineRun]:
        """Sync wrapper — safe under nest_asyncio."""
        return asyncio.get_event_loop().run_until_complete(self.load_latest_run())

    def load_latest_graph_sync(self) -> Optional[str]:
        """Sync wrapper — safe under nest_asyncio."""
        return asyncio.get_event_loop().run_until_complete(self.load_latest_graph())

    def save_alerts_sync(self, run_id: str, alerts: list[dict]) -> None:
        """Sync wrapper — safe under nest_asyncio."""
        asyncio.get_event_loop().run_until_complete(self.save_alerts(run_id, alerts))

    def load_alerts_by_run_sync(self, run_id: str) -> list[dict]:
        """Sync wrapper — safe under nest_asyncio."""
        return asyncio.get_event_loop().run_until_complete(self.load_alerts_by_run(run_id))
