"""Integration test: full pipeline run with demo data."""

import pytest

from sentinelle.core.settings import AppSettings
from sentinelle.pipeline import Pipeline


@pytest.mark.asyncio
async def test_pipeline_demo_run():
    """Full pipeline run with demo data should complete without errors."""
    settings = AppSettings.from_yaml("config/agents.yaml")
    pipeline = Pipeline(config=settings, use_llm=False)
    run = await pipeline.run(demo=True)

    assert run.status in ("completed", "completed_with_errors")
    assert len(run.lots) > 0
    assert len(run.analyses) > 0
    assert run.report_path is not None
    assert len(run.agent_metrics) >= 5


@pytest.mark.asyncio
async def test_pipeline_produces_entities():
    """Pipeline should extract entities from demo lots."""
    settings = AppSettings.from_yaml("config/agents.yaml")
    pipeline = Pipeline(config=settings, use_llm=False)
    run = await pipeline.run(demo=True)

    total_entities = sum(len(a.entities) for a in run.analyses)
    assert total_entities > 0, "Should extract at least some entities"


@pytest.mark.asyncio
async def test_pipeline_produces_triples():
    """Pipeline should infer CIDOC-CRM triples."""
    settings = AppSettings.from_yaml("config/agents.yaml")
    pipeline = Pipeline(config=settings, use_llm=False)
    run = await pipeline.run(demo=True)

    total_triples = sum(len(a.triples) for a in run.analyses)
    assert total_triples > 0, "Should infer at least some CIDOC triples"


@pytest.mark.asyncio
async def test_pipeline_with_dict_config():
    """Pipeline should still accept raw dict config (backward compat)."""
    from sentinelle.core.config import load_config

    config = load_config("config/agents.yaml")
    pipeline = Pipeline(config=config, use_llm=False)
    run = await pipeline.run(demo=True)

    assert run.status in ("completed", "completed_with_errors")
    assert len(run.lots) > 0
