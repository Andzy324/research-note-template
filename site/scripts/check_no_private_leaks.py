#!/usr/bin/env python3
"""Scan generated Quartz content for obvious private information leaks."""

from __future__ import annotations

import sys
import re
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve()
SITE_DIR = SCRIPT_PATH.parents[1]
CONTENT_DIR = SITE_DIR / "content"

DIRECT_TERMS = [
    "00_Inbox",
    "Private",
    "03_Meetings",
    ".obsidian",
    "api_key",
    "Zusatzblatt",
    "Steuer-ID",
    "passport",
    "visa",
]

SECRET_PATTERNS = {
    "password": re.compile(r"\bpassword\b\s*[:=]", re.IGNORECASE),
    "token": re.compile(r"\b(?:api[_-]?token|access[_-]?token|auth[_-]?token|bearer)\b\s*[:=]?", re.IGNORECASE),
    "secret": re.compile(r"\b(?:secret|client[_-]?secret)\b\s*[:=]", re.IGNORECASE),
}

TEXT_SUFFIXES = {
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".csv",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".css",
    ".html",
}


def normalized_matches(haystack: str, terms: list[str]) -> list[str]:
    lowered = haystack.lower()
    return [term for term in terms if term.lower() in lowered]


def secret_pattern_matches(haystack: str) -> list[str]:
    return [term for term, pattern in SECRET_PATTERNS.items() if pattern.search(haystack)]


def scan_file(path: Path) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    relative_path = path.relative_to(CONTENT_DIR)

    relative_path_text = str(relative_path)
    for term in normalized_matches(relative_path_text, DIRECT_TERMS):
        findings.append((term, "path"))
    for term in secret_pattern_matches(relative_path_text):
        findings.append((term, "path"))

    if path.suffix.lower() not in TEXT_SUFFIXES:
        return findings

    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return findings

    for term in normalized_matches(text, DIRECT_TERMS):
        findings.append((term, "content"))
    for term in secret_pattern_matches(text):
        findings.append((term, "content"))

    return findings


def main() -> int:
    if not CONTENT_DIR.exists():
        print(f"Content directory does not exist: {CONTENT_DIR}")
        return 1

    all_findings: list[tuple[Path, str, str]] = []
    for path in sorted(CONTENT_DIR.rglob("*")):
        if not path.is_file():
            continue
        for term, location in scan_file(path):
            all_findings.append((path.relative_to(CONTENT_DIR), term, location))

    if all_findings:
        print("Potential private content detected:")
        for relative_path, term, location in all_findings:
            print(f"- {relative_path}: matched {term!r} in {location}")
        return 1

    print(f"No private leak markers found in {CONTENT_DIR}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
