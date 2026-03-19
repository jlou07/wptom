"""Translate text using deep-translator."""

from __future__ import annotations

import logging
import re

from deep_translator import GoogleTranslator

from wptom.config import get_settings

logger = logging.getLogger(__name__)

# Google Translate free tier limit per request
_CHUNK_SIZE = 4900

# Patterns for markdown elements that must NOT be sent to the translator
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_ANCHOR_TAG_RE = re.compile(r"<a\s+id=\"[^\"]+\"\s*>\s*</a>")
_HEADING_RE = re.compile(r"^(#{1,6})\s+", re.MULTILINE)
_LINK_URL_RE = re.compile(r"(\[[^\]]+\])\(([^)]+)\)")


def _split_preserving_markdown(text: str, max_len: int = _CHUNK_SIZE) -> list[str]:
    """Split *text* into chunks of at most *max_len* characters.

    Splits on paragraph boundaries (double newline) when possible.
    """
    paragraphs = re.split(r"(\n{2,})", text)
    chunks: list[str] = []
    current = ""
    for part in paragraphs:
        if len(current) + len(part) > max_len and current:
            chunks.append(current)
            current = part
        else:
            current += part
    if current:
        chunks.append(current)
    return chunks


def detect_language(text: str) -> str | None:
    """Best-effort language detection using the translator."""
    try:
        detected = GoogleTranslator(source="auto", target="en").translate(text[:200])
        # deep-translator doesn't expose detected lang directly;
        # we rely on the caller to specify source/target explicitly.
        return None
    except Exception:
        return None


def _protect_markdown(text: str) -> tuple[str, dict[str, str]]:
    """Replace markdown structures with placeholders to protect them from translation.

    Returns the modified text and a dict mapping placeholders back to originals.
    """
    replacements: dict[str, str] = {}
    counter = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal counter
        key = f"ZXPROT{counter:04d}ZXEND"
        counter += 1
        replacements[key] = match.group(0)
        return key

    # Protect HTML anchor tags:  <a id="..."></a>
    text = _ANCHOR_TAG_RE.sub(_replace, text)

    # Protect image references:  ![alt](path)
    text = _IMAGE_RE.sub(_replace, text)

    # Protect link URLs (keep link text translatable):  [text](url) → [text]PROT
    def _protect_link_url(match: re.Match[str]) -> str:
        nonlocal counter
        link_text_part = match.group(1)  # [text]
        url = match.group(2)             # url
        key = f"ZXPROT{counter:04d}ZXEND"
        counter += 1
        replacements[key] = f"({url})"
        return f"{link_text_part}{key}"

    text = _LINK_URL_RE.sub(_protect_link_url, text)

    # Protect heading markers (e.g. "## ") so headings can be batched
    def _protect_heading(match: re.Match[str]) -> str:
        nonlocal counter
        key = f"ZXPROT{counter:04d}ZXEND"
        counter += 1
        replacements[key] = match.group(0)  # e.g. "## "
        return key

    text = _HEADING_RE.sub(_protect_heading, text)

    return text, replacements


def _restore_markdown(text: str, replacements: dict[str, str]) -> str:
    """Restore protected markdown structures from placeholders.

    Google Translate may add spaces around or alter case of placeholders,
    so we search case-insensitively and allow surrounding whitespace.
    """
    for key, original in replacements.items():
        # Try exact match first
        if key in text:
            text = text.replace(key, original)
            continue
        # Try case-insensitive with optional surrounding horizontal whitespace.
        # Use [ \t]* instead of \s* to preserve newlines around placeholders
        # (otherwise code-block fences end up glued to image references).
        pattern = re.compile(r"[ \t]*" + re.escape(key) + r"[ \t]*", re.IGNORECASE)
        text = pattern.sub(original, text)
    return text


def _detect_source_lang(text: str) -> str | None:
    """Best-effort local language detection (no API call)."""
    try:
        from langdetect import detect  # type: ignore[import-untyped]
        return detect(text[:500])
    except Exception:
        return None


def translate_markdown(text: str, target_lang: str, source_lang: str = "auto") -> str:
    """Translate *text* to *target_lang*, preserving Markdown structure.

    Code blocks, headings, image references, anchor tags and link URLs
    are protected from the translator.
    """
    if not text.strip():
        return text

    settings = get_settings()
    logger.info("Translating to '%s' (provider=%s)", target_lang, settings.translation_provider)

    # Skip translation if source and target languages are the same
    effective_source = source_lang
    if source_lang == "auto":
        effective_source = _detect_source_lang(text)
        logger.info("Detected source language: %s", effective_source)
    if effective_source and effective_source == target_lang:
        logger.info("Source language '%s' matches target — skipping translation", target_lang)
        return text

    # Separate code blocks from translatable text
    code_block_re = re.compile(r"(```[\s\S]*?```)")
    parts = code_block_re.split(text)

    translated_parts: list[str] = []
    translator = GoogleTranslator(source=source_lang, target=target_lang)

    for part in parts:
        if part.startswith("```"):
            translated_parts.append(part)
            continue

        if not part.strip():
            translated_parts.append(part)
            continue

        # Protect all markdown structures (headings, images, links, anchors)
        # then translate the whole block in as few API calls as possible.
        protected, replacements = _protect_markdown(part)

        chunks = _split_preserving_markdown(protected)
        translated_chunks: list[str] = []
        for chunk in chunks:
            if not chunk.strip():
                translated_chunks.append(chunk)
                continue
            try:
                tr = translator.translate(chunk)
                translated_chunks.append(tr if tr else chunk)
            except Exception:
                logger.warning(
                    "Translation failed for chunk (%d chars), keeping original",
                    len(chunk),
                    exc_info=True,
                )
                translated_chunks.append(chunk)

        translated_block = "".join(translated_chunks)
        translated_block = _restore_markdown(translated_block, replacements)

        # Restore leading/trailing newlines that Google Translate stripped.
        # Compare the original part with the translated one and re-apply
        # the whitespace envelope so code fences / images stay separated.
        orig_leading = len(part) - len(part.lstrip("\n"))
        orig_trailing = len(part) - len(part.rstrip("\n"))
        new_leading = len(translated_block) - len(translated_block.lstrip("\n"))
        new_trailing = len(translated_block) - len(translated_block.rstrip("\n"))
        if orig_leading > new_leading:
            translated_block = "\n" * (orig_leading - new_leading) + translated_block
        if orig_trailing > new_trailing:
            translated_block = translated_block + "\n" * (orig_trailing - new_trailing)

        translated_parts.append(translated_block)

    return "".join(translated_parts)
