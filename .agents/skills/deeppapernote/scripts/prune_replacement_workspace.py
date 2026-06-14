#!/usr/bin/env python3
"""Prune DeepPaperNote temporary files down to source-replacement essentials."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "prune replacement workspace")
    p.add_argument("--root", default="tmp/DeepPaperNote", help="DeepPaperNote tmp root.")
    p.add_argument("--apply", action="store_true", help="Actually delete files/directories. Default is dry-run.")
    p.add_argument("--out", default="", help="Optional JSON report path.")
    p.add_argument(
        "--include-plugin-cache-reports",
        action="store_true",
        help="Also delete duplicate reports under .agents/skills/deeppapernote/tmp/DeepPaperNote/source_first_migration_reports.",
    )
    return p


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def human_size(value: int) -> str:
    units = ["B", "K", "M", "G", "T"]
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}T"


def file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def dir_size(path: Path) -> int:
    if path.is_file():
        return file_size(path)
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            total += file_size(item)
    return total


def collect_required(root: Path) -> set[Path]:
    required: set[Path] = set()

    for source_floats in root.glob("arxiv_source/*/source_floats.json"):
        required.add(source_floats.resolve())
        try:
            payload = read_json(source_floats)
        except Exception:
            continue
        for record in payload.get("floats", []) or []:
            for key in ("recovered_assets", "recovered_graphics_assets"):
                for raw in record.get(key, []) or []:
                    path = Path(str(raw))
                    if path.exists():
                        required.add(path.resolve())
            for key in ("rendered_table_path", "graphics_fallback_path"):
                raw = record.get(key, "")
                if raw:
                    path = Path(str(raw))
                    if path.exists():
                        required.add(path.resolve())

    for assets_json in root.glob("*/*_assets.json"):
        required.add(assets_json.resolve())

    return required


def classify(path: Path, root: Path) -> str:
    rel = path.relative_to(root)
    parts = rel.parts
    if parts[0] == "assets":
        return "pdf_extract_images"
    if parts[0] == "pdfs":
        return "pdfs"
    if parts[0] == "source_first_migration_reports":
        return "old_migration_reports"
    if parts[0] in {
        "crop_recovery_runs",
        "crop_audit",
        "arxiv_source_availability",
        "arxiv_source_availability_local",
        "source_first_migration_inventory",
    }:
        return parts[0]
    if parts[0] == "arxiv_source" and len(parts) >= 3:
        if parts[2] in {"source", "floats"}:
            return f"arxiv_source/{parts[2]}"
        if parts[2] in {"figures", "tables"}:
            return "arxiv_source/unreferenced_assets_or_builds"
        return "arxiv_source/other_intermediate"
    if len(parts) >= 2 and parts[1].endswith("_assets.json"):
        return "required_pdf_assets_json"
    return "other_pipeline_outputs"


def empty_dirs_bottom_up(root: Path) -> list[Path]:
    dirs = [path for path in root.rglob("*") if path.is_dir()]
    dirs.sort(key=lambda p: len(p.parts), reverse=True)
    return [path for path in dirs if not any(path.iterdir())]


def build_report(root: Path, *, include_plugin_cache_reports: bool) -> dict[str, Any]:
    required = collect_required(root)
    all_files = [path for path in root.rglob("*") if path.is_file()]
    deletable_files = [path for path in all_files if path.resolve() not in required]

    buckets: dict[str, dict[str, Any]] = {}
    for path in deletable_files:
        name = classify(path, root)
        bucket = buckets.setdefault(name, {"files": 0, "size_bytes": 0, "examples": []})
        bucket["files"] += 1
        bucket["size_bytes"] += file_size(path)
        if len(bucket["examples"]) < 8:
            bucket["examples"].append(str(path))

    extra_dirs: list[Path] = []
    if include_plugin_cache_reports:
        plugin_reports = Path(".agents/skills/deeppapernote/tmp/DeepPaperNote/source_first_migration_reports")
        if plugin_reports.exists():
            extra_dirs.append(plugin_reports)
            bucket = buckets.setdefault("duplicate_plugin_cache_reports", {"files": 0, "size_bytes": 0, "examples": []})
            files = [path for path in plugin_reports.rglob("*") if path.is_file()]
            bucket["files"] += len(files)
            bucket["size_bytes"] += sum(file_size(path) for path in files)
            bucket["examples"].extend(str(path) for path in files[:8])

    bucket_list = [
        {
            "bucket": name,
            "files": value["files"],
            "size_bytes": value["size_bytes"],
            "size": human_size(value["size_bytes"]),
            "examples": value["examples"],
        }
        for name, value in buckets.items()
    ]
    bucket_list.sort(key=lambda item: item["size_bytes"], reverse=True)

    return {
        "root": str(root),
        "required_files": len(required),
        "required_size_bytes": sum(file_size(path) for path in required if path.exists()),
        "required_size": human_size(sum(file_size(path) for path in required if path.exists())),
        "deletable_files": len(deletable_files),
        "deletable_size_bytes": sum(file_size(path) for path in deletable_files) + sum(dir_size(path) for path in extra_dirs),
        "deletable_size": human_size(sum(file_size(path) for path in deletable_files) + sum(dir_size(path) for path in extra_dirs)),
        "buckets": bucket_list,
        "deletable_file_paths": [str(path) for path in deletable_files],
        "extra_delete_dirs": [str(path) for path in extra_dirs],
    }


def apply_deletions(report: dict[str, Any]) -> None:
    for raw in report["deletable_file_paths"]:
        path = Path(raw)
        if path.exists() and path.is_file():
            path.unlink()
    for raw in report["extra_delete_dirs"]:
        path = Path(raw)
        if path.exists() and path.is_dir():
            shutil.rmtree(path)
    root = Path(report["root"])
    for path in empty_dirs_bottom_up(root):
        try:
            path.rmdir()
        except OSError:
            pass


def main() -> None:
    args = parser().parse_args()
    root = Path(args.root)
    if not root.exists() or not root.is_dir():
        raise SystemExit(f"Root does not exist or is not a directory: {root}")
    report = build_report(root, include_plugin_cache_reports=args.include_plugin_cache_reports)
    report["apply"] = bool(args.apply)
    if args.apply:
        apply_deletions(report)
    output = {k: v for k, v in report.items() if k != "deletable_file_paths"}
    text = json.dumps(output, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
