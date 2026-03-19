"""CLI entry-point built with Typer."""

from __future__ import annotations

import logging
import sys

import typer
from rich.console import Console
from rich.logging import RichHandler

from wptom.models import ConversionRequest, ConversionResult
from wptom.pipeline import run

app = typer.Typer(help="wptom — Web Page To Markdown", no_args_is_help=True)
console = Console()


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(message)s",
        handlers=[RichHandler(rich_tracebacks=True, console=console)],
    )


@app.command()
def convert(
    url: str = typer.Argument(..., help="Source URL to convert"),
    repo_name: str = typer.Option(..., "--repo", "-r", help="GitHub repository name"),
    target_lang: str = typer.Option("fr", "--lang", "-l", help="Target language (ISO 639-1)"),
    private: bool = typer.Option(False, "--private", "-p", help="Create a private repository"),
    dry_run: bool = typer.Option(False, "--dry-run", "-d", help="Generate locally without pushing to GitHub"),
    log_level: str = typer.Option("INFO", "--log-level", help="Log level"),
) -> None:
    """Extract a web page, convert to Markdown and publish to GitHub."""
    _setup_logging(log_level)

    request = ConversionRequest(
        url=url,
        repo_name=repo_name,
        target_lang=target_lang,
        private=private,
        dry_run=dry_run,
    )

    try:
        result: ConversionResult = run(request)
        console.print(f"\n[bold green]✓[/] {result.message}")
        if result.repo_url:
            console.print(f"  Repository: {result.repo_url}")
        if result.local_path:
            console.print(f"  Local path: {result.local_path}")
    except Exception as exc:
        console.print(f"\n[bold red]✗[/] {exc}")
        raise typer.Exit(code=1) from exc


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="Bind address"),
    port: int = typer.Option(8000, help="Bind port"),
    log_level: str = typer.Option("info", help="Log level"),
) -> None:
    """Start the FastAPI server."""
    import uvicorn

    uvicorn.run("wptom.api:app", host=host, port=port, log_level=log_level.lower())


if __name__ == "__main__":
    app()
