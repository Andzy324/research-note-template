#!/usr/bin/env python3
"""Recover figure/table metadata and original figure assets from arXiv source."""

from __future__ import annotations

import argparse
import gzip
import json
import re
import shutil
import subprocess
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from common import DEFAULT_USER_AGENT, fitz, normalize_whitespace
from audit_crop_placeholders import audit_note
from crop_recovery_schema import slugify_id


GRAPHICS_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".eps", ".ps"]
DIRECT_COPY_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
CONVERTIBLE_EXTENSIONS = {".pdf"}
FLOAT_BEGIN_RE = re.compile(
    r"\\begin\{("
    r"figure\*?|table\*?|"
    r"wrapfigure|wraptable|"
    r"sidewaysfigure|sidewaystable|"
    r"SCfigure|SCtable|"
    r"longtable"
    r")\}"
)
CAPTIONOF_RE = re.compile(r"\\captionof\s*\{(figure|table)\}")
INCLUDEGRAPHICS_RE = re.compile(r"\\includegraphics(?:\s*\[([^\]]*)\])?\s*\{([^}]+)\}", re.DOTALL)
OVERPIC_RE = re.compile(r"\\begin\{overpic\}(?:\s*\[([^\]]*)\])?\s*\{([^}]+)\}", re.DOTALL)
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
INPUT_RE = re.compile(r"\\(?:input|include)\s*\{([^}]+)\}")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "recover arxiv source assets")
    p.add_argument("--arxiv-id", required=True, help="arXiv ID, e.g. 2512.10957")
    p.add_argument("--out", required=True, help="Output directory for source recovery artifacts.")
    p.add_argument("--note", default="", help="Optional Markdown note for source-float matching report.")
    p.add_argument("--force-download", action="store_true", help="Re-download source archive even if present.")
    p.add_argument("--render-tables", action="store_true", help="Opt-in: render extracted table blocks with local pdflatex.")
    p.add_argument("--timeout", type=float, default=30.0, help="Download timeout seconds.")
    p.add_argument("--render-dpi", type=int, default=300, help="DPI for converting PDF figure assets to PNG.")
    return p


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def download_source(arxiv_id: str, out_dir: Path, *, force: bool, timeout: float) -> Path:
    archive_path = out_dir / f"arxiv-{arxiv_id}.src"
    if archive_path.exists() and not force:
        return archive_path
    request = urllib.request.Request(
        f"https://arxiv.org/e-print/{arxiv_id}",
        headers={"User-Agent": DEFAULT_USER_AGENT},
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        archive_path.write_bytes(response.read())
    return archive_path


def safe_extract_tar(archive: Path, dest: Path) -> None:
    dest_resolved = dest.resolve()
    with tarfile.open(archive) as tf:
        for member in tf.getmembers():
            target = (dest / member.name).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise RuntimeError(f"Unsafe tar member path: {member.name}")
        tf.extractall(dest)


def safe_extract_zip(archive: Path, dest: Path) -> None:
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(archive) as zf:
        for member in zf.namelist():
            target = (dest / member).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise RuntimeError(f"Unsafe zip member path: {member}")
        zf.extractall(dest)


def unpack_source(archive: Path, out_dir: Path, arxiv_id: str) -> Path:
    source_dir = out_dir / "source"
    if source_dir.exists():
        shutil.rmtree(source_dir)
    source_dir.mkdir(parents=True, exist_ok=True)
    if tarfile.is_tarfile(archive):
        safe_extract_tar(archive, source_dir)
        return source_dir
    if zipfile.is_zipfile(archive):
        safe_extract_zip(archive, source_dir)
        return source_dir
    try:
        with gzip.open(archive, "rb") as fh:
            data = fh.read()
        (source_dir / f"{arxiv_id}.tex").write_bytes(data)
        return source_dir
    except OSError:
        (source_dir / archive.name).write_bytes(archive.read_bytes())
        return source_dir


def strip_latex_comments(text: str) -> str:
    lines = []
    for line in text.splitlines():
        escaped = False
        kept = []
        for ch in line:
            if ch == "%" and not escaped:
                break
            kept.append(ch)
            escaped = ch == "\\" and not escaped
            if ch != "\\":
                escaped = False
        lines.append("".join(kept))
    return "\n".join(lines)


def read_text(path: Path) -> str:
    for encoding in ("utf-8", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(errors="replace")


def find_main_tex(source_dir: Path) -> Path | None:
    tex_files = sorted(source_dir.rglob("*.tex"))
    candidates: list[tuple[int, Path]] = []
    for path in tex_files:
        text = read_text(path)
        score = 0
        if "\\documentclass" in text:
            score += 5
        if "\\begin{document}" in text:
            score += 5
        if "\\maketitle" in text:
            score += 1
        candidates.append((score, path))
    candidates.sort(key=lambda item: (-item[0], len(str(item[1]))))
    if candidates and candidates[0][0] > 0:
        return candidates[0][1]
    return tex_files[0] if tex_files else None


def resolve_tex_include(current_file: Path, include_name: str, source_dir: Path) -> Path | None:
    raw = include_name.strip()
    candidates = []
    base = current_file.parent / raw
    candidates.append(base)
    if base.suffix != ".tex":
        candidates.append(base.with_suffix(".tex"))
    root_base = source_dir / raw
    candidates.append(root_base)
    if root_base.suffix != ".tex":
        candidates.append(root_base.with_suffix(".tex"))
    for path in candidates:
        if path.exists() and path.is_file():
            return path
    basename = Path(raw).name
    for path in source_dir.rglob("*.tex"):
        if path.name == basename or path.stem == basename:
            return path
    return None


def expand_tex(path: Path, source_dir: Path, seen: set[Path] | None = None) -> str:
    seen = seen or set()
    resolved = path.resolve()
    if resolved in seen:
        return ""
    seen.add(resolved)
    text = strip_latex_comments(read_text(path))

    def replace_include(match: re.Match[str]) -> str:
        include_path = resolve_tex_include(path, match.group(1), source_dir)
        if include_path is None:
            return f"\n% unresolved include: {match.group(1)}\n"
        return "\n" + expand_tex(include_path, source_dir, seen) + "\n"

    return INPUT_RE.sub(replace_include, text)


def find_balanced(text: str, open_index: int, opener: str = "{", closer: str = "}") -> tuple[str, int] | None:
    if open_index >= len(text) or text[open_index] != opener:
        return None
    depth = 0
    escaped = False
    start = open_index + 1
    for index in range(open_index, len(text)):
        ch = text[index]
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return text[start:index], index + 1
    return None


def skip_ws(text: str, index: int) -> int:
    while index < len(text) and text[index].isspace():
        index += 1
    return index


def extract_caption(block: str) -> tuple[str, str, str]:
    match = re.search(r"\\caption\b", block)
    if not match:
        captionof_match = CAPTIONOF_RE.search(block)
        if captionof_match:
            return extract_caption_from_match(block, captionof_match.end(), captionof_match.start())
        return "", "", ""
    return extract_caption_from_match(block, match.end(), match.start())


def extract_caption_from_match(block: str, command_end: int, command_start: int) -> tuple[str, str, str]:
    index = skip_ws(block, command_end)
    short_caption = ""
    if index < len(block) and block[index] == "[":
        optional = find_balanced(block, index, "[", "]")
        if optional:
            short_caption = optional[0]
            index = skip_ws(block, optional[1])
    if index >= len(block) or block[index] != "{":
        return "", clean_latex_text(short_caption), ""
    required = find_balanced(block, index, "{", "}")
    if not required:
        return "", clean_latex_text(short_caption), ""
    raw = required[0]
    return clean_latex_text(raw), clean_latex_text(short_caption), block[command_start:required[1]]


def clean_latex_text(text: str) -> str:
    value = text or ""
    value = value.replace("\n", " ")
    value = value.replace("~", " ")
    value = value.replace("\\%", "%").replace("\\&", "&").replace("\\_", "_")
    value = re.sub(r"\\(?:textbf|textit|emph|mathbf|mathrm|textrm|textsc)\s*\{([^{}]*)\}", r"\1", value)
    value = re.sub(r"\\(?:cite|citep|citet|ref|cref|autoref)(?:\[[^\]]*\])?\s*\{[^{}]*\}", "", value)
    value = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", "", value)
    value = value.replace("{", "").replace("}", "")
    return normalize_whitespace(value)


def tokens(text: str) -> set[str]:
    stop = {
        "figure",
        "table",
        "current",
        "status",
        "placeholder",
        "retained",
        "because",
        "with",
        "from",
        "that",
        "this",
        "the",
        "and",
        "for",
        "our",
    }
    normalized = text.lower().replace("-", " ")
    out = set()
    for tok in re.findall(r"[A-Za-z][A-Za-z]{2,}", normalized):
        if tok in stop:
            continue
        if len(tok) > 4 and tok.endswith("s"):
            tok = tok[:-1]
        out.add(tok)
    return out


def token_similarity(a: str, b: str) -> float:
    ta = tokens(a)
    tb = tokens(b)
    if not ta or not tb:
        return 0.0
    intersection = len(ta & tb)
    jaccard = intersection / len(ta | tb)
    overlap = intersection / min(len(ta), len(tb))
    return max(jaccard, overlap * 0.75)


def early_target_token_bonus(target_text: str, caption: str) -> float:
    target_tokens = tokens(target_text)
    if not target_tokens:
        return 0.0
    early_caption = " " + caption.lower().replace("-", " ")[:140] + " "
    hits = 0
    for tok in target_tokens:
        if f" {tok} " in early_caption:
            hits += 1
    bonus = min(0.18, hits * 0.06)
    compact_early = re.sub(r"[^a-z0-9]+", "", caption.lower()[:180])
    for term in re.findall(r"[A-Za-z][A-Za-z0-9]{3,}", target_text):
        if any(ch.isdigit() for ch in term) and term.lower() in compact_early:
            bonus += 0.16
            break
    return min(0.3, bonus)


def caption_length_penalty(caption: str) -> float:
    length = len(caption)
    if length <= 180:
        return 0.0
    return min(0.12, (length - 180) / 2200)


def normalized_caption_body(text: str) -> str:
    value = re.sub(r"^\s*(?:Fig(?:ure)?|Table)\.?\s*[0-9]+\s*[:.]?\s*", "", text or "", flags=re.IGNORECASE)
    value = re.sub(r"\s+", " ", value).strip().lower()
    return value


def exact_caption_body_match(query: str, caption: str) -> bool:
    query_body = normalized_caption_body(query)
    caption_body = normalized_caption_body(caption)
    return bool(query_body and caption_body and query_body == caption_body)


def float_storage_stem(float_type: str, order: int, label: str, caption: str) -> str:
    """Build a short filesystem-safe stem; avoid ENAMETOOLONG from full captions."""
    slug_source = label.strip()
    if not slug_source and caption:
        slug_source = caption[:160]
    slug_part = slugify_id(slug_source, fallback="", max_length=48) if slug_source else ""
    if slug_part:
        return f"{float_type}_{order:03d}_{slug_part}"
    return f"{float_type}_{order:03d}"


def float_type_from_env(env: str) -> str:
    normalized = env.lower().rstrip("*")
    if "table" in normalized:
        return "table"
    return "figure"


def find_enclosing_environment_block(text: str, index: int) -> tuple[int, int] | None:
    """Return the nearest simple LaTeX environment block around index."""
    begin_matches = list(re.finditer(r"\\begin\{([^}]+)\}", text[:index]))
    for begin in reversed(begin_matches):
        env = begin.group(1)
        end_token = f"\\end{{{env}}}"
        end = text.find(end_token, index)
        if end < 0:
            continue
        # Avoid swallowing very large document chunks if the command is not in
        # a small wrapper such as strip/center/minipage.
        if end + len(end_token) - begin.start() > 12000:
            continue
        return begin.start(), end + len(end_token)
    return None


def graphic_items_from_block(raw_block: str) -> list[dict[str, Any]]:
    includes = []
    graphic_matches = list(INCLUDEGRAPHICS_RE.finditer(raw_block)) + list(OVERPIC_RE.finditer(raw_block))
    graphic_matches.sort(key=lambda item: item.start())
    for inc_index, inc in enumerate(graphic_matches, start=1):
        includes.append(
            {
                "index": inc_index,
                "path": normalize_whitespace(inc.group(2)),
                "options": normalize_whitespace(inc.group(1) or ""),
                "source_command": "overpic" if raw_block[inc.start() : inc.start() + 20].startswith(r"\begin{overpic}") else "includegraphics",
            }
        )
    return includes


def extract_floats(expanded_tex: str, out_dir: Path) -> list[dict[str, Any]]:
    floats_dir = out_dir / "floats"
    floats_dir.mkdir(parents=True, exist_ok=True)
    counters = {"figure": 0, "table": 0}
    records: list[dict[str, Any]] = []
    consumed_ranges: list[tuple[int, int]] = []
    for match in FLOAT_BEGIN_RE.finditer(expanded_tex):
        env = match.group(1)
        float_type = float_type_from_env(env)
        end_token = f"\\end{{{env}}}"
        end = expanded_tex.find(end_token, match.end())
        if end < 0:
            continue
        block_start = match.start()
        block_end = end + len(end_token)
        raw_block = expanded_tex[block_start:block_end]
        consumed_ranges.append((block_start, block_end))
        counters[float_type] += 1
        order = counters[float_type]
        caption, caption_short, raw_caption_tex = extract_caption(raw_block)
        label_match = LABEL_RE.search(raw_block)
        label = normalize_whitespace(label_match.group(1)) if label_match else ""
        includes = graphic_items_from_block(raw_block)
        stem = float_storage_stem(float_type, order, label, caption)
        raw_path = floats_dir / f"{stem}.tex"
        raw_path.write_text(raw_block + "\n", encoding="utf-8")
        records.append(
            {
                "type": float_type,
                "float_env": env,
                "order": order,
                "display_name": f"{'Table' if float_type == 'table' else 'Figure'} {order}",
                "label": label,
                "caption": caption,
                "caption_short": caption_short,
                "raw_caption_tex": raw_caption_tex,
                "raw_tex_path": str(raw_path),
                "includegraphics": includes,
                "recovery_status": "pending",
                "_source_start": block_start,
            }
        )

    for match in CAPTIONOF_RE.finditer(expanded_tex):
        if any(start <= match.start() < end for start, end in consumed_ranges):
            continue
        float_type = match.group(1)
        block_range = find_enclosing_environment_block(expanded_tex, match.start())
        if block_range is None:
            block_start = max(0, match.start() - 3000)
            block_end = min(len(expanded_tex), match.end() + 3000)
        else:
            block_start, block_end = block_range
        raw_block = expanded_tex[block_start:block_end]
        local_match = CAPTIONOF_RE.search(raw_block)
        if not local_match:
            continue
        counters[float_type] += 1
        order = counters[float_type]
        caption, caption_short, raw_caption_tex = extract_caption_from_match(raw_block, local_match.end(), local_match.start())
        label_match = LABEL_RE.search(raw_block)
        label = normalize_whitespace(label_match.group(1)) if label_match else ""
        includes = graphic_items_from_block(raw_block)
        stem = float_storage_stem(float_type, order, label, caption)
        raw_path = floats_dir / f"{stem}.tex"
        raw_path.write_text(raw_block + "\n", encoding="utf-8")
        records.append(
            {
                "type": float_type,
                "float_env": "captionof",
                "order": order,
                "display_name": f"{'Table' if float_type == 'table' else 'Figure'} {order}",
                "label": label,
                "caption": caption,
                "caption_short": caption_short,
                "raw_caption_tex": raw_caption_tex,
                "raw_tex_path": str(raw_path),
                "includegraphics": includes,
                "recovery_status": "pending",
                "_source_start": block_start,
            }
        )
    records.sort(key=lambda record: int(record.get("_source_start", 0)))
    counters = {"figure": 0, "table": 0}
    for record in records:
        float_type = str(record.get("type", "figure"))
        counters[float_type] += 1
        order = counters[float_type]
        record["order"] = order
        record["display_name"] = f"{'Table' if float_type == 'table' else 'Figure'} {order}"
        record.pop("_source_start", None)
    return records


def source_files(source_dir: Path) -> dict[str, list[str]]:
    tex_files = sorted(str(path.relative_to(source_dir)) for path in source_dir.rglob("*.tex"))
    graphics = []
    for path in source_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in GRAPHICS_EXTENSIONS:
            graphics.append(str(path.relative_to(source_dir)))
    return {"tex_files": tex_files, "graphics_assets": sorted(graphics)}


def resolve_graphic_path(source_dir: Path, include_path: str) -> Path | None:
    raw = include_path.strip()
    if not raw:
        return None
    raw_path = Path(raw)
    candidates = [source_dir / raw_path]
    if raw_path.suffix:
        candidates.append(source_dir / raw_path.name)
    else:
        for ext in GRAPHICS_EXTENSIONS:
            candidates.append(source_dir / raw_path.with_suffix(ext))
            candidates.append(source_dir / f"{raw_path.name}{ext}")
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    basename = raw_path.name
    stems = {basename, raw_path.stem}
    for path in source_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in GRAPHICS_EXTENSIONS:
            continue
        if path.name in stems or path.stem in stems:
            return path
    return None


def recover_includegraphics_items(
    record: dict[str, Any],
    source_dir: Path,
    dest_dir: Path,
    dpi: int,
) -> list[str]:
    recovered: list[str] = []
    for item in record.get("includegraphics", []):
        source_path = resolve_graphic_path(source_dir, str(item.get("path", "")))
        item["resolved_path"] = str(source_path) if source_path else ""
        item["exists"] = bool(source_path)
        item["recovered_path"] = ""
        item["conversion_status"] = "missing"
        if source_path is None:
            continue
        ext = source_path.suffix.lower()
        base_name = f"{slugify_id(record['display_name'])}_{item['index']:02d}_{slugify_id(source_path.stem)}"
        if ext in DIRECT_COPY_EXTENSIONS:
            dest = dest_dir / f"{base_name}{ext}"
            shutil.copy2(source_path, dest)
            item["recovered_path"] = str(dest)
            item["conversion_status"] = "copied_original"
            recovered.append(str(dest))
        elif ext in CONVERTIBLE_EXTENSIONS and fitz is not None:
            dest = dest_dir / f"{base_name}.png"
            try:
                doc = fitz.open(str(source_path))
                page = doc[0]
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                pix.save(str(dest))
                item["recovered_path"] = str(dest)
                item["conversion_status"] = "converted_pdf_to_png"
                recovered.append(str(dest))
            except Exception as exc:
                item["conversion_status"] = f"conversion_failed: {exc}"
        else:
            raw_dir = dest_dir / "raw"
            raw_dir.mkdir(parents=True, exist_ok=True)
            dest = raw_dir / source_path.name
            shutil.copy2(source_path, dest)
            item["recovered_path"] = str(dest)
            item["conversion_status"] = f"copied_raw_unsupported_{ext.lstrip('.')}"
    return recovered


def recover_figure_assets(records: list[dict[str, Any]], source_dir: Path, out_dir: Path, dpi: int) -> None:
    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    for record in records:
        if record["type"] != "figure":
            record["render_status"] = "not_rendered"
            continue
        recovered = recover_includegraphics_items(record, source_dir, figures_dir, dpi)
        record["recovered_assets"] = recovered
        record["recovery_status"] = "asset_found" if recovered else "asset_missing_or_unconverted"


def recover_table_graphics_fallback(records: list[dict[str, Any]], source_dir: Path, out_dir: Path, dpi: int) -> None:
    """When pdflatex table render fails, recover includegraphics assets directly."""
    tables_dir = out_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    for record in records:
        if record.get("type") != "table":
            continue
        if record.get("render_status") == "rendered_png":
            continue
        if not record.get("includegraphics"):
            continue
        stem = float_storage_stem(
            str(record.get("type", "table")),
            int(record.get("order", 0)),
            str(record.get("label", "")),
            str(record.get("caption", "")),
        )
        dest_dir = tables_dir / f"{stem}_graphics"
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        recovered = recover_includegraphics_items(record, source_dir, dest_dir, dpi)
        if not recovered:
            continue
        record["recovered_graphics_assets"] = recovered
        record["graphics_fallback_path"] = recovered[0]
        record["recovered_assets"] = recovered
        record["recovery_status"] = "asset_found"
        if record.get("render_status") not in {"rendered_png"}:
            record["render_status"] = "graphics_fallback_png"


def remove_caption_commands(block: str) -> str:
    """Remove LaTeX captions from standalone table renders.

    The note callout keeps the source caption. Rendering captions inside a
    standalone document would reset numbering and can show the wrong table ID.
    """
    index = 0
    chunks: list[str] = []
    while True:
        match = re.search(r"\\caption\b", block[index:])
        if not match:
            chunks.append(block[index:])
            break
        start = index + match.start()
        end = index + match.end()
        chunks.append(block[index:start])
        cursor = skip_ws(block, end)
        if cursor < len(block) and block[cursor] == "[":
            optional = find_balanced(block, cursor, "[", "]")
            if optional:
                cursor = skip_ws(block, optional[1])
        if cursor < len(block) and block[cursor] == "{":
            required = find_balanced(block, cursor, "{", "}")
            if required:
                index = required[1]
                continue
        index = end
    return "".join(chunks)


def sanitize_table_block(raw_block: str) -> str:
    block = raw_block
    block = block.replace("\\begin{table*}", "\\begin{table}")
    block = block.replace("\\end{table*}", "\\end{table}")
    block = re.sub(r"\\begin\{wraptable\}(?:\[[^\]]*\])?\{[^{}]*\}\{[^{}]*\}", r"\\begin{table}", block)
    block = block.replace("\\end{wraptable}", "\\end{table}")
    block = re.sub(r"\\begin\{subtable\}(?:\[[^\]]*\])?\{[^{}]*\}", r"\\begin{minipage}{0.48\\linewidth}", block)
    block = block.replace("\\end{subtable}", "\\end{minipage}")
    block = re.sub(r"\\begin\{adjustbox\}\{[^{}]*\}", "", block)
    block = block.replace("\\end{adjustbox}", "")
    block = remove_caption_commands(block)
    block = LABEL_RE.sub("", block)
    block = re.sub(r"\\vspace\s*\{[^{}]*\}", "", block)
    # siunitx S columns often appear as S[table-format=...]. The standalone
    # renderer intentionally avoids depending on siunitx, so degrade them to a
    # centered column for asset recovery.
    block = re.sub(r"S\[[^\]]*\]", "c", block)
    block = re.sub(r"\\good(?:\[[^\]]*\]){0,2}", r"\\ensuremath{\\checkmark}", block)
    block = re.sub(r"\\bad(?:\[[^\]]*\]){0,2}", r"\\ensuremath{\\times}", block)
    block = re.sub(r"\\normal(?:\[[^\]]*\]){0,2}", r"\\ensuremath{\\sim}", block)
    block = re.sub(r"\\Smiley(?:\[[^\]]*\]){0,2}", r"\\ensuremath{\\checkmark}", block)
    block = re.sub(r"\\Sadey(?:\[[^\]]*\]){0,2}", r"\\ensuremath{\\times}", block)
    block = re.sub(r"\\Neutrey(?:\[[^\]]*\]){0,2}", r"\\ensuremath{\\sim}", block)
    block = block.replace("\\SetTblrInner", "\\deeppapernoteIgnoreTblrInner")
    block = convert_tblr_to_tabular(block)
    return block


def max_table_columns(body: str) -> int:
    max_cols = 1
    for row in re.split(r"\\\\", body):
        clean = re.sub(r"\\(?:hline|toprule|midrule|bottomrule|cmidrule)(?:\{[^{}]*\})?", " ", row)
        if "&" not in clean:
            continue
        max_cols = max(max_cols, clean.count("&") + 1)
    return max_cols


def replace_tblr_once(block: str, start: int) -> tuple[str, int] | None:
    begin_match = re.search(r"\\begin\{tblr\}", block[start:])
    if not begin_match:
        return None
    begin_start = start + begin_match.start()
    cursor = skip_ws(block, start + begin_match.end())
    if cursor >= len(block) or block[cursor] != "{":
        return None
    options = find_balanced(block, cursor, "{", "}")
    if not options:
        return None
    content_start = options[1]
    end_token = r"\end{tblr}"
    content_end = block.find(end_token, content_start)
    if content_end < 0:
        return None
    body = block[content_start:content_end]
    cols = max_table_columns(body)
    colspec = "l" + ("c" * max(0, cols - 1))
    converted_body = re.sub(r"\\hline\{[^{}]*\}(?:\{[^{}]*\})?", r"\\hline", body)
    converted_body = re.sub(r"\\SetCell(?:\[[^\]]*\])?\{[^{}]*\}", "", converted_body)
    converted = f"\\begin{{tabular}}{{{colspec}}}{converted_body}\\end{{tabular}}"
    replaced = block[:begin_start] + converted + block[content_end + len(end_token) :]
    return replaced, begin_start + len(converted)


def convert_tblr_to_tabular(block: str) -> str:
    cursor = 0
    while True:
        replaced = replace_tblr_once(block, cursor)
        if not replaced:
            return block
        block, cursor = replaced


def collect_latex_render_context(expanded_tex: str) -> str:
    """Collect simple paper macros/colors needed by standalone table renders."""
    preamble = expanded_tex.split(r"\begin{document}", 1)[0]
    commands = [
        r"\newcommand",
        r"\providecommand",
        r"\DeclareRobustCommand",
        r"\DeclareMathOperator",
        r"\newcolumntype",
        r"\definecolor",
        r"\colorlet",
    ]
    lines: list[str] = []
    seen: set[str] = set()
    for raw_line in preamble.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("%"):
            continue
        if r"\ding" in line:
            continue
        if line.count("{") != line.count("}"):
            continue
        if not any(line.startswith(command) for command in commands):
            continue
        if line in seen:
            continue
        seen.add(line)
        lines.append(line)
    return "\n".join(lines)


def standalone_table_document(raw_block: str, render_context: str = "") -> str:
    return r"""\documentclass{article}
\usepackage[margin=0.25in]{geometry}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{tabularx}
\usepackage{caption}
\usepackage[table]{xcolor}
\usepackage{colortbl}
\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{xspace}
\usepackage{bm}
""" + "\n" + render_context + "\n" + r"""
\providecommand{\multirow}[3]{#3}
\providecommand{\makecell}[2][]{\begin{tabular}{@{}c@{}}#2\end{tabular}}
\providecommand{\citep}[1]{}
\providecommand{\citet}[1]{}
\providecommand{\cite}[1]{}
\providecommand{\Cref}[1]{}
\providecommand{\cref}[1]{}
\providecommand{\si}[1]{#1}
\providecommand{\percent}{\%}
\providecommand{\degree}{\ensuremath{^\circ}}
\providecommand{\tabstd}[1]{}
\providecommand{\XSolidBrush}{\ensuremath{\times}}
\providecommand{\Checkmark}{\ensuremath{\checkmark}}
\providecommand{\cmark}{\ensuremath{\checkmark}}
\providecommand{\xmark}{\ensuremath{\times}}
\providecommand{\ourname}{Ours}
\providecommand{\name}{Ours}
\providecommand{\methodname}{Ours}
\providecommand{\method}{Ours}
\providecommand{\deeppapernoteIgnoreTblrInner}[1]{}
\makeatletter
\@ifundefined{NC@find@C}{\newcolumntype{C}{>{\centering\arraybackslash}X}}{}
\@ifundefined{NC@find@L}{\newcolumntype{L}{>{\raggedright\arraybackslash}X}}{}
\@ifundefined{NC@find@R}{\newcolumntype{R}{>{\raggedleft\arraybackslash}X}}{}
\@ifundefined{NC@find@S}{\newcolumntype{S}{c}}{}
\@ifundefined{color@RoyalBlue}{\definecolor{RoyalBlue}{RGB}{65,105,225}}{}
\@ifundefined{color@Maroon}{\definecolor{Maroon}{RGB}{128,0,0}}{}
\makeatother
\pagestyle{empty}
\begin{document}
""" + "\n" + sanitize_table_block(raw_block) + "\n" + r"""\end{document}
"""


def render_pdf_first_page(pdf_path: Path, png_path: Path, dpi: int) -> None:
    if fitz is None:
        raise RuntimeError("PyMuPDF is required to render compiled table PDFs.")
    doc = fitz.open(str(pdf_path))
    page = doc[0]
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(png_path))


def render_table_blocks(records: list[dict[str, Any]], out_dir: Path, dpi: int, timeout: float, render_context: str = "") -> None:
    pdflatex = shutil.which("pdflatex")
    pdfcrop = shutil.which("pdfcrop")
    tables_dir = out_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    if not pdflatex:
        for record in records:
            if record["type"] == "table":
                record["render_status"] = "pdflatex_missing"
        return

    for record in records:
        if record["type"] != "table":
            continue
        raw_path = Path(str(record.get("raw_tex_path", "")))
        if not raw_path.exists():
            record["render_status"] = "raw_tex_missing"
            continue
        stem = float_storage_stem(
            str(record.get("type", "table")),
            int(record.get("order", 0)),
            str(record.get("label", "")),
            str(record.get("caption", "")),
        )
        build_dir = tables_dir / f"{stem}_build"
        if build_dir.exists():
            shutil.rmtree(build_dir)
        build_dir.mkdir(parents=True, exist_ok=True)
        tex_path = build_dir / "table_render.tex"
        tex_path.write_text(standalone_table_document(raw_path.read_text(encoding="utf-8"), render_context), encoding="utf-8")
        try:
            proc = subprocess.run(
                [
                    pdflatex,
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    tex_path.name,
                ],
                cwd=build_dir,
                text=True,
                capture_output=True,
                timeout=timeout,
            )
        except Exception as exc:
            record["render_status"] = f"compile_exception: {exc}"
            continue
        log_path = build_dir / "table_render.log"
        record["render_log_path"] = str(log_path)
        if proc.returncode != 0:
            (build_dir / "pdflatex_stdout.txt").write_text(proc.stdout, encoding="utf-8")
            (build_dir / "pdflatex_stderr.txt").write_text(proc.stderr, encoding="utf-8")
            record["render_status"] = "compile_failed"
            record["recovery_status"] = "table_render_failed"
            continue
        pdf_path = build_dir / "table_render.pdf"
        render_pdf = pdf_path
        if pdfcrop:
            cropped_pdf = build_dir / "table_render_cropped.pdf"
            crop_proc = subprocess.run(
                [pdfcrop, pdf_path.name, cropped_pdf.name],
                cwd=build_dir,
                text=True,
                capture_output=True,
                timeout=timeout,
            )
            (build_dir / "pdfcrop_stdout.txt").write_text(crop_proc.stdout, encoding="utf-8")
            (build_dir / "pdfcrop_stderr.txt").write_text(crop_proc.stderr, encoding="utf-8")
            if crop_proc.returncode == 0 and cropped_pdf.exists():
                render_pdf = cropped_pdf
        output_png = tables_dir / f"{stem}.png"
        try:
            render_pdf_first_page(render_pdf, output_png, dpi)
        except Exception as exc:
            record["render_status"] = f"render_failed: {exc}"
            record["recovery_status"] = "table_render_failed"
            continue
        record["render_status"] = "rendered_png"
        record["rendered_table_path"] = str(output_png)
        record["render_source_tex_path"] = str(tex_path)
        # Keep rendered tables in the same generic asset field used by
        # recovered figure files. Downstream note generation can then insert
        # source-first table assets without special-casing rendered_table_path.
        record["recovered_assets"] = [str(output_png)]
        record["recovery_status"] = "asset_found"


def match_note_targets(note_path: Path, records: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    audit = audit_note(note_path)
    matches = []
    for target in audit.get("targets", []):
        target_type = str(target.get("type", ""))
        candidates = [record for record in records if record.get("type") == target_type]
        scored = []
        for record in candidates:
            score = 0.0
            reasons = []
            target_name = str(target.get("display_name", ""))
            target_text = target_name
            caption = str(record.get("caption", ""))
            target_text_candidates = [
                target_name,
                str(target.get("caption_hint", "")),
                str(target.get("placeholder_text", "")),
            ]
            exact_match = any(exact_caption_body_match(candidate, caption) for candidate in target_text_candidates)
            if exact_match:
                score = 1.0
                reasons.append("caption_exact_body_match")
            else:
                sim = token_similarity(target_text, caption)
                if sim:
                    score += min(0.85, sim)
                    reasons.append(f"caption_similarity={sim:.3f}")
                early_bonus = early_target_token_bonus(target_name, caption)
                if early_bonus:
                    score += early_bonus
                    reasons.append(f"early_target_token_bonus={early_bonus:.3f}")
                penalty = caption_length_penalty(caption)
                if penalty:
                    score -= penalty
                    reasons.append(f"caption_length_penalty={penalty:.3f}")
                label = str(record.get("label", ""))
                if label and label.lower() in target_name.lower():
                    score += 0.4
                    reasons.append("label_text_overlap")
                score = min(1.0, score)
            scored.append(
                {
                    "score": round(score, 4),
                    "exact_caption_match": exact_match,
                    "reasons": reasons,
                    "source_display_name": record.get("display_name", ""),
                    "source_label": record.get("label", ""),
                    "source_caption": record.get("caption", ""),
                    "source_raw_tex_path": record.get("raw_tex_path", ""),
                    "recovered_assets": record.get("recovered_assets", []),
                    "includegraphics": record.get("includegraphics", []),
                }
            )
        scored.sort(key=lambda item: (not item["exact_caption_match"], -item["score"]))
        best = scored[0] if scored else None
        status = "matched" if best and best["score"] >= 0.18 else "unmatched"
        matches.append(
            {
                "target_id": target.get("target_id", ""),
                "target_type": target_type,
                "target_display_name": target.get("display_name", ""),
                "target_current_status": target.get("current_status", ""),
                "match_status": status,
                "best_match": best,
                "top_candidates": scored[:5],
            }
        )
    payload = {
        "status": "ok",
        "script": "recover_arxiv_source_assets.py",
        "note_path": str(note_path),
        "summary": {
            "targets": len(matches),
            "matched": sum(1 for item in matches if item["match_status"] == "matched"),
            "unmatched": sum(1 for item in matches if item["match_status"] != "matched"),
        },
        "matches": matches,
    }
    write_json(out_dir / "matched_source_note.json", payload)
    return payload


def write_matching_markdown(path: Path, payload: dict[str, Any]) -> None:
    lines = [
        "# Source Float to Note Matching",
        "",
        f"- Note: `{payload['note_path']}`",
        f"- Targets: {payload['summary']['targets']}",
        f"- Matched: {payload['summary']['matched']}",
        f"- Unmatched: {payload['summary']['unmatched']}",
        "",
        "| Target | Status | Best Source | Score | Caption | Assets |",
        "| --- | --- | --- | ---: | --- | --- |",
    ]
    for item in payload["matches"]:
        best = item.get("best_match") or {}
        caption = str(best.get("source_caption", "")).replace("|", "\\|")[:160]
        assets = ", ".join(f"`{Path(asset).name}`" for asset in best.get("recovered_assets", []) or []) or ""
        lines.append(
            f"| {item['target_display_name']} | `{item['match_status']}` | "
            f"{best.get('source_display_name', '')} `{best.get('source_label', '')}` | "
            f"{best.get('score', 0)} | {caption} | {assets} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_manifest(arxiv_id: str, archive: Path, source_dir: Path, main_tex: Path | None, files: dict[str, list[str]], elapsed: float) -> dict[str, Any]:
    return {
        "status": "ok",
        "script": "recover_arxiv_source_assets.py",
        "arxiv_id": arxiv_id,
        "source_url": f"https://arxiv.org/e-print/{arxiv_id}",
        "source_archive_path": str(archive),
        "source_root": str(source_dir),
        "main_tex_path": str(main_tex) if main_tex else "",
        "summary": {
            "tex_files": len(files["tex_files"]),
            "graphics_assets": len(files["graphics_assets"]),
        },
        "files": files,
        "timing": {"elapsed_seconds": round(elapsed, 3)},
    }


def main() -> None:
    started = time.perf_counter()
    args = parser().parse_args()
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    archive = download_source(args.arxiv_id, out_dir, force=args.force_download, timeout=args.timeout)
    source_dir = unpack_source(archive, out_dir, args.arxiv_id)
    files = source_files(source_dir)
    main_tex = find_main_tex(source_dir)
    records: list[dict[str, Any]] = []
    if main_tex is not None:
        expanded = expand_tex(main_tex, source_dir)
        (out_dir / "expanded_main.tex").write_text(expanded, encoding="utf-8")
        records = extract_floats(expanded, out_dir)
        recover_figure_assets(records, source_dir, out_dir, args.render_dpi)
        if args.render_tables:
            render_context = collect_latex_render_context(expanded)
            (out_dir / "table_render_context.tex").write_text(render_context + "\n", encoding="utf-8")
            render_table_blocks(records, out_dir, args.render_dpi, args.timeout, render_context)
            recover_table_graphics_fallback(records, source_dir, out_dir, args.render_dpi)
    match_payload = None
    if args.note:
        note_path = Path(args.note).expanduser()
        if note_path.exists():
            match_payload = match_note_targets(note_path, records, out_dir)
            write_matching_markdown(out_dir / "matched_source_note.md", match_payload)

    elapsed = time.perf_counter() - started
    manifest = build_manifest(args.arxiv_id, archive, source_dir, main_tex, files, elapsed)
    manifest["summary"].update(
        {
            "floats": len(records),
            "figures": sum(1 for record in records if record["type"] == "figure"),
            "tables": sum(1 for record in records if record["type"] == "table"),
            "figures_with_recovered_assets": sum(
                1 for record in records if record["type"] == "figure" and record.get("recovered_assets")
            ),
            "tables_with_recovered_assets": sum(
                1 for record in records if record["type"] == "table" and record.get("recovered_assets")
            ),
            "tables_rendered": sum(1 for record in records if record.get("render_status") == "rendered_png"),
            "tables_graphics_fallback": sum(1 for record in records if record.get("render_status") == "graphics_fallback_png"),
        }
    )
    write_json(out_dir / "source_manifest.json", manifest)
    write_json(out_dir / "source_floats.json", {"status": "ok", "arxiv_id": args.arxiv_id, "floats": records})
    print(f"Manifest written: {out_dir / 'source_manifest.json'}")
    print(f"Floats written: {out_dir / 'source_floats.json'}")
    print(
        "Summary: "
        f"{manifest['summary']['figures']} figures, "
        f"{manifest['summary']['tables']} tables, "
        f"{manifest['summary']['figures_with_recovered_assets']} figures with recovered assets, "
        f"{manifest['summary']['tables_with_recovered_assets']} tables with recovered assets, "
        f"{elapsed:.3f}s"
    )


if __name__ == "__main__":
    main()
