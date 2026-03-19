"""Orchestrate the full extraction → publish pipeline."""

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any, Generator

from wptom.config import get_settings
from wptom.converter import html_to_markdown
from wptom.github_publisher import create_repo, push_directory
from wptom.images import download_images, rewrite_links_in_markdown
from wptom.models import ConversionRequest, ConversionResult
from wptom.scraper import scrape
from wptom.translator import translate_markdown

logger = logging.getLogger(__name__)


def run(request: ConversionRequest) -> ConversionResult:
    """Execute the full pipeline (no streaming). Returns final result."""
    result: ConversionResult | None = None
    for event in run_with_progress(request):
        if event["type"] == "done":
            result = ConversionResult(**event["data"])
    if result is None:
        raise RuntimeError("Pipeline did not produce a result")
    return result


def run_with_progress(request: ConversionRequest) -> Generator[dict[str, Any], None, None]:
    """Execute the pipeline, yielding SSE events at each step.

    Event types
    -----------
    step     — ``{"step": "<name>"}`` when a step starts
    preview  — ``{"markdown": "..."}`` with the generated content
    done     — ``{...ConversionResult fields...}``
    """
    url = str(request.url)

    # 1. Scrape
    yield {"type": "step", "data": {"step": "scrape"}}
    title, clean_html = scrape(url)

    # 2. Prepare output directory
    work_dir = Path(tempfile.mkdtemp(prefix="wptom_"))

    try:
        # 3. Download images
        yield {"type": "step", "data": {"step": "images"}}
        html_with_local_images = download_images(clean_html, url, work_dir)

        # 4. Convert to Markdown
        yield {"type": "step", "data": {"step": "convert"}}
        markdown = html_to_markdown(html_with_local_images, title=title)

        # 5. Rewrite links
        yield {"type": "step", "data": {"step": "links"}}
        markdown = rewrite_links_in_markdown(markdown, url)

        # 6. Translate
        yield {"type": "step", "data": {"step": "translate"}}
        markdown = translate_markdown(markdown, target_lang=request.target_lang)

        # Send preview (include work_dir so the UI can load images)
        yield {"type": "preview", "data": {"markdown": markdown, "work_dir": str(work_dir)}}

        # 7. Write files
        yield {"type": "step", "data": {"step": "write"}}
        _write_output(work_dir, title, markdown, url, request)

        # 8. Publish
        if request.dry_run:
            yield {
                "type": "done",
                "data": {
                    "repo_url": None,
                    "local_path": str(work_dir),
                    "message": f"Dry-run complete. Files in {work_dir}",
                    "dry_run": True,
                },
            }
            return

        yield {"type": "step", "data": {"step": "publish"}}
        github_token = request.github_token or get_settings().github_token
        clone_url = create_repo(
            request.repo_name,
            private=request.private,
            description=f"Documentation imported from {url} by wptom",
            github_token=github_token,
        )
        repo_url = push_directory(clone_url, work_dir, github_token=github_token)

        yield {
            "type": "done",
            "data": {
                "repo_url": repo_url,
                "local_path": str(work_dir),
                "message": f"Published to {repo_url}",
                "dry_run": False,
            },
        }
    except Exception:
        if not request.dry_run:
            shutil.rmtree(work_dir, ignore_errors=True)
        raise


def _write_output(
    work_dir: Path,
    title: str,
    markdown: str,
    source_url: str,
    request: ConversionRequest,
) -> None:
    """Write the final files into *work_dir*."""
    # Main document
    (work_dir / "README.md").write_text(markdown, encoding="utf-8")

    # Metadata
    meta = (
        f"---\n"
        f"source: {source_url}\n"
        f"title: {title}\n"
        f"language: {request.target_lang}\n"
        f"generated_by: wptom\n"
        f"---\n"
    )
    (work_dir / "META.md").write_text(meta, encoding="utf-8")

    # .gitignore for generated repo
    (work_dir / ".gitignore").write_text("# wptom generated repo\n", encoding="utf-8")

    logger.info("Wrote README.md, META.md to %s", work_dir)
