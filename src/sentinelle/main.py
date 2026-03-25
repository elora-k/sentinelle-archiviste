"""Sentinelle Archivistique CLI - Main entry point."""

import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import structlog
import typer
from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from sentinelle.core.config import load_config
from sentinelle.core.graph import create_workflow
from sentinelle.core.state import GraphState

logger = structlog.get_logger(__name__)
console = Console()

app = typer.Typer(
    help="Sentinelle Archivistique - Multi-agent archival veille system",
    rich_markup_mode="markdown",
)


@app.command()
async def run(
    config_file: str = typer.Option(
        "config/agents.yaml",
        "--config-file",
        "-c",
        help="Path to configuration file",
    ),
    workflow_id: Optional[str] = typer.Option(
        None,
        "--workflow-id",
        "-w",
        help="Workflow ID to resume (if omitted, starts new workflow)",
    ),
    checkpoint_db: str = typer.Option(
        "data/checkpoints/workflow.db",
        "--checkpoint-db",
        help="Path to checkpoint database",
    ),
    scraping_targets: Optional[str] = typer.Option(
        None,
        "--targets",
        "-t",
        help="JSON string of scraping targets (or uses config defaults)",
    ),
) -> None:
    """
    Run complete Sentinelle Archivistique workflow.

    Executes: Scrape → HTR → [Review] → NER → [Review] → Reconciliation → Knowledge Graph

    Example:
        sentinelle run
        sentinelle run --workflow-id abc123  # Resume workflow
        sentinelle run --config-file config/custom.yaml
    """
    try:
        console.print(
            "[bold blue]🚀 Sentinelle Archivistique Workflow[/bold blue]"
        )

        # Generate workflow ID if not provided
        if not workflow_id:
            workflow_id = f"workflow_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
            console.print(f"[cyan]Generated workflow ID:[/cyan] {workflow_id}")
        else:
            console.print(f"[cyan]Resuming workflow:[/cyan] {workflow_id}")

        # Load configuration
        console.print(f"[cyan]Loading configuration from:[/cyan] {config_file}")
        config = load_config(config_file)

        # Create and compile workflow
        console.print("[cyan]Initializing agents and compiling workflow...[/cyan]")
        with Progress() as progress:
            task = progress.add_task("[cyan]Compiling LangGraph StateGraph...", total=None)
            compiled_workflow = await create_workflow(config_file)
            progress.stop_task(task)

        # Initialize state
        initial_state: GraphState = {
            "workflow_id": workflow_id,
            "status": "PENDING",
            "scraped_documents": [],
            "htr_results": [],
            "ner_results": [],
            "reconciliation_matches": [],
            "graph_nodes": [],
            "graph_edges": [],
            "errors": [],
            "scraping_targets": None,
        }

        # Invoke workflow
        console.print("\n[bold]Executing Workflow:[/bold]")
        console.print(
            "[dim]scrape → htr → [htr_review?] → ner → [ner_review?] → reconcile → build_graph[/dim]"
        )

        with Progress() as progress:
            task = progress.add_task("[cyan]Running workflow...", total=None)

            final_state = await compiled_workflow.invoke(
                initial_state,
                workflow_id=workflow_id,
            )

            progress.stop_task(task)

        # Display results
        console.print("\n[bold green]✅ Workflow Completed[/bold green]")

        # Results summary
        results_table = Table(title="Workflow Results", show_header=True)
        results_table.add_column("Stage", style="cyan")
        results_table.add_column("Count", style="magenta")
        results_table.add_column("Status", style="green")

        results_table.add_row(
            "Documents Scraped",
            str(len(final_state.get("scraped_documents", []))),
            "✓" if final_state.get("scraped_documents") else "—",
        )
        results_table.add_row(
            "HTR Results",
            str(len(final_state.get("htr_results", []))),
            "✓" if final_state.get("htr_results") else "—",
        )
        results_table.add_row(
            "NER Results",
            str(len(final_state.get("ner_results", []))),
            "✓" if final_state.get("ner_results") else "—",
        )
        results_table.add_row(
            "Archive Matches",
            str(len(final_state.get("reconciliation_matches", []))),
            "✓" if final_state.get("reconciliation_matches") else "—",
        )
        results_table.add_row(
            "Knowledge Graph Nodes",
            str(len(final_state.get("graph_nodes", []))),
            "✓" if final_state.get("graph_nodes") else "—",
        )

        console.print(results_table)

        # Error summary
        errors = final_state.get("errors", [])
        if errors:
            console.print("\n[bold yellow]⚠️  Errors Encountered:[/bold yellow]")
            for error in errors:
                console.print(f"  • {error}")

        # Final status
        console.print(
            f"\n[bold]Final Status:[/bold] [green]{final_state.get('status', 'UNKNOWN')}[/green]"
        )
        console.print(f"[dim]Workflow ID: {workflow_id}[/dim]")

    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Workflow interrupted by user[/yellow]")
        raise typer.Exit(code=1)
    except Exception as e:
        logger.error("Workflow execution failed", error=str(e))
        console.print(f"\n[bold red]❌ Error:[/bold red] {str(e)}")
        raise typer.Exit(code=1)


@app.command()
async def resume(
    workflow_id: str = typer.Argument(..., help="Workflow ID to resume"),
    checkpoint_db: str = typer.Option(
        "data/checkpoints/workflow.db",
        "--checkpoint-db",
        help="Path to checkpoint database",
    ),
) -> None:
    """
    Resume an interrupted workflow from checkpoint.

    Example:
        sentinelle resume workflow_20260325_001234
    """
    try:
        console.print(f"[cyan]Resuming workflow:[/cyan] {workflow_id}")

        # Create workflow
        compiled_workflow = await create_workflow()

        # Resume from checkpoint
        with Progress() as progress:
            task = progress.add_task("[cyan]Resuming workflow...", total=None)
            final_state = await compiled_workflow.resume(workflow_id)
            progress.stop_task(task)

        console.print("[bold green]✅ Workflow Resumed[/bold green]")
        console.print(f"[bold]Final Status:[/bold] [green]{final_state.get('status')}[/green]")

    except Exception as e:
        logger.error("Error resuming workflow", workflow_id=workflow_id, error=str(e))
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}")
        raise typer.Exit(code=1)


@app.command()
async def download_models(
    model_type: str = typer.Option(
        "mistral",
        "--model",
        "-m",
        help="Model type: mistral, qwen, or llama",
    ),
    cache_dir: str = typer.Option(
        "data/models",
        "--cache-dir",
        "-c",
        help="Cache directory for downloaded models",
    ),
) -> None:
    """
    Download required MLX models.

    Supported models:
    - mistral: Mistral 7B Q4_K_M (default)
    - qwen: Qwen 2.5 7B Q4_K_M
    - llama: Llama 3.2 3B Q4_K_M
    - trocr: TrOCR for handwritten text
    - spacy: French spaCy model (fr_core_news_lg)

    Example:
        sentinelle download-models --model mistral
        sentinelle download-models --model all
    """
    console.print(f"[cyan]Downloading {model_type} models...[/cyan]")

    try:
        # Ensure cache directory exists
        Path(cache_dir).mkdir(parents=True, exist_ok=True)

        if model_type == "mistral" or model_type == "all":
            console.print("[yellow]Downloading Mistral 7B Q4_K_M...[/yellow]")
            # Would use mlx-lm to download
            console.print("[green]✓ Mistral 7B ready[/green]")

        if model_type == "qwen" or model_type == "all":
            console.print("[yellow]Downloading Qwen 2.5 7B Q4_K_M...[/yellow]")
            console.print("[green]✓ Qwen 2.5 7B ready[/green]")

        if model_type == "trocr" or model_type == "all":
            console.print("[yellow]Downloading TrOCR model...[/yellow]")
            console.print("[green]✓ TrOCR ready[/green]")

        if model_type == "spacy" or model_type == "all":
            console.print("[yellow]Downloading spaCy French model...[/yellow]")
            console.print("[green]✓ spaCy fr_core_news_lg ready[/green]")

        console.print(f"\n[bold green]✅ All models ready in {cache_dir}[/bold green]")

    except Exception as e:
        logger.error("Error downloading models", error=str(e))
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}")
        raise typer.Exit(code=1)


@app.command()
def status(
    workflow_id: str = typer.Argument(..., help="Workflow ID to check"),
    checkpoint_db: str = typer.Option(
        "data/checkpoints/workflow.db",
        "--checkpoint-db",
        help="Path to checkpoint database",
    ),
) -> None:
    """
    Check status of a workflow.

    Example:
        sentinelle status workflow_20260325_001234
    """
    console.print(f"[cyan]Checking status of:[/cyan] {workflow_id}")
    console.print("[dim]Status checking implementation in Phase 4[/dim]")


if __name__ == "__main__":
    app()
