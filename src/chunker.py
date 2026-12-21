"""Markdown frontmatter parsing and heading-aware chunking."""
from __future__ import annotations

import re
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

@dataclass
class Document:
    path: Path
    source_type: str
    title: str
    source_url: str | None
    metadata: dict[str, Any]
    content: str

@dataclass
class Chunk:
    content: str
    heading: str | None
    ordinal: int

FRONTMATTER = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|\Z)", re.DOTALL)
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")

def load_document(path: Path, source_type: str) -> Document:
    raw = path.read_text(encoding="utf-8", errors="replace")
    metadata: dict[str, Any] = {}
    match = FRONTMATTER.match(raw)
    if match:
        parsed = yaml.safe_load(match.group(1))
        if isinstance(parsed, dict):
            metadata = parsed
        raw = raw[match.end():]
    title = str(metadata.get("title") or _first_heading(raw) or path.stem).strip()
    source_url = metadata.get("source_url") or metadata.get("url")
    return Document(path, source_type, title, str(source_url) if source_url else None, metadata, raw.strip())

def _first_heading(text: str) -> str | None:
    for line in text.splitlines():
        match = HEADING.match(line.strip())
        if match:
            return match.group(2).strip()
    return None

def _tokens(text: str) -> list[str]:
    return re.findall(r"\S+", text)

def estimated_tokens(text: str) -> int:
    """Rough token estimate (about four UTF-8 characters per token)."""
    return max(len(_tokens(text)), math.ceil(len(text) / 4))

def chunk_document(text: str, target_tokens: int = 500, overlap_tokens: int = 75) -> list[Chunk]:
    """Split by Markdown heading sections; headings travel with their section."""
    sections: list[tuple[str | None, str]] = []
    current_heading: str | None = None
    current_lines: list[str] = []
    for line in text.splitlines():
        match = HEADING.match(line)
        if match:
            if current_lines:
                sections.append((current_heading, "\n".join(current_lines).strip()))
            current_heading = line.strip()
            current_lines = [line]
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, "\n".join(current_lines).strip()))

    chunks: list[Chunk] = []
    carry: list[str] = []
    carry_heading: str | None = None
    def flush() -> None:
        nonlocal carry, carry_heading
        body = "\n\n".join(x for x in carry if x).strip()
        if body:
            chunks.append(Chunk(body, carry_heading, len(chunks)))
        words = _tokens(body)
        overlap_words = max(1, round(overlap_tokens * 0.75)) if overlap_tokens else 0
        carry = [" ".join(words[-overlap_words:])] if overlap_words and words else []

    for heading, section in sections:
        if estimated_tokens(section) > target_tokens:
            if carry:
                flush()
            # Oversized sections split at paragraph boundaries; heading is prepended
            # to each split so context is never separated from its section.
            paras = section.split("\n\n")
            head = paras[0] if heading and paras else ""
            body_paras = paras[1:] if heading and paras else paras
            part: list[str] = [head] if head else []
            count = estimated_tokens(head)
            for para in body_paras:
                n = estimated_tokens(para)
                if count + n > target_tokens and part:
                    chunks.append(Chunk("\n\n".join(part).strip(), heading, len(chunks)))
                    overlap_words = max(1, round(overlap_tokens * 0.75)) if overlap_tokens else 0
                    tail = " ".join(_tokens("\n\n".join(part))[-overlap_words:]) if overlap_words else ""
                    part = ([head] if head else []) + ([tail] if tail else [])
                    count = estimated_tokens(" ".join(part))
                part.append(para); count += n
            if part:
                chunks.append(Chunk("\n\n".join(part).strip(), heading, len(chunks)))
            carry = []; carry_heading = None
            continue
        candidate = "\n\n".join(carry + [section]).strip()
        if carry and estimated_tokens(candidate) > target_tokens:
            flush()
            carry_heading = heading
        elif not carry:
            carry_heading = heading
        carry.append(section)
    if carry:
        body = "\n\n".join(x for x in carry if x).strip()
        if body:
            chunks.append(Chunk(body, carry_heading, len(chunks)))
    return chunks
