#!/usr/bin/env python3
"""Copy a chosen figure candidate into the Obsidian vault and return embed markup."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from common import (
    emit,
    maybe_load_json_record,
    resolve_domain_subdir,
    resolve_note_output_mode,
    resolve_obsidian_note_path,
    runtime_config,
)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "materialize figure asset")
    p.add_argument("--source-image", required=True, help="Source image path selected by the model.")
    p.add_argument("--input", default="", help="Optional metadata JSON path or JSON string.")
    p.add_argument("--title", default="", help="Explicit paper title.")
    p.add_argument("--vault", default="", help="Target Obsidian vault path.")
    p.add_argument(
        "--vault-relative-path",
        default="",
        help="Exact note path relative to the Obsidian vault. Overrides --subdir, --filename, and the default papers directory.",
    )
    p.add_argument("--subdir", default="", help="Vault-relative note subdirectory.")
    p.add_argument("--filename", default="", help="Optional note filename override.")
    p.add_argument("--asset-subdir", default="images", help="Asset folder name relative to the note directory.")
    p.add_argument("--label", default="", help="Optional human-readable label for the figure.")
    p.add_argument("--output", default="", help="JSON output path.")
    return p


def main() -> None:
    args = parser().parse_args()
    record = maybe_load_json_record(args.input) or {}
    title = args.title or str(record.get("title", "")).strip()
    if not title:
        raise SystemExit("materialize_figure_asset.py requires --title or metadata with a title.")

    config = runtime_config()
    if args.vault:
        config["obsidian_vault"] = args.vault
    output_mode, root_root = resolve_note_output_mode(config)
    vault_relative_path = args.vault_relative_path.strip()
    if vault_relative_path:
        if output_mode != "obsidian":
            raise SystemExit("materialize_figure_asset.py requires an Obsidian vault when --vault-relative-path is used.")
        relative_path = Path(vault_relative_path)
        if relative_path.is_absolute():
            raise SystemExit("--vault-relative-path must be relative to the Obsidian vault, not absolute.")
        note_path = (root_root / relative_path).resolve()
        vault_root = root_root.resolve()
        if note_path != vault_root and vault_root not in note_path.parents:
            raise SystemExit("--vault-relative-path must stay inside the Obsidian vault.")
        if note_path.suffix.lower() != ".md":
            raise SystemExit("--vault-relative-path must point to a Markdown file ending in .md.")
        resolved_subdir = str(relative_path.parent) if str(relative_path.parent) != "." else ""
    else:
        resolved_subdir = resolve_domain_subdir(
            config,
            title=title,
            abstract=str(record.get("abstract", "")),
            subdir=args.subdir,
        )

        note_path = resolve_obsidian_note_path(
            config,
            title=title,
            subdir=resolved_subdir,
            filename=args.filename,
        )
    source_image = Path(args.source_image).expanduser().resolve()
    if not source_image.exists():
        raise SystemExit(f"Source image does not exist: {source_image}")

    asset_dir = note_path.parent / args.asset_subdir
    asset_dir.mkdir(parents=True, exist_ok=True)
    dest_image = asset_dir / source_image.name
    shutil.copy2(source_image, dest_image)

    relative_from_note = dest_image.relative_to(note_path.parent)
    relative_markdown_embed = f"![{args.label or source_image.stem}]({relative_from_note.as_posix()})"
    absolute_markdown_embed = f"![{args.label or source_image.stem}]({dest_image})"

    payload = {
        "status": "ok",
        "script": "materialize_figure_asset.py",
        "title": title,
        "note_path": str(note_path),
        "source_image": str(source_image),
        "dest_image_path": str(dest_image),
        "absolute_markdown_embed": absolute_markdown_embed,
        "relative_markdown_embed": relative_markdown_embed,
        "recommended_embed": relative_markdown_embed,
        "label": args.label,
        "output_mode": output_mode,
        "subdir": resolved_subdir,
        "vault_relative_path": str(note_path.relative_to(root_root)) if output_mode == "obsidian" else "",
    }

    if output_mode == "obsidian":
        vault_relative = dest_image.relative_to(root_root)
        payload["vault_relative_image_path"] = vault_relative.as_posix()
        payload["obsidian_embed"] = f"![[{vault_relative.as_posix()}]]"
    emit(payload, args.output)


if __name__ == "__main__":
    main()
