"""Convert cleaned HTML to Markdown."""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup, Tag
from markdownify import markdownify

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pre-processing: promote <p><strong>…</strong></p> to real headings
# ---------------------------------------------------------------------------

def _promote_bold_paragraphs(soup: BeautifulSoup) -> None:
    """Turn ``<p><strong>Title text</strong></p>`` into ``<h2>`` (or ``<h3>``
    for sub-sections) **in place** so that markdownify emits proper headings.

    Heuristic: a ``<p>`` whose *only meaningful child* is a single ``<strong>``
    (possibly wrapped in an ``<a>``) and whose text is short (< 120 chars) is
    treated as a section heading.  If the ``<p>`` carries an ``id`` attribute
    the new heading inherits it.
    """
    for p in list(soup.find_all("p")):
        # Must contain at least one <strong>
        strongs = p.find_all("strong", recursive=True)
        if not strongs:
            continue

        # All visible text must come from <strong> elements
        full_text = p.get_text(strip=True)
        strong_text = "".join(s.get_text(strip=True) for s in strongs)
        if not full_text or not strong_text:
            continue
        # Allow small differences (punctuation, whitespace)
        if len(strong_text) < len(full_text) * 0.85:
            continue
        if len(full_text) > 120:
            continue  # too long to be a heading

        # Determine heading level: if the <p> has an id → h2, else h3
        pid = p.get("id", "")
        level = "h2" if pid else "h3"

        # Build the replacement heading tag — use only the strong text
        new_tag = soup.new_tag(level)
        if pid:
            new_tag["id"] = pid
        new_tag.string = strong_text
        p.replace_with(new_tag)


# ---------------------------------------------------------------------------
# Post-processing: inject <a id="…"></a> anchors for IDs that markdownify lost
# ---------------------------------------------------------------------------

def _collect_anchor_ids(html: str) -> dict[str, str]:
    """Return ``{id: first_line_of_text}`` for elements with ``id`` attributes."""
    soup = BeautifulSoup(html, "html.parser")
    anchors: dict[str, str] = {}
    for el in soup.find_all(id=True):
        text = el.get_text(" ", strip=True)
        if text:
            anchors[el["id"]] = text[:40]
    return anchors


def _github_slug(text: str) -> str:
    """Generate a GitHub-compatible anchor slug from heading text.

    GitHub rules: lowercase, strip non-alphanumeric (keep hyphens/spaces),
    replace spaces with ``-``, collapse consecutive ``-``.
    """
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)   # remove punctuation
    slug = re.sub(r"[\s]+", "-", slug)      # spaces → dashes
    slug = re.sub(r"-{2,}", "-", slug)       # collapse dashes
    return slug.strip("-")


def _inject_anchors(md: str, anchors: dict[str, str]) -> str:
    """Insert ``<a id="..."></a>`` before matching Markdown lines.

    Also rewrites ``#original-id`` links to use the GitHub-compatible
    heading slug when the heading is found.
    """
    if not anchors:
        return md

    lines = md.split("\n")
    # Map original HTML id → GitHub slug of the heading it matched
    id_to_slug: dict[str, str] = {}

    for anchor_id, text_prefix in anchors.items():
        needle = re.sub(r"\s+", " ", text_prefix).strip().lower()
        if not needle or len(needle) <= 5:
            continue
        tag = f'<a id="{anchor_id}"></a>'
        for i, line in enumerate(lines):
            if f"#{anchor_id})" in line:
                continue
            normalised = re.sub(r"\s+", " ", line).strip().lower()
            plain = re.sub(r"[#*_`\[\]()]", "", normalised).strip()
            if needle[:20] in plain and tag not in lines[i]:
                lines[i] = tag + "\n" + lines[i]
                # Extract heading text for GitHub slug mapping
                heading_match = re.match(r"^#{1,6}\s+(.+)", lines[i].split("\n")[-1])
                if heading_match:
                    id_to_slug[anchor_id] = _github_slug(heading_match.group(1))
                break

    result = "\n".join(lines)

    # Rewrite internal links: (#original-id) → (#github-slug)
    for old_id, slug in id_to_slug.items():
        if old_id != slug:
            result = result.replace(f"(#{old_id})", f"(#{slug})")

    return result


# ---------------------------------------------------------------------------
# Post-processing: ensure code fences have proper blank-line spacing
# ---------------------------------------------------------------------------

def _ensure_code_fence_spacing(md: str) -> str:
    """Guarantee that fenced code blocks are surrounded by blank lines.

    ``markdownify`` sometimes glues the opening ````` to the preceding
    paragraph or the closing ````` to the following content (e.g. an image
    reference), which breaks rendering on GitHub.
    """
    # Normalise line endings (Windows \r\n → \n)
    md = md.replace("\r\n", "\n").replace("\r", "\n")

    # 1. Split a code fence glued to preceding text on the same line
    #    e.g.  "under Hyper-V.```"  →  "under Hyper-V.\n\n```"
    md = re.sub(r"([^\n`])(```)", r"\1\n\n\2", md)

    # 2. Split a code fence that has trailing content on the same line
    #    e.g.  "```Also before"  →  "```\n\nAlso before"
    #    e.g.  "```![](images/…)"  →  "```\n\n![](images/…)"
    #    But keep language specifiers like "```python" intact.
    #    A language spec is a single word of [a-zA-Z0-9+#.-] characters.
    md = re.sub(
        r"^(```)[ \t]*(?![a-zA-Z0-9+#.-]*[ \t]*$)(.+)$",
        r"\1\n\n\2",
        md,
        flags=re.MULTILINE,
    )

    # 3. Line-by-line pass to enforce blank lines around fences
    lines = md.split("\n")
    result: list[str] = []
    in_code = False
    just_closed = False

    for line in lines:
        stripped = line.strip()
        is_fence = stripped.startswith("```")

        if is_fence and not in_code:
            # Opening fence — ensure blank line before it
            if result and result[-1].strip():
                result.append("")
            result.append(line)
            in_code = True
            just_closed = False
        elif is_fence and in_code:
            # Closing fence
            result.append(line)
            in_code = False
            just_closed = True
        else:
            # After a closing fence, ensure blank line before non-empty content
            if just_closed and stripped:
                result.append("")
            result.append(line)
            just_closed = False

    return "\n".join(result)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def html_to_markdown(html: str, title: str | None = None) -> str:
    """Convert *html* to a well-structured Markdown string.

    Parameters
    ----------
    html:
        Cleaned HTML fragment (output of scraper).
    title:
        Optional document title to prepend as ``# Title``.
    """
    # Collect anchor ids BEFORE any transformation
    anchors = _collect_anchor_ids(html)

    # Pre-process: promote bold-only paragraphs to real headings
    soup = BeautifulSoup(html, "html.parser")
    _promote_bold_paragraphs(soup)
    html = str(soup)

    md: str = markdownify(
        html,
        heading_style="ATX",
        bullets="-",
        strip=["script", "style", "noscript"],
    )

    # Collapse excessive blank lines
    md = re.sub(r"\n{3,}", "\n\n", md).strip()

    # Ensure code fences have proper blank-line spacing
    md = _ensure_code_fence_spacing(md)

    # Re-inject anchor IDs that markdownify stripped
    md = _inject_anchors(md, anchors)

    if title:
        md = f"# {title}\n\n{md}"

    logger.info("Converted to Markdown (%d chars)", len(md))
    return md
