"""HTR Agent - Handwritten text recognition for archival manuscripts."""

import asyncio
import json
from typing import Any, Dict, List, Optional

import structlog

from sentinelle.agents.base import BaseAgent
from sentinelle.agents.collecteur.schemas import ScrapedDocument
from sentinelle.agents.htr.pipeline import DocumentTranscription, HTRPipeline
from sentinelle.core.mlx_client import MLXClient
from sentinelle.core.state import HTRResult

logger = structlog.get_logger(__name__)


class HTRAgent(BaseAgent):
    """
    Agent HTR - Handwritten Text Recognition.

    Transcribes manuscript images using TrOCR model with:
    - Line segmentation
    - Character recognition
    - Confidence scoring
    - Human review flagging for low-confidence results
    """

    def __init__(
        self,
        llm_client: MLXClient,
        config: Dict[str, Any],
    ):
        """
        Initialize HTR Agent.

        Args:
            llm_client: MLX LLM client
            config: Agent configuration from agents.yaml
        """
        super().__init__(llm_client, config)
        self.agent_name = "HTR"

        # Initialize HTR pipeline
        htr_config = config.get("htr", {})
        self.pipeline = HTRPipeline(
            model_name=htr_config.get(
                "trocr_model",
                "Riksarkivet/trocr-base-handwritten-hist-swe-2",
            ),
            confidence_threshold=htr_config.get("confidence_threshold", 0.75),
        )
        self.confidence_threshold = htr_config.get("confidence_threshold", 0.75)

        logger.info(
            "HTR Agent initialized",
            model=htr_config.get("trocr_model"),
            threshold=self.confidence_threshold,
        )

    async def load_models(self) -> None:
        """Load TrOCR model and processor."""
        await self.pipeline.load_models()

    async def process(
        self, scraped_documents: List[ScrapedDocument]
    ) -> List[HTRResult]:
        """
        Execute HTR workflow using ReAct loop.

        Args:
            scraped_documents: List of ScrapedDocument objects from Collecteur

        Returns:
            List of HTRResult objects ready for NER
        """
        # Load models if not already loaded
        if self.pipeline.model is None:
            await self.load_models()

        task = f"""Process {len(scraped_documents)} document images for handwritten text recognition.

Documents to process:
{json.dumps([{'id': d.document_id, 'title': d.title, 'images': len(d.image_urls)} for d in scraped_documents], indent=2)}

Objectives:
1. For each document image: segment into lines and recognize text using TrOCR
2. Calculate confidence scores
3. Flag documents with confidence < {self.confidence_threshold} for human review
4. Return transcription results ready for NER processing"""

        context = {
            "documents": scraped_documents,
            "htr_results": [],
            "errors": [],
            "previous_observations": [],
        }

        max_iterations = self.config.get("htr", {}).get("max_react_iterations", 3)
        await self._react_loop(task, context, max_iterations)

        return context.get("htr_results", [])

    async def _decide_action(self, context: Dict[str, Any], thought: str) -> str:
        """Decide next HTR action."""
        documents_processed = len(context.get("htr_results", []))
        total_documents = len(context.get("documents", []))

        if documents_processed < total_documents:
            return "transcribe_images"
        else:
            return "complete"

    async def _execute_action(
        self, action: str, context: Dict[str, Any]
    ) -> str:
        """Execute HTR action."""
        if action == "transcribe_images":
            return await self._transcribe_images(context)
        elif action == "complete":
            return f"HTR complete. Processed {len(context.get('htr_results', []))} documents."
        else:
            return f"Unknown action: {action}"

    async def _transcribe_images(self, context: Dict[str, Any]) -> str:
        """Transcribe all document images."""
        try:
            documents = context.get("documents", [])
            logger.info("Starting image transcription", num_documents=len(documents))

            for doc in documents:
                htr_result = await self._transcribe_document(doc)
                if htr_result:
                    context["htr_results"].append(htr_result)

            return f"Transcribed {len(context.get('htr_results', []))} documents. {sum(1 for r in context.get('htr_results', []) if r.needs_review)} require review."

        except Exception as e:
            error_msg = f"Error transcribing images: {str(e)}"
            logger.error(error_msg)
            context["errors"].append(error_msg)
            return error_msg

    async def _transcribe_document(
        self, document: ScrapedDocument
    ) -> Optional[HTRResult]:
        """
        Transcribe all images in a document.

        Args:
            document: ScrapedDocument with image URLs

        Returns:
            HTRResult object or None if processing fails
        """
        try:
            logger.info("Transcribing document", doc_id=document.document_id)

            # For simplicity, we'll download and process images
            # In production, you'd download them to a local cache first
            transcriptions = []
            confidences = []

            for image_url in document.image_urls:
                try:
                    # Process image through pipeline
                    # Note: In real implementation, download image from URL first
                    transcription = await self._transcribe_image_url(image_url)
                    if transcription:
                        transcriptions.append(transcription.full_text)
                        confidences.append(transcription.avg_confidence)
                except Exception as e:
                    logger.warning(
                        "Failed to transcribe image",
                        url=image_url,
                        error=str(e),
                    )
                    continue

            if not transcriptions:
                logger.warning("No transcriptions generated", doc_id=document.document_id)
                return None

            # Combine transcriptions and calculate average confidence
            full_text = "\n\n".join(transcriptions)
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

            # Create HTRResult
            result = HTRResult(
                document_id=document.document_id,
                image_paths=document.image_urls,
                transcription=full_text,
                confidence_score=avg_confidence,
                segmented_lines=len(transcriptions),
                needs_review=avg_confidence < self.confidence_threshold,
                human_corrected=False,
                corrected_transcription=None,
            )

            logger.info(
                "Document transcribed",
                doc_id=document.document_id,
                confidence=avg_confidence,
                needs_review=result.needs_review,
            )

            return result

        except Exception as e:
            logger.error(
                "Error transcribing document",
                doc_id=document.document_id,
                error=str(e),
            )
            return None

    async def _transcribe_image_url(self, image_url: str) -> Optional[DocumentTranscription]:
        """
        Transcribe a single image from URL.

        Note: This is simplified. In production, download to local cache first.

        Args:
            image_url: URL to image

        Returns:
            DocumentTranscription or None
        """
        # Placeholder: in production, download image first
        # For now, we return a mock transcription
        logger.info("Processing image", url=image_url)

        # This would actually call:
        # image = download_image(image_url)
        # result = await pipeline.process_image(local_path)
        # return result

        # Mock result for demonstration
        return None  # Real implementation would process actual images
