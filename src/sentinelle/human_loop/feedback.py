"""Feedback collection for active learning."""

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import structlog

logger = structlog.get_logger(__name__)


@dataclass
class HTRFeedback:
    """Feedback on HTR (Handwritten Text Recognition) result."""

    document_id: str
    original_transcription: str
    corrected_transcription: str
    confidence_before: float
    correction_timestamp: datetime
    correction_notes: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for storage."""
        data = asdict(self)
        data["correction_timestamp"] = self.correction_timestamp.isoformat()
        return data


@dataclass
class NERFeedback:
    """Feedback on NER (Named Entity Recognition) result."""

    document_id: str
    entity_text: str
    original_type: str
    corrected_type: Optional[str]
    action: str  # "correct_type", "delete", "comment"
    confidence_before: float
    correction_timestamp: datetime
    correction_notes: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for storage."""
        data = asdict(self)
        data["correction_timestamp"] = self.correction_timestamp.isoformat()
        return data


class FeedbackCollector:
    """Collect and persist human feedback for active learning."""

    def __init__(self, feedback_dir: str = "data/human_feedback"):
        """
        Initialize feedback collector.

        Args:
            feedback_dir: Directory to store feedback files
        """
        self.feedback_dir = Path(feedback_dir)
        self.feedback_dir.mkdir(parents=True, exist_ok=True)
        self.htr_feedback: List[HTRFeedback] = []
        self.ner_feedback: List[NERFeedback] = []

        logger.info("FeedbackCollector initialized", directory=str(self.feedback_dir))

    def add_htr_correction(
        self,
        document_id: str,
        original_transcription: str,
        corrected_transcription: str,
        confidence_before: float,
        notes: Optional[str] = None,
    ) -> HTRFeedback:
        """
        Record HTR correction.

        Args:
            document_id: Document ID
            original_transcription: Original HTR output
            corrected_transcription: Human-corrected version
            confidence_before: Original confidence score
            notes: Optional correction notes

        Returns:
            HTRFeedback object
        """
        feedback = HTRFeedback(
            document_id=document_id,
            original_transcription=original_transcription,
            corrected_transcription=corrected_transcription,
            confidence_before=confidence_before,
            correction_timestamp=datetime.utcnow(),
            correction_notes=notes,
        )

        self.htr_feedback.append(feedback)

        logger.info(
            "HTR correction recorded",
            doc_id=document_id,
            confidence=confidence_before,
        )

        return feedback

    def add_ner_correction(
        self,
        document_id: str,
        entity_text: str,
        original_type: str,
        corrected_type: Optional[str],
        action: str,
        confidence_before: float,
        notes: Optional[str] = None,
    ) -> NERFeedback:
        """
        Record NER correction.

        Args:
            document_id: Document ID
            entity_text: Entity text
            original_type: Original NER type
            corrected_type: Corrected type (or None if deleted)
            action: Action taken ("correct_type", "delete", "comment")
            confidence_before: Original confidence score
            notes: Optional correction notes

        Returns:
            NERFeedback object
        """
        feedback = NERFeedback(
            document_id=document_id,
            entity_text=entity_text,
            original_type=original_type,
            corrected_type=corrected_type,
            action=action,
            confidence_before=confidence_before,
            correction_timestamp=datetime.utcnow(),
            correction_notes=notes,
        )

        self.ner_feedback.append(feedback)

        logger.info(
            "NER correction recorded",
            doc_id=document_id,
            entity=entity_text,
            action=action,
        )

        return feedback

    async def save_feedback(self) -> None:
        """Save collected feedback to disk."""
        timestamp = datetime.utcnow().isoformat()

        # Save HTR feedback
        if self.htr_feedback:
            htr_file = self.feedback_dir / f"htr_feedback_{timestamp}.jsonl"
            with open(htr_file, "w") as f:
                for feedback in self.htr_feedback:
                    f.write(json.dumps(feedback.to_dict()) + "\n")

            logger.info("HTR feedback saved", file=str(htr_file), count=len(self.htr_feedback))

        # Save NER feedback
        if self.ner_feedback:
            ner_file = self.feedback_dir / f"ner_feedback_{timestamp}.jsonl"
            with open(ner_file, "w") as f:
                for feedback in self.ner_feedback:
                    f.write(json.dumps(feedback.to_dict()) + "\n")

            logger.info("NER feedback saved", file=str(ner_file), count=len(self.ner_feedback))

    async def load_feedback(self, feedback_file: str) -> List[dict]:
        """
        Load feedback from file for analysis.

        Args:
            feedback_file: Path to feedback JSONL file

        Returns:
            List of feedback dictionaries
        """
        try:
            feedback_list = []
            with open(feedback_file, "r") as f:
                for line in f:
                    if line.strip():
                        feedback_list.append(json.loads(line))

            logger.info("Feedback loaded", file=feedback_file, count=len(feedback_list))
            return feedback_list

        except FileNotFoundError:
            logger.error("Feedback file not found", file=feedback_file)
            return []

    def get_correction_summary(self) -> dict:
        """
        Get summary of corrections made.

        Returns:
            Dictionary with correction statistics
        """
        return {
            "htr_corrections": len(self.htr_feedback),
            "ner_corrections": len(self.ner_feedback),
            "total_corrections": len(self.htr_feedback) + len(self.ner_feedback),
            "avg_htr_confidence_before": (
                sum(f.confidence_before for f in self.htr_feedback) / len(self.htr_feedback)
                if self.htr_feedback
                else 0.0
            ),
            "avg_ner_confidence_before": (
                sum(f.confidence_before for f in self.ner_feedback) / len(self.ner_feedback)
                if self.ner_feedback
                else 0.0
            ),
        }

    def clear_feedback(self) -> None:
        """Clear in-memory feedback (doesn't affect saved files)."""
        self.htr_feedback.clear()
        self.ner_feedback.clear()
        logger.info("In-memory feedback cleared")
