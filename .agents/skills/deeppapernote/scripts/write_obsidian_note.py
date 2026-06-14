#!/usr/bin/env python3
"""Write the final Markdown note into an Obsidian-style vault."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote

from common import (
    emit,
    ensure_parent,
    maybe_load_json_record,
    resolve_domain_subdir,
    resolve_note_output_mode,
    resolve_obsidian_note_path,
    runtime_config,
)


MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*]\(([^)]+)\)")
WIKI_IMAGE_RE = re.compile(r"!\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]*)?]]")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "write obsidian note")
    p.add_argument("--input", default="", help="Metadata JSON path or JSON string.")
    p.add_argument("--content-file", default="", help="Path to the final Markdown content.")
    p.add_argument("--content", default="", help="Inline Markdown content.")
    p.add_argument("--stdin", action="store_true", help="Read Markdown content from stdin.")
    p.add_argument("--lint-json", default="", help="Optional lint JSON path. Refuse write if structure, style, or math gate failed.")
    p.add_argument("--title", default="", help="Explicit title override.")
    p.add_argument("--output", default="", help="JSON status output path.")
    p.add_argument("--vault", default="", help="Target Obsidian vault path.")
    p.add_argument(
        "--vault-relative-path",
        default="",
        help="Exact note path relative to the Obsidian vault. Overrides --subdir, --filename, and the default papers directory.",
    )
    p.add_argument("--subdir", default="", help="Vault-relative subdirectory.")
    p.add_argument("--filename", default="", help="Explicit note filename.")
    p.add_argument("--asset-subdir", default="images", help="Asset folder name relative to the note directory.")
    p.add_argument("--paper-id", default="", help="Canonical paper id.")
    return p


def referenced_local_assets(note_text: str, asset_subdir: str) -> list[Path]:
    """Return note-local image paths referenced from Markdown or Wiki embeds."""
    refs: list[Path] = []
    seen: set[str] = set()
    normalized_asset_subdir = asset_subdir.strip().strip("/\\") or "images"

    def add(raw_path: str) -> None:
        raw_path = unquote(raw_path.strip().strip("<>"))
        if not raw_path or "://" in raw_path or raw_path.startswith("#"):
            return
        path = Path(raw_path)
        if path.is_absolute():
            return
        parts = path.parts
        if not parts or parts[0] != normalized_asset_subdir:
            return
        key = path.as_posix()
        if key in seen:
            return
        seen.add(key)
        refs.append(path)

    for match in MARKDOWN_IMAGE_RE.finditer(note_text):
        add(match.group(1).split()[0])
    for match in WIKI_IMAGE_RE.finditer(note_text):
        add(match.group(1))
    return refs


def candidate_asset_roots(config: dict, root_path: Path) -> list[Path]:
    output_dir = str(config.get("output_dir", "tmp/DeepPaperNote")).strip() or "tmp/DeepPaperNote"
    raw_output = Path(output_dir).expanduser()
    roots: list[Path] = []
    if raw_output.is_absolute():
        roots.append(raw_output / "assets")
    else:
        roots.append(root_path / raw_output / "assets")
        roots.append(Path.cwd().resolve() / raw_output / "assets")

    unique_roots: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        resolved = root.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved.exists() and resolved.is_dir():
            unique_roots.append(resolved)
    return unique_roots


def find_candidate_asset(filename: str, roots: list[Path]) -> Path | None:
    for root in roots:
        direct_matches = sorted(root.glob(f"*/images/{filename}"))
        if direct_matches:
            return direct_matches[0]
    for root in roots:
        recursive_matches = sorted(root.rglob(filename))
        if recursive_matches:
            return recursive_matches[0]
    return None


def collect_referenced_assets(note_text: str, target_path: Path, asset_subdir: str, config: dict, root_path: Path) -> tuple[list[dict], list[str]]:
    refs = referenced_local_assets(note_text, asset_subdir)
    roots = candidate_asset_roots(config, root_path)
    copied: list[dict] = []
    missing: list[str] = []
    for ref in refs:
        dest = target_path.parent / ref
        if dest.exists():
            continue
        source = find_candidate_asset(ref.name, roots)
        if source is None:
            missing.append(ref.as_posix())
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        copied.append({"reference": ref.as_posix(), "source": str(source), "dest": str(dest)})
    return copied, missing


def main() -> None:
    args = parser().parse_args()

    record = maybe_load_json_record(args.input) or {}
    title = args.title or str(record.get("title", "")).strip()
    if not title:
        raise SystemExit("write_obsidian_note.py requires --title or metadata with a title.")

    if args.lint_json:
        lint = json.loads(Path(args.lint_json).expanduser().resolve().read_text(encoding="utf-8"))
        if not lint.get("passes_basic_structure", False):
            raise SystemExit("write_obsidian_note.py refused to write note because basic structure lint failed.")
        if not lint.get("passes_style_gate", False):
            raise SystemExit("write_obsidian_note.py refused to write note because style gate failed.")
        if not lint.get("passes_math_gate", False):
            raise SystemExit("write_obsidian_note.py refused to write note because math gate failed.")
        if "passes_figure_gate" in lint and not lint.get("passes_figure_gate", False):
            raise SystemExit("write_obsidian_note.py refused to write note because figure gate failed.")

    if args.content_file:
        note_text = Path(args.content_file).expanduser().resolve().read_text(encoding="utf-8")
    elif args.content:
        note_text = args.content
    elif args.stdin:
        note_text = sys.stdin.read()
    else:
        raise SystemExit("write_obsidian_note.py requires --content-file, --content, or --stdin.")

    config = runtime_config()
    if args.vault:
        config["obsidian_vault"] = args.vault
    output_mode, root_path = resolve_note_output_mode(config)
    vault_relative_path = args.vault_relative_path.strip()
    if vault_relative_path:
        if output_mode != "obsidian":
            raise SystemExit("write_obsidian_note.py requires an Obsidian vault when --vault-relative-path is used.")
        relative_path = Path(vault_relative_path)
        if relative_path.is_absolute():
            raise SystemExit("--vault-relative-path must be relative to the Obsidian vault, not absolute.")
        target_path = (root_path / relative_path).resolve()
        vault_root = root_path.resolve()
        if target_path != vault_root and vault_root not in target_path.parents:
            raise SystemExit("--vault-relative-path must stay inside the Obsidian vault.")
        if target_path.suffix.lower() != ".md":
            raise SystemExit("--vault-relative-path must point to a Markdown file ending in .md.")
        resolved_subdir = str(relative_path.parent) if str(relative_path.parent) != "." else ""
    else:
        resolved_subdir = resolve_domain_subdir(
            config,
            title=title,
            abstract=str(record.get("abstract", "")),
            subdir=args.subdir,
        )

        target_path = resolve_obsidian_note_path(
            config,
            title=title,
            subdir=resolved_subdir,
            filename=args.filename,
        )
    ensure_parent(target_path)
    asset_dir = target_path.parent / args.asset_subdir
    asset_dir.mkdir(parents=True, exist_ok=True)
    copied_assets, missing_assets = collect_referenced_assets(
        note_text,
        target_path,
        args.asset_subdir,
        config,
        root_path,
    )
    if missing_assets:
        missing_list = ", ".join(missing_assets)
        raise SystemExit(f"write_obsidian_note.py refused to write note because referenced local image assets are missing: {missing_list}")
    Path(target_path).write_text(note_text, encoding="utf-8")

    payload = {
        "status": "ok",
        "script": "write_obsidian_note.py",
        "paper_id": args.paper_id or record.get("paper_id", ""),
        "title": title,
        "note_path": str(target_path),
        "subdir": resolved_subdir,
        "images_dir": str(asset_dir),
        "vault_relative_path": str(target_path.relative_to(root_path)) if output_mode == "obsidian" else "",
        "copied_referenced_assets": copied_assets,
        "missing_referenced_assets": missing_assets,
    }
    payload["output_mode"] = output_mode
    payload["base_output_root"] = str(root_path)
    if config.get("obsidian_vault"):
        payload["vault"] = str(Path(config["obsidian_vault"]).expanduser().resolve())
    emit(payload, args.output)


if __name__ == "__main__":
    main()
