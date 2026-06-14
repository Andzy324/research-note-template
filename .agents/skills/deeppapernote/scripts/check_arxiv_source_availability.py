#!/usr/bin/env python3
"""Check whether collected arXiv papers expose an e-print source package."""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ARXIV_ID_RE = re.compile(r"\b(\d{4}\.\d{4,5}(?:v\d+)?)\b")
ARXIV_FIELD_RE = re.compile(r"^\s*arxiv\s*:\s*[\"']?([^\"'\n]+)", re.IGNORECASE | re.MULTILINE)
ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf|e-print)/(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "check arxiv source availability")
    p.add_argument("--notes-root", default="", help="Directory containing Markdown notes to scan.")
    p.add_argument("--note", action="append", default=[], help="Specific Markdown note path. Can be repeated.")
    p.add_argument("--out", default="tmp/DeepPaperNote/arxiv_source_availability", help="Output directory.")
    p.add_argument("--timeout", type=float, default=12.0, help="HTTP timeout seconds per arXiv ID.")
    p.add_argument("--sleep", type=float, default=1.0, help="Seconds to sleep between arXiv requests.")
    p.add_argument("--no-network", action="store_true", help="Only extract IDs; do not query arXiv.")
    return p


def normalize_arxiv_id(value: str) -> str:
    match = ARXIV_ID_RE.search(value)
    if not match:
        return ""
    return match.group(1)


def scan_note(path: Path) -> dict[str, Any] | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    ids: set[str] = set()
    for match in ARXIV_FIELD_RE.finditer(text):
        value = normalize_arxiv_id(match.group(1))
        if value:
            ids.add(value)
    for match in ARXIV_URL_RE.finditer(text):
        value = normalize_arxiv_id(match.group(1))
        if value:
            ids.add(value)
    # Fallback for references like "arXiv:2604.05621".
    for line in text.splitlines():
        if "arxiv" not in line.lower():
            continue
        value = normalize_arxiv_id(line)
        if value:
            ids.add(value)
    if not ids:
        return None
    return {
        "note_path": str(path),
        "paper_short_name": path.stem,
        "arxiv_ids": sorted(ids),
    }


def collect_notes(args: argparse.Namespace) -> list[Path]:
    paths: list[Path] = []
    for item in args.note:
        path = Path(item).expanduser()
        if path.exists() and path.suffix.lower() == ".md":
            paths.append(path)
    if args.notes_root:
        root = Path(args.notes_root).expanduser()
        if root.exists():
            paths.extend(sorted(root.rglob("*.md")))
    seen: set[Path] = set()
    unique = []
    for path in paths:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(path)
    return unique


def classify_response(status: int, headers: dict[str, str], sample: bytes, final_url: str) -> tuple[str, str]:
    content_type = headers.get("content-type", "").lower()
    content_disposition = headers.get("content-disposition", "")
    lowered = sample[:256].lower()
    if status in {404, 403}:
        return "unavailable", f"HTTP {status}"
    if b"<html" in lowered or "text/html" in content_type:
        return "unknown", "arXiv returned HTML; source availability could not be confirmed"
    if sample.startswith(b"%PDF") or "application/pdf" in content_type:
        return "pdf_only_or_unpacked_unavailable", "e-print endpoint returned PDF-like content, not a source archive"
    if status in {200, 206}:
        detail_parts = []
        if content_type:
            detail_parts.append(f"content-type={content_type}")
        if content_disposition:
            detail_parts.append(f"content-disposition={content_disposition}")
        if final_url:
            detail_parts.append(f"final-url={final_url}")
        return "source_available", "; ".join(detail_parts) or f"HTTP {status}"
    return "unknown", f"HTTP {status}"


def probe_arxiv_source(arxiv_id: str, timeout: float) -> dict[str, Any]:
    url = f"https://arxiv.org/e-print/{arxiv_id}"
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "DeepPaperNote source availability checker (mailto:none)",
            "Range": "bytes=0-4095",
        },
        method="GET",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            sample = response.read(4096)
            status = int(getattr(response, "status", 0) or response.getcode())
            headers = {k.lower(): v for k, v in response.headers.items()}
            final_url = response.geturl()
        availability, detail = classify_response(status, headers, sample, final_url)
        return {
            "arxiv_id": arxiv_id,
            "source_url": url,
            "availability": availability,
            "http_status": status,
            "detail": detail,
            "content_type": headers.get("content-type", ""),
            "content_length": headers.get("content-length", ""),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        }
    except urllib.error.HTTPError as exc:
        availability, detail = classify_response(exc.code, {k.lower(): v for k, v in exc.headers.items()}, b"", url)
        return {
            "arxiv_id": arxiv_id,
            "source_url": url,
            "availability": availability,
            "http_status": exc.code,
            "detail": detail,
            "content_type": exc.headers.get("content-type", ""),
            "content_length": exc.headers.get("content-length", ""),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        }
    except Exception as exc:
        return {
            "arxiv_id": arxiv_id,
            "source_url": url,
            "availability": "network_error",
            "http_status": 0,
            "detail": str(exc),
            "content_type": "",
            "content_length": "",
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        }


def write_markdown_report(path: Path, payload: dict[str, Any]) -> None:
    rows = payload["papers"]
    lines = [
        "# arXiv Source Availability Report",
        "",
        f"- Notes scanned: {payload['summary']['notes_scanned']}",
        f"- Papers with arXiv ID: {payload['summary']['papers_with_arxiv_id']}",
        f"- Source available: {payload['summary']['source_available']}",
        f"- Unavailable/PDF-only/unknown/network error: {payload['summary']['not_source_available_or_unknown']}",
        f"- Total elapsed seconds: {payload['timing']['elapsed_seconds']}",
        "",
        "## Method Selection Rule",
        "",
        "- `source_available`: prefer arXiv source-first recovery.",
        "- `pdf_only_or_unpacked_unavailable`, `unavailable`, `unknown`, or `network_error`: skip source-first and prefer PDFFigures2 if configured, then PyMuPDF fallback/manual task.",
        "",
        "## Papers",
        "",
        "| Paper | arXiv | Availability | HTTP | Detail | Note |",
        "| --- | --- | --- | ---: | --- | --- |",
    ]
    for row in rows:
        detail = str(row.get("detail", "")).replace("|", "\\|")[:180]
        lines.append(
            f"| {row['paper_short_name']} | `{row['arxiv_id']}` | `{row['availability']}` | "
            f"{row.get('http_status', '')} | {detail} | `{row['note_path']}` |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    started = time.perf_counter()
    args = parser().parse_args()
    notes = collect_notes(args)
    scanned = [item for item in (scan_note(path) for path in notes) if item]

    arxiv_to_notes: dict[str, list[dict[str, Any]]] = {}
    for note in scanned:
        for arxiv_id in note["arxiv_ids"]:
            arxiv_to_notes.setdefault(arxiv_id, []).append(note)

    probe_results: dict[str, dict[str, Any]] = {}
    for index, arxiv_id in enumerate(sorted(arxiv_to_notes)):
        if args.no_network:
            probe_results[arxiv_id] = {
                "arxiv_id": arxiv_id,
                "source_url": f"https://arxiv.org/e-print/{arxiv_id}",
                "availability": "not_checked",
                "http_status": 0,
                "detail": "--no-network was used",
                "content_type": "",
                "content_length": "",
                "elapsed_seconds": 0.0,
            }
            continue
        if index > 0 and args.sleep > 0:
            time.sleep(args.sleep)
        probe_results[arxiv_id] = probe_arxiv_source(arxiv_id, args.timeout)

    papers: list[dict[str, Any]] = []
    for arxiv_id, notes_for_id in sorted(arxiv_to_notes.items()):
        probe = probe_results[arxiv_id]
        for note in notes_for_id:
            papers.append({**note, **probe, "arxiv_id": arxiv_id})
    source_available = sum(1 for item in papers if item["availability"] == "source_available")
    summary = {
        "notes_scanned": len(notes),
        "papers_with_arxiv_id": len(papers),
        "unique_arxiv_ids": len(arxiv_to_notes),
        "source_available": source_available,
        "not_source_available_or_unknown": len(papers) - source_available,
    }
    payload = {
        "status": "ok",
        "script": "check_arxiv_source_availability.py",
        "summary": summary,
        "timing": {"elapsed_seconds": round(time.perf_counter() - started, 3)},
        "papers": papers,
    }

    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "arxiv_source_availability.json"
    md_path = out_dir / "arxiv_source_availability.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown_report(md_path, payload)
    print(f"Report written: {json_path}")
    print(f"Report written: {md_path}")
    print(
        "Summary: "
        f"{summary['papers_with_arxiv_id']} papers, "
        f"{summary['source_available']} source_available, "
        f"{summary['not_source_available_or_unknown']} not_source_available_or_unknown"
    )


if __name__ == "__main__":
    main()
