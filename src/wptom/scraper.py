"""Download a web page and extract its main content."""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup, Tag
from readability import Document
from tenacity import retry, stop_after_attempt, wait_exponential

from wptom.config import get_settings, is_safe_url

logger = logging.getLogger(__name__)

# CSS selectors for main content containers (tried in order).
_CONTENT_SELECTORS = [
    "[class*=entry-content]",
    "[class*=post-content]",
    "[class*=article-content]",
    "[class*=article-body]",
    "[class*=page-content]",
    "article",
    "[role=main]",
    "main",
]

_NOISE_TAGS = ["script", "style", "noscript", "iframe", "nav", "footer"]


def _check_robots_txt(url: str, user_agent: str = "*") -> bool:
    """Return True if robots.txt allows fetching *url*."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    try:
        rp.set_url(robots_url)
        rp.read()
        return rp.can_fetch(user_agent, url)
    except Exception:
        # If robots.txt is unreachable, default to allowed.
        logger.debug("Could not fetch robots.txt for %s — assuming allowed", robots_url)
        return True


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
def _download(url: str) -> str:
    """Download *url* and return the raw HTML."""
    settings = get_settings()
    with httpx.Client(
        timeout=settings.http_timeout,
        follow_redirects=True,
        headers={"User-Agent": "wptom/0.1 (+https://github.com/wptom)"},
    ) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.text


def _extract_via_selectors(soup: BeautifulSoup) -> Tag | None:
    """Try common CSS selectors to locate the main content container."""
    for selector in _CONTENT_SELECTORS:
        node = soup.select_one(selector)
        if node and len(node.get_text(strip=True)) > 200:
            return node
    return None


def _clean(soup: BeautifulSoup | Tag) -> None:
    """Remove noise elements in place."""
    for tag in soup.find_all(_NOISE_TAGS):
        tag.decompose()


def scrape(url: str) -> tuple[str, str]:
    """Scrape *url* and return ``(title, clean_html)`` of the main content.

    Uses CSS-selector extraction first (preserves images reliably),
    then falls back to readability-lxml.

    Raises
    ------
    PermissionError
        If robots.txt disallows access.
    httpx.HTTPStatusError
        On HTTP errors after retries.
    """
    if not _check_robots_txt(url):
        raise PermissionError(f"robots.txt disallows fetching {url}")

    if not is_safe_url(url):
        raise ValueError("URL targets a private or internal network")

    logger.info("Downloading %s", url)
    raw_html = _download(url)

    full_soup = BeautifulSoup(raw_html, "html.parser")
    title_tag = full_soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else "Untitled"

    # ── Strategy 1: CSS-selector extraction (preserves images) ───
    content_node = _extract_via_selectors(full_soup)
    if content_node is not None:
        _clean(content_node)
        logger.info(
            "Extracted via CSS selector from '%s' (%d chars, %d images)",
            title,
            len(content_node.get_text()),
            len(content_node.find_all("img")),
        )
        return title, str(content_node)

    # ── Strategy 2: readability-lxml fallback ────────────────────
    doc = Document(raw_html)
    title = doc.title() or title
    content_html: str = doc.summary()

    soup = BeautifulSoup(content_html, "html.parser")
    _clean(soup)

    # Re-inject images that readability may have stripped
    soup = _reinject_images(full_soup, soup, url)

    logger.info("Extracted via readability from '%s' (%d chars)", title, len(str(soup)))
    return title, str(soup)


def _reinject_images(
    original: BeautifulSoup, content: BeautifulSoup, url: str
) -> BeautifulSoup:
    """Add images from the original HTML's article area that readability dropped."""
    from urllib.parse import urljoin

    # Collect srcs already present
    existing = set()
    for img in content.find_all("img"):
        src = img.get("src", "")
        if src:
            existing.add(urljoin(url, src))

    # Locate article area in original
    article = _extract_via_selectors(original) or original

    body = content.find("body") or content
    for img in article.find_all("img"):
        src = img.get("src", "")
        if not src or src.startswith("data:"):
            continue
        if urljoin(url, src) in existing:
            continue
        new_p = content.new_tag("p")
        new_img = content.new_tag("img", src=src, alt=img.get("alt", ""))
        new_p.append(new_img)
        body.append(new_p)
        existing.add(urljoin(url, src))

    return content
