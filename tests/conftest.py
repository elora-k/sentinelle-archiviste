"""Shared fixtures for Sentinelle tests."""

import pytest

from sentinelle.core.models import (
    AuctionLot,
    ArchiveMatch,
    CIDOCClass,
    CIDOCTriple,
    EntityType,
    LotAnalysis,
    NamedEntity,
    PipelineRun,
    WeakSignal,
)


@pytest.fixture
def demo_lot() -> AuctionLot:
    """A single realistic demo lot."""
    return AuctionLot(
        lot_id="TEST-001",
        title="Tableau huile sur toile, école française XVIIIe — Paysage animé",
        description=(
            "Huile sur toile représentant un paysage de campagne animé de personnages. "
            "Cadre en bois doré d'époque Louis XV. Restaurations anciennes. "
            "Provenance: collection particulière, Bourgogne. Dimensions: 65 x 81 cm."
        ),
        estimation_min=3000,
        estimation_max=5000,
        location="Dijon, Bourgogne",
        auction_date="2026-04-15",
        source_url="https://www.interencheres.com/lot/12345",
        source_site="interencheres",
    )


@pytest.fixture
def demo_lot_urgent() -> AuctionLot:
    """A lot with red urgency level."""
    return AuctionLot(
        lot_id="TEST-URG",
        title="Manuscrit autographe de Victor Hugo — Les Misérables",
        description=(
            "Lettre autographe signée de Victor Hugo adressée à son éditeur. "
            "Classé monument historique. Estimation haute."
        ),
        estimation_min=15000,
        estimation_max=25000,
        location="Paris",
        auction_date="2026-04-02",
        source_url="https://drouot.com/lot/99999",
        source_site="drouot",
        urgency_level="red",
        days_until_sale=2,
    )


@pytest.fixture
def sample_entity_person() -> NamedEntity:
    return NamedEntity(
        text="Victor Hugo",
        type=EntityType.PERSON,
        cidoc_class=CIDOCClass.E21_PERSON,
        confidence=0.9,
    )


@pytest.fixture
def sample_entity_place() -> NamedEntity:
    return NamedEntity(
        text="Paris",
        type=EntityType.PLACE,
        cidoc_class=CIDOCClass.E53_PLACE,
        confidence=0.85,
    )


@pytest.fixture
def sample_analysis(demo_lot, sample_entity_person, sample_entity_place) -> LotAnalysis:
    return LotAnalysis(
        lot=demo_lot,
        entities=[sample_entity_person, sample_entity_place],
        triples=[
            CIDOCTriple(
                subject="Victor Hugo",
                subject_class="E21_Person",
                predicate="P74_has_current_or_former_residence",
                object="Paris",
                object_class="E53_Place",
                confidence=0.7,
            )
        ],
    )


@pytest.fixture
def sample_pipeline_run(demo_lot, demo_lot_urgent, sample_analysis) -> PipelineRun:
    return PipelineRun(
        run_id="test_run_001",
        status="completed",
        lots=[demo_lot, demo_lot_urgent],
        analyses=[sample_analysis],
        weak_signals=[
            WeakSignal(
                signal_type="heritage_alert",
                description="Lot mentionnant un monument historique",
                entities=["Victor Hugo"],
                importance=0.9,
            )
        ],
    )
