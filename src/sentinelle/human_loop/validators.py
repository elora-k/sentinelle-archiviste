"""Rich UI validators for human-in-the-loop review points."""

from typing import List, Optional

import structlog
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from sentinelle.core.state import HTRResult, NERResult

logger = structlog.get_logger(__name__)
console = Console()


class HTRValidator:
    """Interactive validator for HTR (Handwritten Text Recognition) results."""

    def __init__(self, confidence_threshold: float = 0.75):
        """
        Initialize HTR validator.

        Args:
            confidence_threshold: Minimum confidence for auto-approval
        """
        self.confidence_threshold = confidence_threshold

    async def validate_batch(
        self, htr_results: List[HTRResult]
    ) -> List[HTRResult]:
        """
        Validate batch of HTR results.

        Args:
            htr_results: List of HTRResult objects needing review

        Returns:
            Updated HTRResult objects with human corrections
        """
        needs_review = [r for r in htr_results if r.needs_review]

        if not needs_review:
            console.print("[green]✓ All HTR results above confidence threshold[/green]")
            return htr_results

        console.print(
            f"\n[bold blue]📋 HTR Validation Required[/bold blue]"
        )
        console.print(
            f"[cyan]{len(needs_review)} transcriptions need your review[/cyan]\n"
        )

        reviewed = []
        for i, result in enumerate(needs_review, 1):
            reviewed_result = await self._validate_single(result, i, len(needs_review))
            reviewed.append(reviewed_result)

        # Merge back with auto-approved results
        final_results = [r for r in htr_results if not r.needs_review] + reviewed

        console.print(
            f"\n[green]✅ HTR validation complete: {sum(1 for r in reviewed if r.human_corrected)} corrections[/green]"
        )

        return final_results

    async def _validate_single(
        self, result: HTRResult, index: int, total: int
    ) -> HTRResult:
        """
        Validate a single HTR result with interactive review.

        Args:
            result: HTRResult to review
            index: Current item number
            total: Total items to review

        Returns:
            Updated HTRResult with human corrections
        """
        # Display header
        header = f"Transcription {index}/{total} (Confidence: {result.confidence_score:.1%})"
        console.print(Panel(header, style="blue"))

        # Display original transcription
        console.print("[bold]Transcribed Text:[/bold]")
        console.print(result.transcription)
        console.print()

        # Get user input
        console.print("[cyan]Options:[/cyan]")
        console.print("  1. Accept transcription as-is")
        console.print("  2. Edit transcription")
        console.print("  3. Mark for manual review")
        console.print("  4. Skip")

        choice = Prompt.ask(
            "[cyan]Choose option[/cyan]",
            choices=["1", "2", "3", "4"],
            default="1",
        )

        if choice == "1":
            # Accept as-is
            result.human_corrected = False
            return result

        elif choice == "2":
            # Edit transcription
            corrected_text = Prompt.ask(
                "[yellow]Enter corrected transcription[/yellow]",
                default=result.transcription,
            )
            result.corrected_transcription = corrected_text
            result.human_corrected = True
            console.print("[green]✓ Correction saved[/green]")
            return result

        elif choice == "3":
            # Mark for manual review
            console.print("[yellow]⚠️  Marked for manual archival review[/yellow]")
            result.human_corrected = True
            return result

        else:  # choice == "4"
            # Skip
            console.print("[dim]Skipped[/dim]")
            return result


class NERValidator:
    """Interactive validator for NER (Named Entity Recognition) results."""

    def __init__(self, confidence_threshold: float = 0.7):
        """
        Initialize NER validator.

        Args:
            confidence_threshold: Minimum confidence for auto-approval
        """
        self.confidence_threshold = confidence_threshold

    async def validate_batch(self, ner_results: List[NERResult]) -> List[NERResult]:
        """
        Validate batch of NER results.

        Args:
            ner_results: List of NERResult objects needing review

        Returns:
            Updated NERResult objects with human corrections
        """
        needs_review = [r for r in ner_results if r.needs_review]

        if not needs_review:
            console.print("[green]✓ All NER results above confidence threshold[/green]")
            return ner_results

        console.print(
            f"\n[bold blue]📋 NER Validation Required[/bold blue]"
        )
        console.print(
            f"[cyan]{len(needs_review)} entity extractions need your review[/cyan]\n"
        )

        reviewed = []
        for i, result in enumerate(needs_review, 1):
            reviewed_result = await self._validate_single(result, i, len(needs_review))
            reviewed.append(reviewed_result)

        # Merge back with auto-approved results
        final_results = [r for r in ner_results if not r.needs_review] + reviewed

        console.print(
            f"\n[green]✅ NER validation complete: {sum(1 for r in reviewed if r.human_corrected)} corrections[/green]"
        )

        return final_results

    async def _validate_single(
        self, result: NERResult, index: int, total: int
    ) -> NERResult:
        """
        Validate a single NER result with interactive review.

        Args:
            result: NERResult to review
            index: Current item number
            total: Total items to review

        Returns:
            Updated NERResult with human corrections
        """
        # Display header
        low_confidence = sum(1 for e in result.entities if e.confidence < self.confidence_threshold)
        header = f"Document {index}/{total} - {low_confidence} low-confidence entities"
        console.print(Panel(header, style="blue"))

        # Display entity table
        entities_table = Table(title="Extracted Entities", show_header=True)
        entities_table.add_column("Text", style="cyan")
        entities_table.add_column("Type", style="magenta")
        entities_table.add_column("Confidence", style="yellow")
        entities_table.add_column("Action", style="green")

        for entity in result.entities:
            confidence_pct = f"{entity.confidence:.1%}"
            needs_review_mark = (
                "🔍 REVIEW" if entity.confidence < self.confidence_threshold else "✓"
            )
            entities_table.add_row(
                entity.text,
                entity.type,
                confidence_pct,
                needs_review_mark,
            )

        console.print(entities_table)
        console.print()

        # Options
        console.print("[cyan]Options:[/cyan]")
        console.print("  1. Accept entities as-is")
        console.print("  2. Mark for manual archival review")
        console.print("  3. Skip")

        choice = Prompt.ask(
            "[cyan]Choose option[/cyan]",
            choices=["1", "2", "3"],
            default="1",
        )

        if choice == "1":
            result.human_corrected = False
            return result
        elif choice == "2":
            result.human_corrected = True
            console.print("[yellow]⚠️  Marked for manual archival review[/yellow]")
            return result
        else:  # choice == "3"
            console.print("[dim]Skipped[/dim]")
            return result


class InteractiveReviewer:
    """
    Main class for interactive workflow pauses.

    Handles the main review loop that interrupts workflow at HTR and NER stages.
    """

    def __init__(self):
        """Initialize interactive reviewer."""
        self.htr_validator = HTRValidator()
        self.ner_validator = NERValidator()

    async def review_htr_results(
        self, htr_results: List[HTRResult]
    ) -> List[HTRResult]:
        """
        Review HTR results and collect corrections.

        Args:
            htr_results: HTR results needing review

        Returns:
            Updated HTR results with human corrections
        """
        logger.info("Starting HTR interactive review")
        return await self.htr_validator.validate_batch(htr_results)

    async def review_ner_results(
        self, ner_results: List[NERResult]
    ) -> List[NERResult]:
        """
        Review NER results and collect corrections.

        Args:
            ner_results: NER results needing review

        Returns:
            Updated NER results with human corrections
        """
        logger.info("Starting NER interactive review")
        return await self.ner_validator.validate_batch(ner_results)


def display_workflow_summary(state: dict) -> None:
    """
    Display summary of workflow state.

    Args:
        state: Current GraphState
    """
    summary_table = Table(title="Workflow Summary", show_header=True)
    summary_table.add_column("Stage", style="cyan")
    summary_table.add_column("Count", style="magenta")
    summary_table.add_column("Status", style="green")

    summary_table.add_row(
        "Scraped Documents",
        str(len(state.get("scraped_documents", []))),
        "✓" if state.get("scraped_documents") else "—",
    )
    summary_table.add_row(
        "HTR Results",
        str(len(state.get("htr_results", []))),
        "✓" if state.get("htr_results") else "—",
    )
    summary_table.add_row(
        "NER Results",
        str(len(state.get("ner_results", []))),
        "✓" if state.get("ner_results") else "—",
    )
    summary_table.add_row(
        "Archive Matches",
        str(len(state.get("reconciliation_matches", []))),
        "✓" if state.get("reconciliation_matches") else "—",
    )

    console.print(summary_table)
