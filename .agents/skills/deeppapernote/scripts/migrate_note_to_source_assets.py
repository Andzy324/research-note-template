#!/usr/bin/env python3
"""Replace legacy page_* note image links with recovered arXiv source assets."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from crop_recovery_schema import slugify_id
from float_match import (
    build_match_query,
    collect_callout_context,
    find_source_record,
    index_source_floats,
    record_kind,
    target_from_text,
)
from image_link_index import (
    count_link_in_note,
    resolve_reference_root,
    projected_reference_count_to_image_after_note_replacements,
    scan_image_references,
    total_image_reference_count,
)


ARXIV_FIELD_RE = re.compile(r"^\s*arxiv\s*:\s*[\"']?([^\"'\n]+)", re.IGNORECASE | re.MULTILINE)
ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf|e-print)/(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)
ARXIV_ID_RE = re.compile(r"\b(\d{4}\.\d{4,5}(?:v\d+)?)\b")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\((images/[^)]+)\)")
STATUS_RE = re.compile(r"^(\s*>\s*Current status:\s*).*$", re.IGNORECASE)
PDF_CAPTION_RE = re.compile(r"\b(Fig(?:ure)?|Table)\.?\s*([0-9]+)\.\s+(.+?)(?=\s+(?:Fig(?:ure)?|Table)\.?\s*[0-9]+\.|\s+[0-9]\.\s+[A-Z]|$)", re.IGNORECASE)
PAGE_FIGURE_FILENAME_RE = re.compile(r"^(?:.*_)?page_(\d+)_fig_(figure|fig|table)_([0-9]+)(?:[_-].*)?\.[A-Za-z0-9]+$", re.IGNORECASE)
PAGE_NUMBER_RE = re.compile(r"^(?:.*_)?page_(\d+)_", re.IGNORECASE)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "migrate note to source assets")
    p.add_argument("--note", required=True, help="Markdown note path.")
    p.add_argument("--source-root", default="tmp/DeepPaperNote/arxiv_source", help="Root containing source recovery dirs.")
    p.add_argument("--out", default="", help="Optional JSON report path.")
    p.add_argument("--apply", action="store_true", help="Modify the note and copy source images.")
    p.add_argument(
        "--delete-replaced-page-crops",
        action="store_true",
        help="After a successful --apply replacement, delete old page_* files when no Markdown references remain.",
    )
    p.add_argument(
        "--reference-root",
        default="",
        help="Root to scan for remaining Markdown image references (default: vault root via .obsidian).",
    )
    p.add_argument(
        "--pdf-assets-root",
        default="tmp/DeepPaperNote",
        help="Root containing *_assets.json files from extract_pdf_assets.py.",
    )
    p.add_argument(
        "--min-replacement-score",
        type=float,
        default=0.0,
        help="Skip otherwise matched replacements below this score. Useful for conservative apply runs.",
    )
    p.add_argument(
        "--replace-skipped-with-manual-placeholders",
        action="store_true",
        help="In --apply mode, replace skipped old page_* links with manual screenshot placeholder paths from manual_screenshot_tasks.",
    )
    return p


def extract_arxiv_id(text: str) -> str:
    for match in ARXIV_FIELD_RE.finditer(text):
        found = ARXIV_ID_RE.search(match.group(1))
        if found:
            return found.group(1)
    found = ARXIV_URL_RE.search(text)
    return found.group(1) if found else ""


def find_source_dir(note_path: Path, source_root: Path, arxiv_id: str) -> Path | None:
    candidates = [source_root / note_path.stem]
    if arxiv_id and source_root.is_dir():
        candidates.extend(
            path
            for path in source_root.iterdir()
            if path.is_dir() and (path / f"arxiv-{arxiv_id}.src").exists()
        )
    for path in candidates:
        if (path / "source_floats.json").exists():
            return path
    return None


def load_source_floats(source_dir: Path) -> tuple[list[dict[str, Any]], dict[tuple[str, int], dict[str, Any]], dict[str, dict[str, Any]]]:
    payload = json.loads((source_dir / "source_floats.json").read_text(encoding="utf-8"))
    floats = [record for record in payload.get("floats", []) if str(record.get("type", "")).lower() in {"figure", "table"}]
    by_order, by_label = index_source_floats(floats)
    return floats, by_order, by_label


def normalized_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def legacy_page_crop_name(link: str) -> bool:
    name = Path(link).name
    return bool(PAGE_NUMBER_RE.match(name))


def canonical_page_crop_name(link: str) -> str:
    name = Path(link).name
    match = re.search(r"page_\d+_fig_.+$", name, re.IGNORECASE)
    return match.group(0) if match else name


def find_pdf_assets_json(note_path: Path, pdf_assets_root: Path) -> Path | None:
    """Find the prior extract_pdf_assets.py report for this note if it exists."""
    if not pdf_assets_root.exists():
        return None

    stem = note_path.stem
    direct_candidates = [
        pdf_assets_root / stem / f"{stem}_assets.json",
        pdf_assets_root / stem.lower() / f"{stem.lower()}_assets.json",
    ]
    for candidate in direct_candidates:
        if candidate.exists():
            return candidate

    note_key = normalized_name(stem)
    matches: list[Path] = []
    for candidate in pdf_assets_root.glob("*/*_assets.json"):
        parent_key = normalized_name(candidate.parent.name)
        file_key = normalized_name(candidate.stem.replace("_assets", ""))
        if note_key and (note_key in parent_key or note_key in file_key or parent_key in note_key or file_key in note_key):
            matches.append(candidate)
            continue
        try:
            payload = json.loads(candidate.read_text(encoding="utf-8"))
        except Exception:
            continue
        paper_id = normalized_name(str(payload.get("paper_id", "")))
        pdf_path = normalized_name(str(payload.get("pdf_path", "")))
        paper_id_match = bool(paper_id) and (note_key in paper_id or paper_id in note_key)
        pdf_path_match = bool(pdf_path) and len(note_key) >= 5 and note_key in pdf_path
        if note_key and (paper_id_match or pdf_path_match):
            matches.append(candidate)
    return sorted(matches, key=lambda p: len(str(p)))[0] if matches else None


def load_pdf_caption_by_filename(note_path: Path, pdf_assets_root: Path) -> tuple[dict[str, str], str]:
    assets_json = find_pdf_assets_json(note_path, pdf_assets_root)
    if assets_json is None:
        return {}, ""
    try:
        payload = json.loads(assets_json.read_text(encoding="utf-8"))
    except Exception:
        return {}, str(assets_json)
    captions: dict[str, str] = {}
    for item in payload.get("figure_assets", []) or []:
        filename = str(item.get("filename", "")).strip()
        caption = str(item.get("caption_text", "")).strip()
        if not filename or not caption:
            continue
        current = captions.get(filename, "")
        if len(caption) > len(current):
            captions[filename] = caption
    caption_by_page_label: dict[tuple[int, str, int], str] = {}
    for page in payload.get("page_assets", []) or []:
        try:
            page_number = int(page.get("page_number", 0) or 0)
        except Exception:
            continue
        page_text = re.sub(r"\s+", " ", str(page.get("page_text", "") or "")).strip()
        if page_number <= 0 or not page_text:
            continue
        for match in PDF_CAPTION_RE.finditer(page_text):
            kind = "table" if match.group(1).lower().startswith("table") else "figure"
            order = int(match.group(2))
            caption = f"{'Table' if kind == 'table' else 'Figure'} {order}. {match.group(3).strip()}"
            key = (page_number, kind, order)
            current = caption_by_page_label.get(key, "")
            if len(caption) > len(current):
                caption_by_page_label[key] = caption
    for filename in list(captions):
        match = PAGE_FIGURE_FILENAME_RE.match(filename)
        if not match:
            continue
        page_number = int(match.group(1))
        kind = "table" if match.group(2).lower() == "table" else "figure"
        order = int(match.group(3))
        caption_by_page_label.setdefault((page_number, kind, order), captions[filename])
    for (page_number, kind, order), caption in caption_by_page_label.items():
        label = "table" if kind == "table" else "figure"
        aliases = [
            f"page_{page_number:03d}_fig_{label}_{order}.png",
            f"page_{page_number:03d}_fig_{label}_{order}_separate.png",
        ]
        if kind == "figure":
            aliases.append(f"page_{page_number:03d}_fig_fig_{order}.png")
        for alias in aliases:
            if alias not in captions:
                captions[alias] = caption
    return captions, str(assets_json)


def source_asset_for(record: dict[str, Any]) -> Path | None:
    if record.get("type") == "figure":
        assets = record.get("recovered_assets") or []
        return Path(str(assets[0])) if assets else None
    if record.get("type") == "table":
        if record.get("render_status") == "rendered_png" and record.get("rendered_table_path"):
            return Path(str(record.get("rendered_table_path")))
        fallback = record.get("graphics_fallback_path")
        if fallback:
            return Path(str(fallback))
        graphics = record.get("recovered_graphics_assets") or []
        return Path(str(graphics[0])) if graphics else None
    return None


def note_asset_name(record: dict[str, Any], source_asset: Path) -> str:
    prefix = "source_fig" if record_kind(record) == "figure" else "source_table"
    order = int(record.get("order", 0))
    label = str(record.get("label") or source_asset.stem or record.get("display_name") or record.get("caption"))
    return f"{prefix}_{order:02d}_{slugify_id(label, fallback=source_asset.stem)}{source_asset.suffix.lower() or '.png'}"


def manual_asset_name(target_type: str, target_order: int, *, record: dict[str, Any] | None = None, old_link: str = "") -> str:
    prefix = "manual_fig" if target_type == "figure" else "manual_table"
    label = ""
    if record is not None:
        label = str(record.get("label") or record.get("display_name") or record.get("caption") or "")
    if not label:
        label = Path(old_link).stem
    slug = slugify_id(label, fallback=f"{target_type}_{target_order}")
    return f"{prefix}_{target_order:02d}_{slug}.png"


def page_hint_from_link(old_link: str) -> int | None:
    match = PAGE_NUMBER_RE.match(Path(old_link).name)
    if not match:
        return None
    return int(match.group(1))


def build_manual_screenshot_task(
    *,
    note_path: Path,
    line: int,
    old_link: str,
    target_type: str | None = None,
    target_order: int | None = None,
    reason: str,
    match_method: str = "",
    match_score: float = 0.0,
    pdf_caption: str = "",
    record: dict[str, Any] | None = None,
    context: dict[str, str] | None = None,
) -> dict[str, Any]:
    context = context or {}
    if target_type is None or target_order is None:
        parsed = target_from_text(str(context.get("title", ""))) or target_from_text(Path(old_link).stem)
        if parsed:
            target_type, target_order = parsed
    target_type = target_type or "unknown"
    target_order = int(target_order or 0)
    filename = manual_asset_name(target_type, target_order, record=record, old_link=old_link)
    relative_save_path = f"images/{filename}"
    absolute_save_path = note_path.parent / relative_save_path
    display = f"{'Table' if target_type == 'table' else 'Figure'} {target_order}" if target_order else target_type
    source_caption = str(record.get("caption", "") if record else "")
    source_label = str(record.get("label", "") if record else "")
    page_hint = page_hint_from_link(old_link)
    instructions = [
        f"Open the official PDF around page {page_hint} and manually screenshot/crop {display}." if page_hint else f"Open the official PDF and manually screenshot/crop {display}.",
        "Save the clean crop at the exact suggested path.",
        "After saving, replace the old Markdown image link with the suggested embed.",
        "Avoid including neighboring captions, prose columns, page headers, or unrelated subfigures.",
    ]
    if source_caption:
        instructions.append("Use the source caption below as the identity check; do not rely on PDF order alone.")
    elif pdf_caption:
        instructions.append("Use the PDF caption below as the identity check, but verify visually before replacing.")
    return {
        "line": line,
        "target": [target_type, target_order] if target_order else [target_type],
        "old_link": old_link,
        "reason": reason,
        "match_method": match_method,
        "match_score": round(float(match_score or 0.0), 4),
        "page_hint": page_hint,
        "note_path": str(note_path),
        "suggested_save_path": relative_save_path,
        "suggested_absolute_save_path": str(absolute_save_path),
        "suggested_embed": f"![{display}]({relative_save_path})",
        "source_label": source_label,
        "source_caption": source_caption,
        "pdf_caption": pdf_caption,
        "callout_title": str(context.get("title", "")),
        "instructions": instructions,
    }


def update_status_lines(lines: list[str], image_line_indexes: set[int], replacements: dict[int, dict[str, Any]]) -> list[str]:
    output = list(lines)
    for image_index in sorted(image_line_indexes):
        replacement = replacements.get(image_index)
        if not replacement:
            continue
        for idx in range(image_index, max(-1, image_index - 12), -1):
            if STATUS_RE.match(output[idx]):
                prefix = STATUS_RE.match(output[idx]).group(1)  # type: ignore[union-attr]
                record = replacement["record"]
                if record_kind(record) == "table":
                    label = record.get("label") or record.get("display_name")
                    output[idx] = f"{prefix}Rendered from arXiv source table block `{label}`; caption is kept in the note and the image contains the table body."
                else:
                    label = record.get("label") or record.get("display_name")
                    output[idx] = f"{prefix}Recovered from arXiv source figure asset `{label}`."
                break
    return output


def update_manual_status_lines(lines: list[str], image_line_indexes: set[int], tasks: dict[int, dict[str, Any]]) -> list[str]:
    output = list(lines)
    for image_index in sorted(image_line_indexes):
        task = tasks.get(image_index)
        if not task:
            continue
        expected_target = ""
        target = task.get("target")
        if isinstance(target, list) and len(target) >= 2:
            expected_target = f"{target[0]} {target[1]}".lower()
        elif isinstance(target, str):
            expected_target = target.lower()
        for idx in range(image_index, max(-1, image_index - 12), -1):
            if CALLOUT_RE.match(output[idx]):
                callout_title = CALLOUT_RE.match(output[idx]).group(1).strip().lower()  # type: ignore[union-attr]
                if expected_target and expected_target not in callout_title:
                    break
            if STATUS_RE.match(output[idx]):
                prefix = STATUS_RE.match(output[idx]).group(1)  # type: ignore[union-attr]
                save_path = task.get("suggested_save_path", "")
                reason = task.get("reason", "")
                output[idx] = f"{prefix}Manual screenshot required; save a clean crop to `{save_path}` ({reason})."
                break
    return output


def replace_image_link(
    *,
    line: str,
    match: re.Match[str],
    offset: int,
    new_link: str,
) -> tuple[str, int]:
    start, end = match.span(2)
    start += offset
    end += offset
    updated = line[:start] + new_link + line[end:]
    return updated, offset + len(new_link) - (end - start)


def process_page_crop_deletions(
    *,
    note_path: Path,
    reference_root: Path,
    replacements: list[dict[str, Any]],
    apply: bool,
    delete_replaced: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (deleted, delete_skipped, would_delete)."""
    deleted: list[dict[str, Any]] = []
    delete_skipped: list[dict[str, Any]] = []
    would_delete: list[dict[str, Any]] = []
    if not delete_replaced or not replacements:
        return deleted, delete_skipped, would_delete

    replacement_counts = Counter(str(item["old_link"]) for item in replacements)
    for old_link, replacement_count in replacement_counts.items():
        if not legacy_page_crop_name(old_link):
            delete_skipped.append({"old_link": old_link, "reason": "not_page_crop"})
            continue
        image_path = note_path.parent / old_link
        if not image_path.exists():
            delete_skipped.append({"old_link": old_link, "reason": "file_missing"})
            continue

        if apply:
            remaining_refs = total_image_reference_count(reference_root, image_path)
        else:
            remaining_refs = projected_reference_count_to_image_after_note_replacements(
                reference_root,
                note_path,
                image_path,
                old_link,
                replacements_in_note=replacement_count,
            )

        ref_locations = scan_image_references(reference_root, image_path) if remaining_refs else []
        entry = {
            "old_link": old_link,
            "path": str(image_path),
            "remaining_references": remaining_refs,
            "reference_locations": ref_locations[:8],
        }

        if remaining_refs > 0:
            delete_skipped.append({**entry, "reason": "still_referenced"})
            continue

        if apply:
            image_path.unlink()
            deleted.append({**entry, "reason": "deleted"})
        else:
            would_delete.append({**entry, "reason": "would_delete_after_apply"})

    return deleted, delete_skipped, would_delete


def migrate(
    note_path: Path,
    source_root: Path,
    *,
    apply: bool,
    delete_replaced: bool,
    reference_root: Path,
    pdf_assets_root: Path,
    min_replacement_score: float = 0.0,
    replace_skipped_with_manual_placeholders: bool = False,
) -> dict[str, Any]:
    text = note_path.read_text(encoding="utf-8")
    arxiv_id = extract_arxiv_id(text)
    source_dir = find_source_dir(note_path, source_root, arxiv_id)
    report: dict[str, Any] = {
        "status": "ok",
        "script": "migrate_note_to_source_assets.py",
        "note_path": str(note_path),
        "arxiv_id": arxiv_id,
        "source_dir": str(source_dir) if source_dir else "",
        "reference_root": str(reference_root),
        "pdf_assets_root": str(pdf_assets_root),
        "pdf_assets_json": "",
        "min_replacement_score": min_replacement_score,
        "apply": apply,
        "replace_skipped_with_manual_placeholders": replace_skipped_with_manual_placeholders,
        "delete_replaced_page_crops": delete_replaced,
        "replacements": [],
        "skipped": [],
        "manual_screenshot_tasks": [],
        "manual_placeholder_replacements": [],
        "deleted": [],
        "delete_skipped": [],
        "would_delete": [],
    }
    if source_dir is None:
        report["status"] = "no_source_floats"
        return report

    floats, by_order, by_label = load_source_floats(source_dir)
    pdf_caption_by_filename, pdf_assets_json = load_pdf_caption_by_filename(note_path, pdf_assets_root)
    report["pdf_assets_json"] = pdf_assets_json
    lines = text.splitlines()
    replacements_by_line: dict[int, dict[str, Any]] = {}
    manual_placeholders_by_line: dict[int, dict[str, Any]] = {}
    copied: dict[str, str] = {}
    changed = False
    for line_index, line in enumerate(lines):
        image_matches = list(IMAGE_RE.finditer(line))
        if not image_matches:
            continue
        new_line = line
        offset = 0
        for match in image_matches:
            alt, old_link = match.group(1), match.group(2)
            if not legacy_page_crop_name(old_link):
                continue
            context = collect_callout_context(lines, line_index)
            target = target_from_text(alt) or target_from_text(context.get("title", "")) or target_from_text(context.get("original_figure", ""))
            if not target:
                skipped = {"line": line_index + 1, "old_link": old_link, "reason": "no_figure_or_table_number"}
                report["skipped"].append(skipped)
                task = build_manual_screenshot_task(
                    note_path=note_path,
                    line=line_index + 1,
                    old_link=old_link,
                    reason="no_figure_or_table_number",
                    context=context,
                )
                report["manual_screenshot_tasks"].append(task)
                if apply and replace_skipped_with_manual_placeholders:
                    new_line, offset = replace_image_link(
                        line=new_line,
                        match=match,
                        offset=offset,
                        new_link=str(task["suggested_save_path"]),
                    )
                    changed = True
                    manual_placeholders_by_line[line_index] = task
                    report["manual_placeholder_replacements"].append(
                        {
                            "line": line_index + 1,
                            "old_link": old_link,
                            "new_link": task["suggested_save_path"],
                            "reason": task["reason"],
                        }
                    )
                continue
            target_type, target_order = target
            pdf_caption = pdf_caption_by_filename.get(Path(old_link).name, "") or pdf_caption_by_filename.get(canonical_page_crop_name(old_link), "")
            query = pdf_caption or build_match_query(alt, context)
            record, match_method, match_score = find_source_record(
                floats,
                by_order,
                by_label,
                target_type=target_type,
                target_order=target_order,
                query=query,
                context_labels=context.get("labels", []),
                allow_cross_order_caption_identity=bool(pdf_caption),
            )
            if record is None:
                if match_method == "caption_number_mismatch":
                    reason = "caption_match_number_mismatch"
                elif (target_type, target_order) not in by_order:
                    reason = "source_float_missing"
                else:
                    reason = "source_match_not_confident"
                skipped = {
                    "line": line_index + 1,
                    "old_link": old_link,
                    "target": list(target),
                    "reason": reason,
                    "match_method": match_method,
                    "match_score": round(match_score, 4),
                    "pdf_caption_used": bool(pdf_caption),
                }
                report["skipped"].append(skipped)
                task = build_manual_screenshot_task(
                    note_path=note_path,
                    line=line_index + 1,
                    old_link=old_link,
                    target_type=target_type,
                    target_order=target_order,
                    reason=reason,
                    match_method=match_method,
                    match_score=match_score,
                    pdf_caption=pdf_caption,
                    context=context,
                )
                report["manual_screenshot_tasks"].append(task)
                if apply and replace_skipped_with_manual_placeholders:
                    new_line, offset = replace_image_link(
                        line=new_line,
                        match=match,
                        offset=offset,
                        new_link=str(task["suggested_save_path"]),
                    )
                    changed = True
                    manual_placeholders_by_line[line_index] = task
                    report["manual_placeholder_replacements"].append(
                        {
                            "line": line_index + 1,
                            "old_link": old_link,
                            "new_link": task["suggested_save_path"],
                            "target": list(target),
                            "reason": task["reason"],
                            "suggested_absolute_save_path": task["suggested_absolute_save_path"],
                        }
                    )
                continue
            source_asset = source_asset_for(record)
            if match_score < min_replacement_score:
                reason = "match_score_below_threshold"
                skipped = {
                    "line": line_index + 1,
                    "old_link": old_link,
                    "target": list(target),
                    "source_label": record.get("label", ""),
                    "reason": reason,
                    "match_method": match_method,
                    "match_score": round(match_score, 4),
                    "min_replacement_score": min_replacement_score,
                    "pdf_caption_used": bool(pdf_caption),
                }
                report["skipped"].append(skipped)
                task = build_manual_screenshot_task(
                    note_path=note_path,
                    line=line_index + 1,
                    old_link=old_link,
                    target_type=target_type,
                    target_order=target_order,
                    reason=reason,
                    match_method=match_method,
                    match_score=match_score,
                    pdf_caption=pdf_caption,
                    record=record,
                    context=context,
                )
                report["manual_screenshot_tasks"].append(task)
                if apply and replace_skipped_with_manual_placeholders:
                    new_line, offset = replace_image_link(
                        line=new_line,
                        match=match,
                        offset=offset,
                        new_link=str(task["suggested_save_path"]),
                    )
                    changed = True
                    manual_placeholders_by_line[line_index] = task
                    report["manual_placeholder_replacements"].append(
                        {
                            "line": line_index + 1,
                            "old_link": old_link,
                            "new_link": task["suggested_save_path"],
                            "target": list(target),
                            "reason": task["reason"],
                            "suggested_absolute_save_path": task["suggested_absolute_save_path"],
                        }
                    )
                continue
            if not source_asset or not source_asset.exists():
                reason = "source_asset_missing"
                skipped = {
                    "line": line_index + 1,
                    "old_link": old_link,
                    "target": list(target),
                    "source_label": record.get("label", ""),
                    "reason": reason,
                    "match_method": match_method,
                    "match_score": round(match_score, 4),
                    "pdf_caption_used": bool(pdf_caption),
                }
                report["skipped"].append(skipped)
                task = build_manual_screenshot_task(
                    note_path=note_path,
                    line=line_index + 1,
                    old_link=old_link,
                    target_type=target_type,
                    target_order=target_order,
                    reason=reason,
                    match_method=match_method,
                    match_score=match_score,
                    pdf_caption=pdf_caption,
                    record=record,
                    context=context,
                )
                report["manual_screenshot_tasks"].append(task)
                if apply and replace_skipped_with_manual_placeholders:
                    new_line, offset = replace_image_link(
                        line=new_line,
                        match=match,
                        offset=offset,
                        new_link=str(task["suggested_save_path"]),
                    )
                    changed = True
                    manual_placeholders_by_line[line_index] = task
                    report["manual_placeholder_replacements"].append(
                        {
                            "line": line_index + 1,
                            "old_link": old_link,
                            "new_link": task["suggested_save_path"],
                            "target": list(target),
                            "reason": task["reason"],
                            "suggested_absolute_save_path": task["suggested_absolute_save_path"],
                        }
                    )
                continue
            images_dir = note_path.parent / "images"
            dest_name = note_asset_name(record, source_asset)
            dest = images_dir / dest_name
            new_link = f"images/{dest_name}"
            if apply:
                images_dir.mkdir(parents=True, exist_ok=True)
                if str(source_asset) not in copied:
                    shutil.copy2(source_asset, dest)
                    copied[str(source_asset)] = str(dest)
            new_line, offset = replace_image_link(line=new_line, match=match, offset=offset, new_link=new_link)
            changed = True
            replacements_by_line[line_index] = {"record": record, "old_link": old_link, "new_link": new_link}
            report["replacements"].append(
                {
                    "line": line_index + 1,
                    "target": f"{target_type} {target_order}",
                    "old_link": old_link,
                    "new_link": new_link,
                    "source_asset": str(source_asset),
                    "source_label": record.get("label", ""),
                    "match_method": match_method,
                    "match_score": round(match_score, 4),
                    "pdf_caption_used": bool(pdf_caption),
                }
            )
        lines[line_index] = new_line

    if apply and changed:
        lines = update_status_lines(lines, set(replacements_by_line), replacements_by_line)
        lines = update_manual_status_lines(lines, set(manual_placeholders_by_line), manual_placeholders_by_line)
        note_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    deleted, delete_skipped, would_delete = process_page_crop_deletions(
        note_path=note_path,
        reference_root=reference_root,
        replacements=report["replacements"],
        apply=apply,
        delete_replaced=delete_replaced,
    )
    report["deleted"] = deleted
    report["delete_skipped"] = delete_skipped
    report["would_delete"] = would_delete

    report["summary"] = {
        "replacements": len(report["replacements"]),
        "skipped": len(report["skipped"]),
        "manual_screenshot_tasks": len(report["manual_screenshot_tasks"]),
        "manual_placeholder_replacements": len(report["manual_placeholder_replacements"]),
        "copied_assets": len(copied),
        "deleted": len(deleted),
        "delete_skipped": len(delete_skipped),
        "would_delete": len(would_delete),
        "remaining_page_crop_links_in_note": sum(
            1
            for item in report["replacements"]
            if count_link_in_note(note_path, str(item["old_link"])) > 0
        )
        if apply
        else 0,
    }
    return report


def main() -> None:
    args = parser().parse_args()
    note_path = Path(args.note).expanduser().resolve()
    source_root = Path(args.source_root).expanduser()
    reference_root = resolve_reference_root(note_path, args.reference_root)
    payload = migrate(
        note_path,
        source_root,
        apply=args.apply,
        delete_replaced=args.delete_replaced_page_crops,
        reference_root=reference_root,
        pdf_assets_root=Path(args.pdf_assets_root).expanduser(),
        min_replacement_score=args.min_replacement_score,
        replace_skipped_with_manual_placeholders=args.replace_skipped_with_manual_placeholders,
    )
    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload.get("summary", {"status": payload["status"]}), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
