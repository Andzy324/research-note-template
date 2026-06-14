#!/usr/bin/env python3
"""Copy allowlisted Obsidian content into the Quartz content directory."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve()
SITE_DIR = SCRIPT_PATH.parents[1]
VAULT_ROOT = SITE_DIR.parent
ALLOWLIST_PATH = SITE_DIR / "publish-allowlist.txt"
CONTENT_DIR = SITE_DIR / "content"

ALLOWED_SUFFIXES = {
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".pdf",
}

FORBIDDEN_PARTS = {
    "00_Inbox",
    "03_Meetings",
    "Private",
    ".obsidian",
    ".git",
    ".vscode",
    ".claudian",
    "tmp",
    "DeepPaperNote",
    "node_modules",
}


def warn(message: str) -> None:
    print(f"WARNING: {message}")


def is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def read_allowlist() -> tuple[list[str], int]:
    entries: list[str] = []
    warnings = 0

    if not ALLOWLIST_PATH.exists():
        warn(f"allowlist not found: {ALLOWLIST_PATH}")
        return entries, 1

    for line_number, raw_line in enumerate(ALLOWLIST_PATH.read_text(encoding="utf-8").splitlines(), 1):
        entry = raw_line.strip()
        if not entry or entry.startswith("#"):
            continue
        if "#" in entry:
            entry = entry.split("#", 1)[0].strip()
        if not entry:
            continue
        if entry in {".", "./", "/"}:
            warn(f"line {line_number}: refusing vault root entry: {raw_line!r}")
            warnings += 1
            continue
        if Path(entry).is_absolute() or ".." in Path(entry).parts:
            warn(f"line {line_number}: refusing unsafe path: {raw_line!r}")
            warnings += 1
            continue
        if any(part.startswith(".") for part in Path(entry).parts):
            warn(f"line {line_number}: refusing hidden path: {raw_line!r}")
            warnings += 1
            continue
        if any(part in FORBIDDEN_PARTS for part in Path(entry).parts):
            warn(f"line {line_number}: refusing forbidden path: {raw_line!r}")
            warnings += 1
            continue
        entries.append(entry)

    return entries, warnings


def reset_content_dir() -> None:
    if CONTENT_DIR.exists():
        shutil.rmtree(CONTENT_DIR)
    CONTENT_DIR.mkdir(parents=True, exist_ok=True)


def should_skip_dir(path: Path) -> bool:
    return path.name.startswith(".") or path.name in FORBIDDEN_PARTS


def should_copy_file(path: Path) -> bool:
    return not path.name.startswith(".") and path.suffix.lower() in ALLOWED_SUFFIXES


def copy_entry(entry: str) -> tuple[int, int, int]:
    copied = 0
    skipped = 0
    warnings = 0

    source = (VAULT_ROOT / entry).resolve()
    if not is_relative_to(source, VAULT_ROOT):
        warn(f"refusing path outside vault: {entry}")
        return copied, skipped, warnings + 1

    if source == SITE_DIR or is_relative_to(source, SITE_DIR):
        warn(f"refusing to copy site directory: {entry}")
        return copied, skipped, warnings + 1

    if not source.exists():
        warn(f"allowlisted path does not exist: {entry}")
        return copied, skipped, warnings + 1

    if source.is_symlink():
        warn(f"refusing symlink allowlist entry: {entry}")
        return copied, skipped, warnings + 1

    if source.is_file():
        relative_source = source.relative_to(VAULT_ROOT)
        if any(part in FORBIDDEN_PARTS or part.startswith(".") for part in relative_source.parts):
            warn(f"refusing forbidden file path: {entry}")
            return copied, skipped, warnings + 1
        if should_copy_file(source):
            destination = CONTENT_DIR / relative_source
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied += 1
        else:
            skipped += 1
        return copied, skipped, warnings

    for path in sorted(source.rglob("*")):
        relative_source = path.relative_to(VAULT_ROOT)
        if path.is_symlink():
            warn(f"skipping symlink: {relative_source}")
            warnings += 1
            continue
        if path.is_dir():
            if should_skip_dir(path):
                skipped += 1
            continue
        if any(part in FORBIDDEN_PARTS or part.startswith(".") for part in relative_source.parts):
            skipped += 1
            continue
        if should_copy_file(path):
            destination = CONTENT_DIR / relative_source
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
            copied += 1
        else:
            skipped += 1

    return copied, skipped, warnings


def ensure_index() -> None:
    index_path = CONTENT_DIR / "index.md"
    if index_path.exists():
        return
    index_path.write_text(
        "---\n"
        "title: Knowledge Hub\n"
        "---\n\n"
        "# Knowledge Hub\n\n"
        "This site is generated from allowlisted Obsidian notes.\n",
        encoding="utf-8",
    )


def main() -> int:
    entries, warnings = read_allowlist()
    reset_content_dir()

    total_copied = 0
    total_skipped = 0
    for entry in entries:
        copied, skipped, entry_warnings = copy_entry(entry)
        total_copied += copied
        total_skipped += skipped
        warnings += entry_warnings

    ensure_index()

    print("Sync complete.")
    print(f"Allowlist entries: {len(entries)}")
    print(f"Copied files: {total_copied}")
    print(f"Skipped entries: {total_skipped}")
    print(f"Warnings: {warnings}")
    print(f"Output: {CONTENT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
