#!/usr/bin/env python3
"""Render selected usable crop candidates at final DPI with PyMuPDF."""

from __future__ import annotations

import argparse
import time
from pathlib import Path
from typing import Any

from common import fitz
from crop_recovery_schema import STATUS_USABLE, read_json, slugify_id, write_json


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "render selected crop")
    p.add_argument("--pdf", required=True, help="Path to the source PDF.")
    p.add_argument("--selected", required=True, help="Scored or selected candidates JSON.")
    p.add_argument("--out", required=True, help="Output directory for final rendered crops.")
    p.add_argument("--dpi", type=int, default=300, help="Final render DPI.")
    return p


def load_selected(path: Path) -> list[dict[str, Any]]:
    payload = read_json(path)
    if isinstance(payload, dict) and isinstance(payload.get("selected_candidates"), list):
        return [item for item in payload["selected_candidates"] if isinstance(item, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("candidates"), list):
        usable = [item for item in payload["candidates"] if isinstance(item, dict) and item.get("status") == STATUS_USABLE]
        grouped: dict[str, list[dict[str, Any]]] = {}
        for item in usable:
            grouped.setdefault(str(item.get("target_id", "")), []).append(item)
        selected = []
        for items in grouped.values():
            items.sort(key=lambda item: -float(item.get("score", 0.0)))
            selected.append(items[0])
        return selected
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []


def output_filename(candidate: dict[str, Any]) -> str:
    target_id = str(candidate.get("target_id") or candidate.get("candidate_id") or "crop")
    strategy = str(candidate.get("strategy") or "selected")
    return f"{slugify_id(target_id)}__{slugify_id(strategy)}.png"


def main() -> None:
    start = time.perf_counter()
    args = parser().parse_args()
    if fitz is None:
        raise SystemExit("PyMuPDF is required for crop rendering.")

    doc = fitz.open(str(Path(args.pdf).expanduser()))
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    selected = [candidate for candidate in load_selected(Path(args.selected).expanduser()) if candidate.get("status") == STATUS_USABLE]
    rendered: list[dict[str, Any]] = []
    warnings: list[str] = []
    for candidate in selected:
        try:
            page = doc[int(candidate["page_index"])]
            bbox = [float(v) for v in candidate["bbox"]]
            output_path = out_dir / output_filename(candidate)
            pix = page.get_pixmap(clip=fitz.Rect(bbox), dpi=args.dpi, alpha=False)
            pix.save(str(output_path))
            item = dict(candidate)
            item["rendered_path"] = str(output_path)
            item["final_dpi"] = args.dpi
            rendered.append(item)
        except Exception as exc:
            warnings.append(f"Render failed for {candidate.get('candidate_id', '')}: {exc}")

    elapsed = time.perf_counter() - start
    metadata = {
        "status": "ok",
        "script": "render_selected_crop.py",
        "source_selected": str(args.selected),
        "summary": {
            "selected_loaded": len(selected),
            "rendered": len(rendered),
            "warnings": len(warnings),
        },
        "timing": {"elapsed_seconds": round(elapsed, 3)},
        "warnings": warnings,
        "rendered": rendered,
    }
    write_json(out_dir / "selected_rendered.json", metadata)
    print(f"Rendered metadata written: {out_dir / 'selected_rendered.json'}")
    print(f"Summary: {len(rendered)} rendered, {len(warnings)} warnings, {elapsed:.3f}s")


if __name__ == "__main__":
    main()
