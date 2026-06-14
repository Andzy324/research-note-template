#!/usr/bin/env python3
"""Score PyMuPDF crop candidates and select only conservative usable crops."""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path
from typing import Any

from common import fitz, normalize_whitespace
from crop_recovery_schema import STATUS_NEEDS_REVIEW, STATUS_REJECT, STATUS_USABLE, read_json, write_json


CAPTION_RE = re.compile(r"\b(?:fig(?:ure)?|table)\.?\s*\d+[a-z]?\b", re.IGNORECASE)
SECTION_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:abstract|introduction|related work|method|approach|experiments?|results?|conclusion|references)\b",
    re.IGNORECASE,
)
GENERIC_NUMBERED_HEADING_RE = re.compile(r"^\s*\d+(?:\.\d+)+\.?\s+[A-Z][A-Za-z0-9 ,:/()&+-]{3,90}$")
NUMERIC_RE = re.compile(r"^[+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[eE][+-]?\d+)?%?$")
CRITICAL_NEGATIVES = {
    "other_caption_detected",
    "next_section_heading_detected",
    "neighbor_column_contamination",
    "body_missing",
    "excess_prose_detected",
}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "check crop quality")
    p.add_argument("--pdf", required=True, help="Path to the source PDF.")
    p.add_argument("--candidates", required=True, help="Candidate JSON from generate_crop_candidates.py.")
    p.add_argument("--out", required=True, help="Output scored candidates JSON.")
    p.add_argument("--usable-threshold", type=float, default=0.75)
    return p


def rect_area(bbox: list[float]) -> float:
    return max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])


def normalize_label(text: str) -> str:
    value = normalize_whitespace(text).lower()
    match = re.search(r"\b(fig(?:ure)?|table)\.?\s*(\d+[a-z]?)\b", value)
    if not match:
        return ""
    return ("fig" if match.group(1).startswith("fig") else "table") + f" {match.group(2)}"


def token_set(text: str) -> set[str]:
    stop = {"figure", "table", "current", "status", "placeholder", "retained", "because", "with", "from", "that", "this"}
    return {w for w in re.findall(r"[A-Za-z][A-Za-z-]{3,}", text.lower()) if w not in stop}


def candidate_text(page, bbox: list[float]) -> str:
    try:
        return normalize_whitespace(page.get_text("text", clip=fitz.Rect(bbox)))
    except Exception:
        return ""


def count_table_like_rows(text: str) -> int:
    rows = 0
    for line in text.splitlines():
        tokens = [tok for tok in re.split(r"\s+", line.strip()) if tok]
        if len(tokens) >= 4:
            rows += 1
            continue
        numeric = sum(1 for tok in tokens if NUMERIC_RE.match(tok))
        if len(tokens) >= 2 and numeric >= max(1, len(tokens) // 2):
            rows += 1
    return rows


def visual_signals(page, bbox: list[float]) -> tuple[int, float]:
    crop = fitz.Rect(bbox)
    crop_area = max(1.0, crop.get_area())
    visual_area = 0.0
    count = 0
    for image_info in page.get_images(full=True):
        try:
            rects = page.get_image_rects(int(image_info[0]))
        except Exception:
            continue
        for rect in rects:
            area = (rect & crop).get_area()
            if area > 0:
                count += 1
                visual_area += area
    try:
        for drawing in page.get_drawings():
            rect = fitz.Rect(drawing.get("rect"))
            area = (rect & crop).get_area()
            if area > 0:
                count += 1
                visual_area += area
    except Exception:
        pass
    return count, min(1.0, visual_area / crop_area)


def has_section_heading(text: str) -> bool:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if SECTION_RE.match(stripped) or GENERIC_NUMBERED_HEADING_RE.match(stripped):
            return True
    return False


def score_candidate(candidate: dict[str, Any], doc, usable_threshold: float) -> dict[str, Any]:
    page = doc[int(candidate["page_index"])]
    page_area = max(1.0, float(page.rect.get_area()))
    bbox = [float(v) for v in candidate["bbox"]]
    crop_text = candidate_text(page, bbox)
    evidence = candidate.get("evidence") if isinstance(candidate.get("evidence"), dict) else {}
    target = evidence.get("target") if isinstance(evidence.get("target"), dict) else {}
    display_name = str(target.get("display_name") or candidate.get("target_id") or "")
    target_type = str(target.get("type") or "").lower()
    target_label = normalize_label(display_name)
    labels = [normalize_label(match.group(0)) for match in CAPTION_RE.finditer(crop_text)]
    other_labels = sorted({label for label in labels if label and target_label and label != target_label})
    keywords = token_set(display_name + " " + str(target.get("caption_hint", "")))
    keyword_hits = sorted(keywords & token_set(crop_text))
    visual_count, visual_ratio = visual_signals(page, bbox)
    coverage = rect_area(bbox) / page_area
    table_rows = count_table_like_rows(crop_text)

    positive: list[str] = []
    negative: list[str] = []
    page_width = float(page.rect.width)
    caption_bbox = candidate.get("caption_bbox") if isinstance(candidate.get("caption_bbox"), list) else []
    caption_width_ratio = 0.0
    if len(caption_bbox) == 4 and page_width > 0:
        caption_width_ratio = max(0.0, float(caption_bbox[2]) - float(caption_bbox[0])) / page_width
    bbox_width_ratio = max(0.0, bbox[2] - bbox[0]) / page_width if page_width > 0 else 0.0

    score = 0.35

    if target_label and target_label in labels:
        score += 0.2
        positive.append("target_caption_label_detected")
    if keyword_hits:
        score += min(0.15, 0.04 * len(keyword_hits))
        positive.append("caption_keywords_detected")
    if 0.015 <= coverage <= 0.5:
        score += 0.1
        positive.append("reasonable_area")
    else:
        score -= 0.15
        negative.append("unreasonable_area")
    if target_type == "table":
        if table_rows >= 3:
            score += 0.18
            positive.append("table_body_rows_detected")
        else:
            score -= 0.35
            negative.append("body_missing")
    else:
        if visual_count >= 2 and visual_ratio >= 0.03:
            score += 0.15
            positive.append("visual_body_detected")
        if visual_count <= 1 or visual_ratio < 0.04:
            score -= 0.2
            negative.append("body_missing")

    if other_labels:
        score -= 0.35
        negative.append("other_caption_detected")
    if has_section_heading(crop_text):
        score -= 0.25
        negative.append("next_section_heading_detected")
    if caption_width_ratio and caption_width_ratio < 0.50 and bbox_width_ratio > 0.68:
        score -= 0.35
        negative.append("neighbor_column_contamination")
    if (bbox[2] - bbox[0]) > page.rect.width * 0.68 and len(crop_text) > 900 and len(other_labels) > 0:
        score -= 0.3
        negative.append("neighbor_column_contamination")
    if len(crop_text) > 1000 and target_type == "figure":
        score -= 0.25
        negative.append("excess_prose_detected")
    elif len(crop_text) > 1800 and target_type == "figure":
        score -= 0.2
        negative.append("too_much_text")

    score = max(0.0, min(1.0, score))
    critical = sorted(set(negative) & CRITICAL_NEGATIVES)
    if critical:
        status = STATUS_REJECT
    elif score >= usable_threshold:
        status = STATUS_USABLE
    elif score >= 0.45:
        status = STATUS_NEEDS_REVIEW
    else:
        status = STATUS_REJECT

    candidate["score"] = round(score, 4)
    candidate["status"] = status
    candidate["evidence"] = {
        **evidence,
        "positive": sorted(set(positive)),
        "negative": sorted(set(negative)),
        "critical_negative": critical,
        "quality_metrics": {
            "crop_text_chars": len(crop_text),
            "page_coverage_ratio": round(coverage, 5),
            "table_like_rows": table_rows,
            "visual_rect_count": visual_count,
            "visual_body_ratio": round(visual_ratio, 5),
            "keyword_hits": keyword_hits[:8],
            "caption_labels_in_crop": labels[:8],
        },
    }
    return candidate


def select_best(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        grouped.setdefault(str(candidate.get("target_id", "")), []).append(candidate)
    selected = []
    for target_id, items in grouped.items():
        usable = [item for item in items if item.get("status") == STATUS_USABLE]
        if not usable:
            continue
        usable.sort(key=lambda item: (-float(item.get("score", 0.0)), str(item.get("strategy", ""))))
        selected.append(usable[0])
    selected.sort(key=lambda item: str(item.get("target_id", "")))
    return selected


def main() -> None:
    start = time.perf_counter()
    args = parser().parse_args()
    if fitz is None:
        raise SystemExit("PyMuPDF is required for crop quality scoring.")

    payload = read_json(args.candidates)
    candidates = payload.get("candidates", []) if isinstance(payload, dict) else []
    doc = fitz.open(str(Path(args.pdf).expanduser()))
    scored = [score_candidate(dict(candidate), doc, args.usable_threshold) for candidate in candidates if isinstance(candidate, dict)]
    selected = select_best(scored)
    elapsed = time.perf_counter() - start
    output = {
        "status": "ok",
        "script": "check_crop_quality.py",
        "source_candidates": str(args.candidates),
        "summary": {
            "candidates_scored": len(scored),
            "usable_candidates": sum(1 for item in scored if item.get("status") == STATUS_USABLE),
            "needs_review_candidates": sum(1 for item in scored if item.get("status") == STATUS_NEEDS_REVIEW),
            "reject_candidates": sum(1 for item in scored if item.get("status") == STATUS_REJECT),
            "selected_candidates": len(selected),
        },
        "timing": {"elapsed_seconds": round(elapsed, 3)},
        "selected_candidates": selected,
        "candidates": scored,
    }
    write_json(args.out, output)
    print(f"Scored candidates written: {args.out}")
    print(f"Summary: {len(scored)} scored, {len(selected)} selected, {elapsed:.3f}s")


if __name__ == "__main__":
    main()
