#!/usr/bin/env python3
"""Generate bounded PyMuPDF crop candidates for DeepPaperNote figure/table targets."""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path
from typing import Any

from common import fitz, normalize_whitespace
from crop_recovery_schema import (
    STATUS_NEEDS_REVIEW,
    bbox_is_valid,
    make_candidate,
    read_json,
    slugify_id,
    write_json,
)


CAPTION_RE = re.compile(r"^((?:fig(?:ure)?|table)\.?\s*\d+[a-z]?)\b", re.IGNORECASE)
SECTION_HEADING_RE = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s+[A-Z][A-Za-z0-9 ,:/()&+-]{3,90}$")
MAX_CANDIDATES_PER_TARGET = 12
THUMBNAIL_DPI = 72


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "generate crop candidates")
    p.add_argument("--pdf", required=True, help="Path to the source PDF.")
    p.add_argument("--targets", required=True, help="Crop targets JSON, usually an audit report.")
    p.add_argument("--out", required=True, help="Output directory for crop candidates.")
    p.add_argument("--max-targets", type=int, default=20, help="Maximum targets to process.")
    p.add_argument("--max-candidates-per-target", type=int, default=MAX_CANDIDATES_PER_TARGET)
    p.add_argument("--thumbnail-dpi", type=int, default=THUMBNAIL_DPI)
    p.add_argument("--include-resolved", action="store_true", help="Also process targets that already have image refs.")
    return p


def load_targets(path: Path, *, include_resolved: bool, max_targets: int) -> tuple[str, list[dict[str, Any]]]:
    payload = read_json(path)
    if isinstance(payload, dict):
        paper_short_name = str(payload.get("paper_short_name") or path.stem)
        raw_targets = payload.get("targets", [])
    elif isinstance(payload, list):
        paper_short_name = path.stem
        raw_targets = payload
    else:
        raise SystemExit(f"Unsupported targets JSON: {path}")

    targets: list[dict[str, Any]] = []
    for target in raw_targets:
        if not isinstance(target, dict):
            continue
        if not include_resolved and target.get("unresolved") is False:
            continue
        targets.append(target)
        if max_targets and len(targets) >= max_targets:
            break
    return paper_short_name, targets


def normalize_label(text: str) -> str:
    value = normalize_whitespace(text).lower()
    match = re.search(r"\b(fig(?:ure)?|table)\.?\s*(\d+[a-z]?)\b", value)
    if not match:
        return ""
    kind = "fig" if match.group(1).startswith("fig") else "table"
    return f"{kind} {match.group(2)}"


def caption_keywords(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z][A-Za-z-]{3,}", text.lower())
    stop = {"figure", "table", "current", "status", "placeholder", "retained", "because", "with", "from", "that"}
    return {w for w in words if w not in stop}


def find_caption_anchors(page) -> list[dict[str, Any]]:
    anchors: list[dict[str, Any]] = []
    data = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        block_lines = block.get("lines", [])
        for line_index, line in enumerate(block_lines):
            spans = line.get("spans", [])
            text = normalize_whitespace("".join(span.get("text", "") for span in spans))
            match = CAPTION_RE.match(text)
            if not match:
                continue
            label = normalize_whitespace(match.group(1))
            x0, y0, x1, y1 = [float(v) for v in line["bbox"]]
            caption_lines = [text]
            prev_bottom = y1
            line_height = max(y1 - y0, 6.0)
            for next_line in block_lines[line_index + 1:]:
                next_spans = next_line.get("spans", [])
                next_text = normalize_whitespace("".join(span.get("text", "") for span in next_spans))
                if not next_text:
                    break
                if CAPTION_RE.match(next_text) or SECTION_HEADING_RE.match(next_text):
                    break
                nb = [float(v) for v in next_line["bbox"]]
                if nb[1] - prev_bottom > line_height * 1.7:
                    break
                # A likely prose paragraph continuation should not be merged
                # into the caption just because PyMuPDF placed it in one block.
                if len(next_text) > 160 and not next_text.startswith("("):
                    break
                x0 = min(x0, nb[0])
                y0 = min(y0, nb[1])
                x1 = max(x1, nb[2])
                y1 = max(y1, nb[3])
                prev_bottom = nb[3]
                caption_lines.append(next_text)
            bbox = (x0, y0, x1, y1)
            anchors.append(
                {
                    "label": label,
                    "normalized_label": normalize_label(label),
                    "kind": "table" if label.lower().startswith("table") else "figure",
                    "bbox": bbox,
                    "text": normalize_whitespace(" ".join(caption_lines)),
                }
            )
    anchors.sort(key=lambda item: (item["bbox"][1], item["bbox"][0]))
    return anchors


def target_anchor_score(target: dict[str, Any], anchor: dict[str, Any], page_index: int) -> float:
    score = 0.0
    target_label = normalize_label(str(target.get("display_name", "")))
    if target_label and target_label == anchor.get("normalized_label"):
        score += 10.0
    if str(target.get("type", "")) and str(target.get("type")) == anchor.get("kind"):
        score += 1.0
    page_hint = target.get("page_hint")
    if isinstance(page_hint, int) and page_hint > 0 and page_hint == page_index + 1:
        score += 2.0
    target_words = caption_keywords(str(target.get("display_name", "")) + " " + str(target.get("caption_hint", "")))
    anchor_words = caption_keywords(str(anchor.get("text", "")))
    score += min(3, len(target_words & anchor_words)) * 0.5
    return score


def collect_visual_rects(page) -> list[tuple[float, float, float, float]]:
    rects: list[tuple[float, float, float, float]] = []
    for image_info in page.get_images(full=True):
        try:
            for rect in page.get_image_rects(int(image_info[0])):
                if not rect.is_empty and not rect.is_infinite and rect.width >= 8 and rect.height >= 8:
                    rects.append((rect.x0, rect.y0, rect.x1, rect.y1))
        except Exception:
            continue
    try:
        for drawing in page.get_drawings():
            rect = fitz.Rect(drawing.get("rect"))
            if not rect.is_empty and not rect.is_infinite and rect.width >= 8 and rect.height >= 8:
                rects.append((rect.x0, rect.y0, rect.x1, rect.y1))
    except Exception:
        pass
    return rects


def collect_text_rows(page) -> list[tuple[float, float, float, float, str]]:
    rows: list[tuple[float, float, float, float, str]] = []
    data = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = normalize_whitespace(" ".join(span.get("text", "") for span in spans))
            if not text:
                continue
            bbox = tuple(float(v) for v in line["bbox"])
            rows.append((bbox[0], bbox[1], bbox[2], bbox[3], text))
    rows.sort(key=lambda row: (row[1], row[0]))
    return rows


def find_section_heading_bboxes(page) -> list[tuple[float, float, float, float, str]]:
    headings = []
    for row in collect_text_rows(page):
        text = row[4]
        if SECTION_HEADING_RE.match(text):
            headings.append(row)
    return headings


def union_rects(rects: list[tuple[float, float, float, float]]) -> tuple[float, float, float, float] | None:
    if not rects:
        return None
    return (
        min(r[0] for r in rects),
        min(r[1] for r in rects),
        max(r[2] for r in rects),
        max(r[3] for r in rects),
    )


def clip_bbox(bbox: tuple[float, float, float, float], page_rect, padding: float = 3.0) -> tuple[float, float, float, float] | None:
    x0, y0, x1, y1 = bbox
    clipped = (
        max(float(page_rect.x0), x0 - padding),
        max(float(page_rect.y0), y0 - padding),
        min(float(page_rect.x1), x1 + padding),
        min(float(page_rect.y1), y1 + padding),
    )
    if not bbox_is_valid(clipped, page_width=float(page_rect.x1), page_height=float(page_rect.y1)):
        return None
    if clipped[2] - clipped[0] < 40 or clipped[3] - clipped[1] < 30:
        return None
    return clipped


def page_column_bounds(page_rect, caption_bbox: tuple[float, float, float, float]) -> tuple[float, float]:
    mid = (float(page_rect.x0) + float(page_rect.x1)) / 2.0
    gutter = 8.0
    caption_mid = (caption_bbox[0] + caption_bbox[2]) / 2.0
    if caption_bbox[0] < mid < caption_bbox[2] or (caption_bbox[2] - caption_bbox[0]) > page_rect.width * 0.55:
        return float(page_rect.x0), float(page_rect.x1)
    if caption_mid < mid:
        return float(page_rect.x0), mid - gutter
    return mid + gutter, float(page_rect.x1)


def add_candidate_bbox(
    bboxes: list[tuple[str, tuple[float, float, float, float]]],
    strategy: str,
    bbox: tuple[float, float, float, float] | None,
    page_rect,
) -> None:
    if bbox is None:
        return
    clipped = clip_bbox(bbox, page_rect)
    if clipped is None:
        return
    for _, existing in bboxes:
        delta = sum(abs(existing[i] - clipped[i]) for i in range(4))
        if delta < 8.0:
            return
    bboxes.append((strategy, clipped))


def candidate_bboxes_for_anchor(page, anchor: dict[str, Any], anchors: list[dict[str, Any]]) -> list[tuple[str, tuple[float, float, float, float]]]:
    page_rect = page.rect
    caption = tuple(anchor["bbox"])
    col_x0, col_x1 = page_column_bounds(page_rect, caption)
    prev_y = float(page_rect.y0)
    next_y = float(page_rect.y1)
    for other in anchors:
        ob = tuple(other["bbox"])
        if ob == caption:
            continue
        if ob[3] <= caption[1]:
            prev_y = max(prev_y, ob[3] + 4.0)
        elif ob[1] >= caption[3]:
            next_y = min(next_y, ob[1] - 4.0)
    for heading in find_section_heading_bboxes(page):
        if heading[1] >= caption[3]:
            next_y = min(next_y, heading[1] - 4.0)

    bboxes: list[tuple[str, tuple[float, float, float, float]]] = []
    add_candidate_bbox(bboxes, "same_column_above_caption", (col_x0, max(prev_y, caption[1] - 260), col_x1, caption[3]), page_rect)
    add_candidate_bbox(bboxes, "same_column_below_caption", (col_x0, caption[1], col_x1, min(next_y, caption[3] + 260)), page_rect)
    add_candidate_bbox(bboxes, "same_column_caption_plus_body", (col_x0, max(prev_y, caption[1] - 170), col_x1, min(next_y, caption[3] + 170)), page_rect)
    add_candidate_bbox(bboxes, "full_width_above_caption", (page_rect.x0, max(prev_y, caption[1] - 280), page_rect.x1, caption[3]), page_rect)
    add_candidate_bbox(bboxes, "full_width_below_caption", (page_rect.x0, caption[1], page_rect.x1, min(next_y, caption[3] + 280)), page_rect)

    near_visuals = []
    same_column_near_visuals = []
    above_visuals = []
    below_visuals = []
    for rect in collect_visual_rects(page):
        y_mid = (rect[1] + rect[3]) / 2.0
        if caption[1] - 320 <= y_mid <= caption[3] + 320:
            near_visuals.append(rect)
            if rect[2] >= col_x0 - 8 and rect[0] <= col_x1 + 8:
                same_column_near_visuals.append(rect)
        if max(prev_y, caption[1] - 340) <= y_mid <= caption[1]:
            above_visuals.append(rect)
        if caption[3] <= y_mid <= min(next_y, caption[3] + 340):
            below_visuals.append(rect)
    visual_union = union_rects(near_visuals + [caption])
    add_candidate_bbox(bboxes, "drawing_or_image_union_near_caption", visual_union, page_rect)
    same_col_visual_union = union_rects(same_column_near_visuals + [caption])
    add_candidate_bbox(bboxes, "same_column_visual_union_near_caption", same_col_visual_union, page_rect)
    add_candidate_bbox(bboxes, "visual_union_above_caption", union_rects(above_visuals + [caption]), page_rect)
    add_candidate_bbox(bboxes, "visual_union_below_caption", union_rects(below_visuals + [caption]), page_rect)

    row_rects = []
    for row in collect_text_rows(page):
        if caption[1] - 260 <= row[1] <= caption[3] + 260 and col_x0 - 10 <= row[0] and row[2] <= col_x1 + 10:
            row_rects.append((row[0], row[1], row[2], row[3]))
    row_union = union_rects(row_rects + [caption])
    add_candidate_bbox(bboxes, "table_row_cluster_near_caption", row_union, page_rect)
    add_candidate_bbox(bboxes, "current_legacy_bbox", (page_rect.x0, max(page_rect.y0, caption[1] - 240), page_rect.x1, min(page_rect.y1, caption[3] + 240)), page_rect)
    return bboxes


def render_thumbnail(page, bbox: tuple[float, float, float, float], output_path: Path, dpi: int) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pix = page.get_pixmap(clip=fitz.Rect(bbox), dpi=dpi, alpha=False)
    pix.save(str(output_path))


def main() -> None:
    start = time.perf_counter()
    args = parser().parse_args()
    if fitz is None:
        raise SystemExit("PyMuPDF is required for crop candidate generation.")

    pdf_path = Path(args.pdf).expanduser()
    targets_path = Path(args.targets).expanduser()
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    paper_short_name, targets = load_targets(
        targets_path,
        include_resolved=args.include_resolved,
        max_targets=args.max_targets,
    )
    doc = fitz.open(str(pdf_path))
    all_page_anchors = [find_caption_anchors(page) for page in doc]
    candidates: list[dict[str, Any]] = []
    warnings: list[str] = []

    for target in targets:
        best: tuple[float, int, dict[str, Any]] | None = None
        for page_index, anchors in enumerate(all_page_anchors):
            for anchor in anchors:
                score = target_anchor_score(target, anchor, page_index)
                if score <= 0:
                    continue
                if best is None or score > best[0]:
                    best = (score, page_index, anchor)
        if best is None:
            warnings.append(f"No caption anchor found for {target.get('display_name')}")
            continue

        _, page_index, anchor = best
        page = doc[page_index]
        bboxes = candidate_bboxes_for_anchor(page, anchor, all_page_anchors[page_index])
        target_id = str(target.get("target_id") or slugify_id(str(target.get("display_name", ""))))
        target_dir = out_dir / target_id
        for idx, (strategy, bbox) in enumerate(bboxes[: args.max_candidates_per_target], start=1):
            candidate_id = f"{target_id}_pymupdf_{strategy}_{idx:02d}"
            thumb_path = target_dir / "thumbnails" / f"{candidate_id}.png"
            try:
                render_thumbnail(page, bbox, thumb_path, args.thumbnail_dpi)
            except Exception as exc:
                warnings.append(f"Thumbnail failed for {candidate_id}: {exc}")
            candidates.append(
                make_candidate(
                    candidate_id=candidate_id,
                    target_id=target_id,
                    provider="pymupdf",
                    strategy=strategy,
                    page_index=page_index,
                    bbox=bbox,
                    caption_bbox=anchor["bbox"],
                    status=STATUS_NEEDS_REVIEW,
                    evidence={
                        "positive": ["caption_anchor_matched"],
                        "negative": [],
                        "caption_anchor": anchor,
                        "target": target,
                    },
                    thumbnail_path=str(thumb_path),
                )
            )

    elapsed = time.perf_counter() - start
    payload = {
        "status": "ok",
        "script": "generate_crop_candidates.py",
        "paper_short_name": paper_short_name,
        "pdf_path": str(pdf_path),
        "targets_path": str(targets_path),
        "summary": {
            "targets_loaded": len(targets),
            "candidates_generated": len(candidates),
            "warnings": len(warnings),
        },
        "timing": {
            "elapsed_seconds": round(elapsed, 3),
            "targets_per_second": round(len(targets) / elapsed, 3) if elapsed > 0 else 0,
        },
        "warnings": warnings,
        "candidates": candidates,
    }
    write_json(out_dir / "candidates.json", payload)
    print(f"Candidates written: {out_dir / 'candidates.json'}")
    print(f"Summary: {len(targets)} targets, {len(candidates)} candidates, {len(warnings)} warnings, {elapsed:.3f}s")


if __name__ == "__main__":
    main()
