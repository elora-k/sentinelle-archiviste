"""Analyste agent — orchestrates NER, CIDOC-CRM, and LLM verification."""

import logging
from typing import Optional

from sentinelle.agents.analyste.cidoc import infer_relationships, infer_transfer_of_custody
from sentinelle.agents.analyste.llm_verify import (
    validate_relations_with_llm,
    verify_entities_with_llm,
)
from sentinelle.agents.analyste.ner import NEREngine
from sentinelle.core.agent import Agent
from sentinelle.core.llm import LocalLLM
from sentinelle.core.models import (
    AnalysteInput,
    AnalysteOutput,
    AuctionLot,
    LotAnalysis,
)

logger = logging.getLogger(__name__)


class Analyste(Agent[AnalysteInput, AnalysteOutput]):
    """Extract and classify entities from auction lot descriptions."""

    def __init__(self, config: dict, llm: Optional[LocalLLM] = None):
        ner_config = config.get("ner", {}) if isinstance(config, dict) else {}
        self.llm = llm
        self.ner = NEREngine(model_name=ner_config.get("spacy_model", "fr_core_news_sm"))
        self._max_distance = ner_config.get("cidoc", {}).get(
            "relationship_distance_chars", 200
        )

    async def run(self, input: AnalysteInput) -> AnalysteOutput:
        """Agent protocol entry point."""
        import asyncio
        analyses = await asyncio.get_event_loop().run_in_executor(
            None, self.analyze_batch, input.lots
        )
        return AnalysteOutput(analyses=analyses)

    def analyze(self, lot: AuctionLot) -> LotAnalysis:
        """Analyze a single auction lot."""
        # Guard against doubled text from legacy data or unfixed scraper output
        if not lot.description:
            text = lot.title
        elif lot.description.startswith(lot.title):
            text = lot.description  # legacy data: description already contains title
        else:
            text = f"{lot.title}. {lot.description}"

        # Step 1: spaCy NER (keep Doc for CIDOC dependency analysis)
        entities, doc = self.ner.extract_entities_with_doc(text)
        entities = self.ner.merge_adjacent_entities(entities, text)
        entities = self.ner.reclassify_entities(entities, source_text=text)
        entities = self.ner.extract_provenance_entities(entities, text)

        # Step 2: LLM verification (if available)
        if self.llm and self.llm.available:
            entities = verify_entities_with_llm(self.llm, entities, text)

        # Step 3: Infer CIDOC-CRM relationships (pass Doc for sentence/dependency checks)
        triples = infer_relationships(
            entities, text, max_distance=self._max_distance, doc=doc,
        )
        triples.extend(infer_transfer_of_custody(lot, entities))

        # Step 4: LLM validation of relations
        if self.llm and self.llm.available and triples:
            triples = validate_relations_with_llm(self.llm, triples, text)

        logger.info(
            "Analyzed %s: %d entities, %d relations",
            lot.lot_id, len(entities), len(triples),
        )

        return LotAnalysis(lot=lot, entities=entities, triples=triples)

    def analyze_batch(self, lots: list[AuctionLot]) -> list[LotAnalysis]:
        """Analyze multiple lots."""
        return [self.analyze(lot) for lot in lots]

    def load_models(self) -> None:
        """Load spaCy model (backward compat)."""
        self.ner.load()
