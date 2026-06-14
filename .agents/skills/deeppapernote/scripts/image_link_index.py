#!/usr/bin/env python3
"""Count Markdown references to note-local image paths across a vault tree."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

# Standard image syntax and common Obsidian/wiki variants.
MARKDOWN_IMAGE_RE = re.compile(
    r"!\[[^\]]*\]\(([^)]+)\)|!\[\[([^\]|]+)(?:\|[^\]]*)?\]\]|\]\((images/[^)]+)\)"
)
def normalize_image_link(link: str) -> str:
    value = link.strip().strip("<>").split("#", 1)[0].strip()
    if value.startswith("./"):
        value = value[2:]
    return value.replace("\\", "/")


def link_variants(rel_link: str) -> set[str]:
    normalized = normalize_image_link(rel_link)
    variants = {normalized}
    name = Path(normalized).name
    if name:
        variants.add(name)
    return variants


def resolve_reference_root(note_path: Path, explicit: str) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    for parent in note_path.parents:
        if (parent / ".obsidian").is_dir():
            return parent
    return note_path.parent.resolve()


def iter_markdown_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    if root.is_file() and root.suffix.lower() == ".md":
        return [root.resolve()]
    return sorted(path.resolve() for path in root.rglob("*.md") if path.is_file())


def count_link_in_text(text: str, rel_link: str) -> int:
    variants = link_variants(rel_link)
    total = 0
    for match in MARKDOWN_IMAGE_RE.finditer(text):
        for group in match.groups():
            if not group:
                continue
            candidate = normalize_image_link(group)
            if candidate in variants:
                total += 1
                break
    return total


def scan_link_references(root: Path, rel_link: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for md_path in iter_markdown_files(root):
        try:
            text = md_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        count = count_link_in_text(text, rel_link)
        if count:
            rows.append({"path": str(md_path), "count": count})
    return rows


def resolve_image_candidate(md_path: Path, link: str) -> Path | None:
    value = normalize_image_link(link)
    if not value or "://" in value:
        return None
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate.resolve()
    if "/" not in value:
        candidate = Path("images") / value
    return (md_path.parent / candidate).resolve()


def count_image_path_in_text(md_path: Path, text: str, image_path: Path) -> int:
    target = image_path.resolve()
    total = 0
    for match in MARKDOWN_IMAGE_RE.finditer(text):
        for group in match.groups():
            if not group:
                continue
            candidate = resolve_image_candidate(md_path, group)
            if candidate == target:
                total += 1
                break
    return total


def scan_image_references(root: Path, image_path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for md_path in iter_markdown_files(root):
        try:
            text = md_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        count = count_image_path_in_text(md_path, text, image_path)
        if count:
            rows.append({"path": str(md_path), "count": count})
    return rows


def total_image_reference_count(root: Path, image_path: Path) -> int:
    return sum(item["count"] for item in scan_image_references(root, image_path))


def total_reference_count(root: Path, rel_link: str) -> int:
    return sum(item["count"] for item in scan_link_references(root, rel_link))


def count_link_in_note(note_path: Path, rel_link: str) -> int:
    try:
        text = note_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    return count_link_in_text(text, rel_link)


def projected_reference_count_after_note_replacements(
    reference_root: Path,
    note_path: Path,
    rel_link: str,
    *,
    replacements_in_note: int,
) -> int:
    """Vault-wide refs minus replacements scheduled in the current note."""
    total = total_reference_count(reference_root, rel_link)
    in_note = count_link_in_note(note_path, rel_link)
    scheduled = min(in_note, replacements_in_note)
    return max(0, total - scheduled)


def projected_reference_count_to_image_after_note_replacements(
    reference_root: Path,
    note_path: Path,
    image_path: Path,
    rel_link: str,
    *,
    replacements_in_note: int,
) -> int:
    """Resolved image refs minus replacements scheduled in the current note."""
    total = total_image_reference_count(reference_root, image_path)
    in_note = count_link_in_note(note_path, rel_link)
    scheduled = min(in_note, replacements_in_note)
    return max(0, total - scheduled)
