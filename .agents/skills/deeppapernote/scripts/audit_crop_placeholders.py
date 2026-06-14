#!/usr/bin/env python3
"""Audit figure/table crop placeholders in a DeepPaperNote Markdown note."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from crop_recovery_schema import make_target, slugify_id


MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
WIKI_IMAGE_RE = re.compile(r"!\[\[([^\]]+)\]\]")
CALLOUT_RE = re.compile(r"^\s*>\s*\[!figure\]\s*(.*)$", re.IGNORECASE)
STATUS_RE = re.compile(r"Current status:\s*(.*)", re.IGNORECASE)

UNRESOLVED_PATTERNS = [
    "placeholder retained",
    "rejected",
    "no high-confidence",
    "no high confidence",
    "not reliable",
    "low-confidence",
    "low confidence",
    "failed",
    "missing",
]


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def strip_quote_prefix(line: str) -> str:
    return re.sub(r"^\s*>\s?", "", line.rstrip("\n"))


def safe_output_stem(note_path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", note_path.stem).strip("_")
    return stem or slugify_id(note_path.stem)


def extract_image_refs(text: str) -> list[str]:
    refs: list[str] = []
    for match in MARKDOWN_IMAGE_RE.finditer(text):
        refs.append(match.group(1).strip())
    for match in WIKI_IMAGE_RE.finditer(text):
        refs.append(match.group(1).strip())
    return refs


def is_note_local_image(ref: str) -> bool:
    value = ref.strip()
    if not value or "://" in value or value.startswith("/"):
        return False
    return value.startswith("images/") or "/images/" not in value


def current_status_from_block(block_text: str) -> str:
    for line in block_text.splitlines():
        match = STATUS_RE.search(strip_quote_prefix(line))
        if match:
            return normalize_space(match.group(1))
    return ""


def is_unresolved(status: str, image_refs: list[str]) -> bool:
    lowered = status.lower()
    if any(pattern in lowered for pattern in UNRESOLVED_PATTERNS):
        return True
    if not image_refs:
        return True
    return False


def collect_callout_block(lines: list[str], start_index: int) -> tuple[list[str], int]:
    block: list[str] = []
    index = start_index
    while index < len(lines):
        line = lines[index]
        if index > start_index and CALLOUT_RE.match(line):
            break
        if line.startswith(">") or line.strip() == "":
            block.append(line)
            index += 1
            continue
        break
    return block, index


def audit_note(note_path: Path) -> dict[str, Any]:
    text = note_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    paper_short_name = note_path.stem

    targets: list[dict[str, Any]] = []
    index = 0
    while index < len(lines):
        match = CALLOUT_RE.match(lines[index])
        if not match:
            index += 1
            continue

        display_name = normalize_space(match.group(1)) or f"Figure callout at line {index + 1}"
        block, next_index = collect_callout_block(lines, index)
        block_text = "\n".join(block)
        nearby_text = block_text
        if next_index < len(lines):
            nearby_text += "\n" + "\n".join(lines[next_index : min(len(lines), next_index + 2)])

        image_refs = [ref for ref in extract_image_refs(nearby_text) if is_note_local_image(ref)]
        status = current_status_from_block(block_text)
        target = make_target(
            display_name=display_name,
            paper_short_name=paper_short_name,
            note_path=str(note_path),
            placeholder_text=block_text,
        )
        target.update(
            {
                "line": index + 1,
                "current_status": status,
                "unresolved": is_unresolved(status, image_refs),
                "image_refs": image_refs,
            }
        )
        targets.append(target)
        index = max(next_index, index + 1)

    existing_images = [ref for ref in extract_image_refs(text) if is_note_local_image(ref)]
    unresolved = [target for target in targets if target["unresolved"]]
    return {
        "status": "ok",
        "script": "audit_crop_placeholders.py",
        "note_path": str(note_path),
        "paper_short_name": paper_short_name,
        "summary": {
            "figure_table_callouts": len(targets),
            "unresolved_placeholders": len(unresolved),
            "note_local_image_references": len(existing_images),
        },
        "targets": targets,
        "existing_note_local_images": existing_images,
    }


def write_markdown_report(report: dict[str, Any], output_path: Path) -> None:
    summary = report["summary"]
    targets = report["targets"]
    unresolved = [target for target in targets if target["unresolved"]]

    lines = [
        f"# Crop Placeholder Audit: {report['paper_short_name']}",
        "",
        f"- Note: `{report['note_path']}`",
        f"- Figure/table callouts: {summary['figure_table_callouts']}",
        f"- Unresolved placeholders: {summary['unresolved_placeholders']}",
        f"- Note-local image references: {summary['note_local_image_references']}",
        "",
        "## Unresolved Targets",
        "",
    ]

    if unresolved:
        lines.extend(["| Line | Type | Target | Status | Images |", "| --- | --- | --- | --- | --- |"])
        for target in unresolved:
            images = ", ".join(f"`{ref}`" for ref in target["image_refs"]) or "None"
            status = target["current_status"] or "No current status found"
            lines.append(
                f"| {target['line']} | {target['type']} | {target['display_name']} | {status} | {images} |"
            )
    else:
        lines.append("No unresolved placeholders detected.")

    lines.extend(["", "## All Targets", "", "| Line | Type | Target | Status | Images |", "| --- | --- | --- | --- | --- |"])
    for target in targets:
        images = ", ".join(f"`{ref}`" for ref in target["image_refs"]) or "None"
        status = target["current_status"] or "No current status found"
        lines.append(f"| {target['line']} | {target['type']} | {target['display_name']} | {status} | {images} |")

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__ or "Audit crop placeholders.")
    parser.add_argument("--note", required=True, help="Path to a Markdown note.")
    parser.add_argument("--out", default="tmp/DeepPaperNote/crop_audit", help="Output directory for audit artifacts.")
    args = parser.parse_args()

    note_path = Path(args.note).expanduser()
    if not note_path.exists():
        raise SystemExit(f"Note not found: {note_path}")
    if note_path.suffix.lower() != ".md":
        raise SystemExit(f"Expected a Markdown note: {note_path}")

    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    report = audit_note(note_path)
    stem = safe_output_stem(note_path)
    json_path = out_dir / f"{stem}_crop_audit.json"
    md_path = out_dir / f"{stem}_crop_audit.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown_report(report, md_path)

    summary = report["summary"]
    print(f"Audit written: {json_path}")
    print(f"Audit written: {md_path}")
    print(
        "Summary: "
        f"{summary['figure_table_callouts']} callouts, "
        f"{summary['unresolved_placeholders']} unresolved, "
        f"{summary['note_local_image_references']} note-local image refs"
    )


if __name__ == "__main__":
    main()
