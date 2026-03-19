"""Pydantic models shared across modules."""

from __future__ import annotations

from pydantic import BaseModel, HttpUrl


class ConversionRequest(BaseModel):
    """Input payload for a conversion job."""

    url: HttpUrl
    target_lang: str = "fr"
    repo_name: str
    github_token: str = ""
    private: bool = False
    dry_run: bool = False


class ConversionResult(BaseModel):
    """Output payload after a successful conversion."""

    repo_url: str | None = None
    local_path: str | None = None
    message: str = ""
