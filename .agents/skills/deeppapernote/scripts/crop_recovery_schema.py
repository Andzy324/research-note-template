#!/usr/bin/env python3
"""Shared schema helpers for DeepPaperNote crop recovery artifacts."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


STATUS_USABLE = "usable"
STATUS_NEEDS_REVIEW = "needs_review"
STATUS_REJECT = "reject"
VALID_STATUSES = {STATUS_USABLE, STATUS_NEEDS_REVIEW, STATUS_REJECT}
BBOX_UNITS_PDF_POINTS = "pdf_points"


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def slugify_id(text: str, *, fallback: str = "crop_target", max_length: int = 0) -> str:
    value = normalize_space(text).lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    if not value:
        return fallback
    if max_length and len(value) > max_length:
        import hashlib

        digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:8]
        keep = max(1, max_length - len(digest) - 1)
        value = f"{value[:keep].rstrip('_')}_{digest}"
    return value


def infer_target_type(display_name: str, placeholder_text: str = "") -> str:
    text = f"{display_name} {placeholder_text}".strip().lower()
    if text.startswith("table") or re.search(r"\btable\s*\d+", text):
        return "table"
    if text.startswith("fig") or re.search(r"\bfig(?:ure)?\.?\s*\d+", text):
        return "figure"
    return "unknown"


def bbox_is_valid(bbox: list[float] | tuple[float, ...], *, page_width: float | None = None, page_height: float | None = None) -> bool:
    if len(bbox) != 4:
        return False
    try:
        x0, y0, x1, y1 = [float(v) for v in bbox]
    except Exception:
        return False
    if x1 <= x0 or y1 <= y0:
        return False
    if page_width is not None and (x0 < 0 or x1 > page_width):
        return False
    if page_height is not None and (y0 < 0 or y1 > page_height):
        return False
    return True


def normalize_bbox(bbox: list[float] | tuple[float, ...]) -> list[float]:
    if not bbox_is_valid(bbox):
        raise ValueError(f"Invalid bbox: {bbox!r}")
    return [float(v) for v in bbox]


def make_target(
    *,
    display_name: str,
    paper_short_name: str,
    note_path: str,
    placeholder_text: str = "",
    caption_hint: str = "",
    label_hint: str = "",
    page_hint: int | None = None,
    required_text: list[str] | None = None,
    forbidden_text: list[str] | None = None,
    target_id: str = "",
) -> dict[str, Any]:
    display_name = normalize_space(display_name)
    target_type = infer_target_type(display_name, placeholder_text)
    if not target_id:
        target_id = slugify_id(display_name, fallback="crop_target")
    target: dict[str, Any] = {
        "target_id": target_id,
        "paper_short_name": normalize_space(paper_short_name),
        "type": target_type,
        "display_name": display_name,
        "caption_hint": normalize_space(caption_hint),
        "label_hint": normalize_space(label_hint),
        "page_hint": page_hint,
        "required_text": [normalize_space(v) for v in (required_text or []) if normalize_space(v)],
        "forbidden_text": [normalize_space(v) for v in (forbidden_text or []) if normalize_space(v)],
        "note_path": str(note_path),
        "placeholder_text": normalize_space(placeholder_text),
    }
    return target


def make_candidate(
    *,
    candidate_id: str,
    target_id: str,
    provider: str,
    strategy: str,
    page_index: int,
    bbox: list[float] | tuple[float, ...],
    caption_bbox: list[float] | tuple[float, ...] | None = None,
    score: float = 0.0,
    status: str = STATUS_NEEDS_REVIEW,
    evidence: dict[str, Any] | None = None,
    rendered_path: str = "",
    thumbnail_path: str = "",
) -> dict[str, Any]:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid crop status: {status}")
    candidate: dict[str, Any] = {
        "candidate_id": normalize_space(candidate_id),
        "target_id": normalize_space(target_id),
        "provider": normalize_space(provider),
        "strategy": normalize_space(strategy),
        "page_index": int(page_index),
        "bbox": normalize_bbox(bbox),
        "caption_bbox": normalize_bbox(caption_bbox) if caption_bbox else [],
        "bbox_units": BBOX_UNITS_PDF_POINTS,
        "score": float(score),
        "status": status,
        "evidence": evidence or {"positive": [], "negative": []},
        "rendered_path": str(rendered_path),
        "thumbnail_path": str(thumbnail_path),
    }
    return candidate


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).expanduser().read_text(encoding="utf-8"))


def write_json(path: str | Path, payload: Any) -> None:
    output = Path(path).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def self_test() -> None:
    target = make_target(
        display_name="Table 3",
        paper_short_name="PhysForge",
        note_path="PhysForge.md",
        placeholder_text="Current status: Placeholder retained.",
        required_text=["Method", "PhysForge"],
    )
    assert target["target_id"] == "table_3"
    assert target["type"] == "table"
    assert bbox_is_valid([0, 1, 10, 20])
    assert not bbox_is_valid([0, 1, 0, 20])
    candidate = make_candidate(
        candidate_id="table_3_pymupdf_001",
        target_id=target["target_id"],
        provider="pymupdf",
        strategy="same_column_above_caption",
        page_index=5,
        bbox=[72, 120, 520, 350],
        status=STATUS_USABLE,
        score=0.9,
    )
    assert candidate["status"] == STATUS_USABLE
    assert candidate["bbox_units"] == BBOX_UNITS_PDF_POINTS
    try:
        make_candidate(
            candidate_id="bad",
            target_id="table_3",
            provider="pymupdf",
            strategy="bad",
            page_index=0,
            bbox=[0, 0, 1, 1],
            status="maybe",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("invalid status did not fail")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__ or "crop recovery schema")
    parser.add_argument("--self-test", action="store_true", help="Run schema helper self-test.")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("crop_recovery_schema self-test ok")
        return
    parser.print_help()


if __name__ == "__main__":
    main()
