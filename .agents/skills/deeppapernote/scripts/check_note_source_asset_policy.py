#!/usr/bin/env python3
"""Check note-local image links against the source-first asset policy."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


IMAGE_RE = re.compile(r"!\[[^\]]*\]\((images/[^)]+)\)")
SOURCE_STATUS_RE = re.compile(r"Current status: (Recovered|Rendered) from arXiv source", re.IGNORECASE)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "check source asset policy")
    p.add_argument("--note", required=True, help="Markdown note path.")
    p.add_argument(
        "--source-first",
        action="store_true",
        help="Fail if old page_* PDF crop images are still used.",
    )
    p.add_argument(
        "--allow-pdf-crop-fallback",
        action="store_true",
        help="Allow page_* PDF crop links when source-first recovery is unavailable or explicitly rejected.",
    )
    p.add_argument(
        "--out",
        default="",
        help="Optional JSON report path.",
    )
    return p


def nearby_callout_status(lines: list[str], line_index: int) -> str:
    start = max(0, line_index - 8)
    nearby = "\n".join(lines[start : line_index + 1])
    match = SOURCE_STATUS_RE.search(nearby)
    return match.group(0) if match else ""


def check_note(note_path: Path, *, source_first: bool, allow_pdf_crop_fallback: bool) -> dict[str, Any]:
    text = note_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    images: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for line_number, line in enumerate(lines, start=1):
        for match in IMAGE_RE.finditer(line):
            link = match.group(1)
            rel = link.split("#", 1)[0]
            image_path = note_path.parent / rel
            is_page_crop = Path(rel).name.startswith("page_")
            status = nearby_callout_status(lines, line_number - 1)
            record = {
                "line_number": line_number,
                "link": link,
                "exists": image_path.exists(),
                "is_page_crop": is_page_crop,
                "source_status_nearby": status,
            }
            images.append(record)
            if not image_path.exists():
                issues.append(
                    {
                        "line_number": line_number,
                        "link": link,
                        "severity": "error",
                        "reason": "missing_note_local_image",
                    }
                )
            if source_first and is_page_crop and not allow_pdf_crop_fallback:
                issues.append(
                    {
                        "line_number": line_number,
                        "link": link,
                        "severity": "error",
                        "reason": "old_pdf_crop_used_under_source_first_policy",
                    }
                )
    return {
        "status": "ok" if not issues else "failed",
        "script": "check_note_source_asset_policy.py",
        "note_path": str(note_path),
        "source_first": source_first,
        "allow_pdf_crop_fallback": allow_pdf_crop_fallback,
        "summary": {
            "image_links": len(images),
            "missing_images": sum(1 for item in images if not item["exists"]),
            "page_crop_links": sum(1 for item in images if item["is_page_crop"]),
            "issues": len(issues),
        },
        "images": images,
        "issues": issues,
    }


def main() -> None:
    args = parser().parse_args()
    note_path = Path(args.note).expanduser()
    payload = check_note(
        note_path,
        source_first=args.source_first,
        allow_pdf_crop_fallback=args.allow_pdf_crop_fallback,
    )
    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    if payload["issues"]:
        for issue in payload["issues"]:
            print(f"{issue['severity']}: line {issue['line_number']} {issue['reason']}: {issue['link']}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
