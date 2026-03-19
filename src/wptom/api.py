"""FastAPI application with web UI and SSE progress streaming."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Generator

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import StreamingResponse

from wptom.config import get_settings
from wptom.models import ConversionRequest, ConversionResult
from wptom.pipeline import run_with_progress

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="wptom",
    description="Web Page To Markdown — extract, convert, translate and publish.",
    version="0.1.0",
)


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    """Serve the main UI."""
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/convert/stream")
def convert_stream(request: ConversionRequest) -> StreamingResponse:
    """SSE endpoint — streams progress events while running the pipeline.

    Accepts a JSON body with the conversion parameters including github_token.
    The token is passed per-request through the pipeline, never stored globally.
    """

    def event_stream() -> Generator[str, None, None]:
        try:
            for event in run_with_progress(request):
                kind = event["type"]
                payload = json.dumps(event["data"], ensure_ascii=False)
                yield f"event: {kind}\ndata: {payload}\n\n"
        except Exception as exc:
            logger.exception("Pipeline failed")
            payload = json.dumps({"error": str(exc)}, ensure_ascii=False)
            yield f"event: error_msg\ndata: {payload}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/convert", response_model=ConversionResult)
def convert_post(request: ConversionRequest) -> ConversionResult:
    """JSON API endpoint (backwards-compatible)."""
    from wptom.pipeline import run
    try:
        return run(request)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Pipeline failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/files/{path:path}")
def serve_file(path: str, work_dir: str = Query(...)) -> FileResponse:
    """Serve a file from a pipeline work directory (images, etc.)."""
    import tempfile as _tmp
    from pathlib import PurePosixPath
    # work_dir must be under the system temp directory (created by pipeline)
    if not str(Path(work_dir).resolve()).startswith(str(Path(_tmp.gettempdir()).resolve())):
        raise HTTPException(status_code=403, detail="Access denied")
    # Validate: path must be relative, no .., must be inside work_dir
    clean = PurePosixPath(path)
    if clean.is_absolute() or ".." in clean.parts:
        raise HTTPException(status_code=400, detail="Invalid path")
    full = Path(work_dir) / clean
    if not full.exists() or not full.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    # Security: ensure resolved path is truly inside work_dir
    if not str(full.resolve()).startswith(str(Path(work_dir).resolve())):
        raise HTTPException(status_code=403, detail="Access denied")
    return FileResponse(full)


@app.get("/health")
def health() -> dict[str, str]:
    """Simple health check."""
    return {"status": "ok"}
