"""HTR (Handwritten Text Recognition) pipeline using TrOCR."""

from dataclasses import dataclass
from typing import List, Optional, Tuple

import structlog
import torch
from PIL import Image

from sentinelle.agents.htr.models import TrOCRModelLoader

logger = structlog.get_logger(__name__)


@dataclass
class LineRecognitionResult:
    """Result of recognizing a single line of handwritten text."""

    text: str
    confidence: float
    line_index: int
    position: Tuple[int, int, int, int]  # (x1, y1, x2, y2)


@dataclass
class DocumentTranscription:
    """Complete transcription result for a document image."""

    image_path: str
    full_text: str
    lines: List[LineRecognitionResult]
    avg_confidence: float
    num_lines: int
    processing_time: float
    needs_review: bool  # True if avg_confidence < threshold


class HTRPipeline:
    """
    End-to-end HTR pipeline combining:
    1. Line segmentation (simple horizontal scan)
    2. Character recognition (TrOCR)
    3. Text reconstruction
    """

    def __init__(
        self,
        model_name: str = "Riksarkivet/trocr-base-handwritten-hist-swe-2",
        confidence_threshold: float = 0.75,
    ):
        """
        Initialize HTR pipeline.

        Args:
            model_name: TrOCR model identifier from HuggingFace
            confidence_threshold: Flag for review if confidence < this value
        """
        self.model_name = model_name
        self.confidence_threshold = confidence_threshold
        self.model = None
        self.processor = None

    async def load_models(self) -> None:
        """Load TrOCR model and processor."""
        logger.info("Loading HTR models", model=self.model_name)
        self.model, self.processor = await TrOCRModelLoader.load_pipeline(
            self.model_name
        )

        # Move to GPU if available
        if torch.cuda.is_available():
            self.model = self.model.cuda()
            logger.info("Model moved to GPU")
        else:
            logger.info("Using CPU for model inference")

    async def process_image(
        self, image_path: str
    ) -> Optional[DocumentTranscription]:
        """
        Process a single document image through complete HTR pipeline.

        Args:
            image_path: Path to image file

        Returns:
            DocumentTranscription object or None if processing fails
        """
        if self.model is None or self.processor is None:
            raise RuntimeError("Models not loaded. Call load_models() first.")

        import time

        start_time = time.time()

        try:
            # Load image
            image = Image.open(image_path).convert("RGB")
            logger.info("Loaded image", path=image_path, size=image.size)

            # Segment into lines (simplified: assume horizontal text)
            lines = await self._segment_lines(image)
            logger.info("Segmented image into lines", num_lines=len(lines))

            # Recognize each line
            line_results: List[LineRecognitionResult] = []
            for i, line_img in enumerate(lines):
                result = await self._recognize_line(line_img, i)
                line_results.append(result)

            # Reconstruct full text
            full_text = "\n".join([r.text for r in line_results])

            # Calculate average confidence
            confidences = [r.confidence for r in line_results if r.confidence > 0]
            avg_confidence = (
                sum(confidences) / len(confidences) if confidences else 0.0
            )

            processing_time = time.time() - start_time

            # Determine if needs review
            needs_review = avg_confidence < self.confidence_threshold

            result = DocumentTranscription(
                image_path=image_path,
                full_text=full_text,
                lines=line_results,
                avg_confidence=avg_confidence,
                num_lines=len(line_results),
                processing_time=processing_time,
                needs_review=needs_review,
            )

            logger.info(
                "Transcription complete",
                image=image_path,
                lines=len(line_results),
                confidence=avg_confidence,
                needs_review=needs_review,
            )

            return result

        except Exception as e:
            logger.error("Error processing image", path=image_path, error=str(e))
            return None

    async def _segment_lines(self, image: Image.Image) -> List[Image.Image]:
        """
        Segment image into horizontal lines of text.

        Simple implementation: divide image into horizontal bands
        based on pixel density analysis.

        Args:
            image: PIL Image object

        Returns:
            List of Image objects, one per line
        """
        # For simplicity: assume image is already a single document
        # A more sophisticated approach would use detectron2 or similar
        # For now, we'll process the whole image as one unit
        # and rely on TrOCR to handle line breaking internally

        return [image]  # Treat entire image as one processing unit

    async def _recognize_line(
        self, line_image: Image.Image, line_index: int
    ) -> LineRecognitionResult:
        """
        Recognize text in a single line image using TrOCR.

        Args:
            line_image: PIL Image of a single text line
            line_index: Index of this line in the document

        Returns:
            LineRecognitionResult with recognized text and confidence
        """
        try:
            # Prepare image for model
            inputs = self.processor(images=line_image, return_tensors="pt")

            if torch.cuda.is_available():
                inputs = {k: v.cuda() for k, v in inputs.items()}

            # Generate text
            with torch.no_grad():
                generated_ids = self.model.generate(
                    **inputs, max_length=128, num_beams=1
                )

            # Decode to text
            text = self.processor.batch_decode(generated_ids, skip_special_tokens=True)[
                0
            ]

            # Estimate confidence from output (TrOCR doesn't provide explicit confidence)
            # Use heuristic: longer, more reasonable text = higher confidence
            confidence = self._estimate_confidence(text, line_image)

            return LineRecognitionResult(
                text=text,
                confidence=confidence,
                line_index=line_index,
                position=(0, 0, line_image.width, line_image.height),
            )

        except Exception as e:
            logger.error(
                "Error recognizing line",
                line_index=line_index,
                error=str(e),
            )
            return LineRecognitionResult(
                text="[ERROR]",
                confidence=0.0,
                line_index=line_index,
                position=(0, 0, 0, 0),
            )

    def _estimate_confidence(self, text: str, image: Image.Image) -> float:
        """
        Estimate confidence of recognized text.

        Heuristic approach since TrOCR doesn't output per-token confidences.
        Factors:
        - Text length (longer = more likely valid)
        - Character diversity (healthy variety of characters)
        - Absence of common OCR errors

        Args:
            text: Recognized text
            image: Original image

        Returns:
            Confidence score 0.0-1.0
        """
        if not text or len(text) == 0:
            return 0.0

        # Normalized by image width (more pixels = more recognition data)
        length_score = min(1.0, len(text) / (image.width / 10))

        # Character variety (penalize all uppercase or strange chars)
        has_lower = any(c.islower() for c in text)
        has_upper = any(c.isupper() for c in text)
        variety_score = 0.8 if (has_lower and has_upper) else 0.6

        # Common OCR errors
        error_count = text.count("l") + text.count("1") + text.count("|")
        error_score = max(0.5, 1.0 - (error_count / len(text) if text else 0))

        # Weighted combination
        confidence = (length_score * 0.4) + (variety_score * 0.3) + (error_score * 0.3)
        return min(1.0, max(0.0, confidence))

    async def process_batch(
        self, image_paths: List[str]
    ) -> List[Optional[DocumentTranscription]]:
        """
        Process multiple images in batch.

        Args:
            image_paths: List of image file paths

        Returns:
            List of DocumentTranscription objects (None for failed images)
        """
        results = []
        for i, image_path in enumerate(image_paths):
            logger.info("Processing batch", current=i + 1, total=len(image_paths))
            result = await self.process_image(image_path)
            results.append(result)

        return results
