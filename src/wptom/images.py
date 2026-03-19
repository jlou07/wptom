"""Download images referenced in HTML content and rewrite paths."""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from wptom.config import get_settings, is_safe_url

logger = logging.getLogger(__name__)

_ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".ico"}


def _safe_filename(url: str) -> str:
    """Derive a deterministic, filesystem-safe filename from *url*."""
    parsed = urlparse(url)
    ext = Path(parsed.path).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        # Try to guess from content-type later; default to .png
        ext = ".png"
    digest = hashlib.sha256(url.encode()).hexdigest()[:12]
    return f"{digest}{ext}"


def _resolve_best_src(img: Tag, base_url: str) -> str | None:
    """Pick the best image URL from an ``<img>`` tag.

    WordPress themes often use lazy-loading attributes (``data-src``,
    ``data-lazy-src``, ``data-orig-file``) instead of or alongside ``src``.
    We prefer the highest-quality source available.
    """
    # Priority order: real src alternatives first, then standard src
    for attr in ("data-orig-file", "data-large-file", "data-lazy-src", "data-src"):
        val = img.get(attr)
        if val and not val.startswith("data:"):
            return urljoin(base_url, val)

    src = img.get("src", "")
    if src and not src.startswith("data:"):
        return urljoin(base_url, src)

    return None


def download_images(
    html: str,
    base_url: str,
    dest_dir: Path,
) -> str:
    """Download all ``<img>`` sources and rewrite *html* paths to local files.

    Parameters
    ----------
    html:
        Cleaned HTML containing ``<img>`` tags.
    base_url:
        Original page URL used to resolve relative ``src`` attributes.
    dest_dir:
        Local directory where images will be saved (created if needed).

    Returns
    -------
    str
        The *html* with ``src`` attributes rewritten to ``images/<filename>``.
    """
    settings = get_settings()
    soup = BeautifulSoup(html, "html.parser")
    images = soup.find_all("img")
    if not images:
        logger.info("No images found in content")
        return html

    images_dir = dest_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    ok_count = 0
    fail_count = 0

    with httpx.Client(
        timeout=settings.http_timeout,
        follow_redirects=True,
        headers={"User-Agent": "wptom/0.1"},
    ) as client:
        for img in images:
            absolute_url = _resolve_best_src(img, base_url)
            if not absolute_url:
                continue

            if not is_safe_url(absolute_url):
                logger.warning("Skipping image with private/internal URL: %s", absolute_url)
                continue

            filename = _safe_filename(absolute_url)
            filepath = images_dir / filename

            try:
                resp = client.get(absolute_url)
                resp.raise_for_status()

                # Fix extension based on content-type if needed
                ct = resp.headers.get("content-type", "")
                guessed_ext = mimetypes.guess_extension(ct.split(";")[0].strip())
                if guessed_ext and guessed_ext in _ALLOWED_EXTENSIONS:
                    filename = filepath.stem + guessed_ext
                    filepath = images_dir / filename

                filepath.write_bytes(resp.content)
                img["src"] = f"images/{filename}"
                ok_count += 1
                logger.debug("Downloaded image %s → %s", absolute_url, filepath)
            except Exception:
                fail_count += 1
                logger.warning("Failed to download image %s", absolute_url, exc_info=True)

    logger.info("Images: %d downloaded, %d failed out of %d total", ok_count, fail_count, len(images))
    return str(soup)


def rewrite_links_in_markdown(markdown: str, base_url: str) -> str:
    """Rewrite Markdown links: make relative links absolute, convert same-page
    anchor links to local ``#anchor`` references, and preserve local image paths."""

    # Normalise the base page URL (strip fragment/query for comparison)
    parsed_base = urlparse(base_url)
    base_page = f"{parsed_base.scheme}://{parsed_base.netloc}{parsed_base.path}".rstrip("/")

    def _rewrite(match: re.Match[str]) -> str:
        prefix = match.group(1)  # "" or "!"
        text = match.group(2)
        href = match.group(3)

        # Keep local image paths untouched (e.g. images/xxx.png)
        if prefix == "!" and not href.startswith(("http://", "https://")):
            return match.group(0)

        # Already a fragment-only link → keep as-is
        if href.startswith("#"):
            return match.group(0)

        # Make relative links absolute first
        if not href.startswith(("http://", "https://", "mailto:")):
            href = urljoin(base_url, href)

        # Convert same-page links to local anchors: .../page/#FAQ → #FAQ
        parsed = urlparse(href)
        href_page = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
        if href_page == base_page and parsed.fragment:
            return f"{prefix}[{text}](#{parsed.fragment})"

        return f"{prefix}[{text}]({href})"

    # Match both ![alt](src) and [text](href)
    return re.sub(r"(!?)\[([^\]]*)\]\(([^)]+)\)", _rewrite, markdown)
