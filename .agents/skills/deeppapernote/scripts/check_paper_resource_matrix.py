#!/usr/bin/env python3
"""Sanity checks for the Articulated_WM resource/experiment matrix.

This is intentionally conservative: it does not verify scientific truth, but it
does catch formatting and placeholder regressions that make benchmark rows less
useful, such as hiding metric names behind "paper-reported metrics in Table".
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re


GENERIC_METRIC_PLACEHOLDERS = (
    "paper-reported metrics",
    "paper reported metrics",
    "metrics listed in table",
    "metric listed in table",
)

HIGH_PRIORITY_BENCHMARK_NAMES = (
    # Named benchmark / dataset / evaluation-suite labels should be visually scannable
    # in the experiment matrix. Add new paper-specific official names here when a
    # new note introduces them. Keep longer strings before substrings.
    "Tanks and Temples",
    "DL3DV-Evaluation",
    "PartNet-Mobility",
    "RealEstate10K",
    "Deep360",
    "Structured3D",
    "DL3DV",
    "Stanford2D3D",
    "Matterport3D",
    "WorldMirror 2.0",
    "WorldMirror 1.0",
    "WorldStereo 2.0",
    "OpenAI Gym",
    "Isaac Lab",
    "Isaac Sim",
    "IsaacSim",
    "OmniFun4D",
    "RealFun4D",
    "Lightwheel",
    "ScanNet++",
    "WorldScore",
    "VBench",
    "PhysXNet",
    "PhysDB",
    "HOI4D",
    "GRSCenes",
    "RoboTwin",
    "WorldNav",
    "7-Scenes",
    "NRGBD",
    "ScanNet",
    "NYUv2",
    "iBims-1",
    "DTU",
    "Q-Align",
    "CLIP-IQA+",
)


def _pipe_count(line: str) -> int:
    return line.count("|") - 1


def _has_image_line_block_id(target_text: str, block_id: str) -> tuple[bool, bool, bool]:
    """Return whether a figure block id is attached to an image line.

    The second return value flags image lines with multiple evidence block ids,
    which are fragile for Obsidian jumps.
    """
    has_image_block = False
    has_multiple_ids = False
    has_standard_caption = False
    block_pattern = re.compile(rf"\s\^{re.escape(block_id)}\s*$")
    lines = target_text.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        if not (stripped.startswith("![") or stripped.startswith("> ![")):
            continue
        ids = re.findall(r"\^evidence-[A-Za-z0-9_-]+", line)
        if f"^{block_id}" in ids and len(ids) > 1:
            has_multiple_ids = True
        if block_pattern.search(line):
            has_image_block = True
            if stripped.startswith("!["):
                next_idx = idx + 1
                while next_idx < len(lines) and not lines[next_idx].strip():
                    next_idx += 1
                has_standard_caption = (
                    next_idx < len(lines)
                    and lines[next_idx].strip().startswith("> [!figure]")
                )
    return has_image_block, has_multiple_ids, has_standard_caption


def _standalone_block_has_nearby_image(target_text: str, block_id: str, label: str) -> bool:
    lines = target_text.splitlines()
    standalone_pattern = re.compile(rf"^\^{re.escape(block_id)}\s*$")
    label_match = re.search(r"\bTable\s+([A-Za-z]?\d+)", label, flags=re.I)
    expected_table = label_match.group(1).lower() if label_match else ""
    for idx, line in enumerate(lines):
        if not standalone_pattern.match(line.strip()):
            continue
        for next_line in lines[idx + 1 : idx + 25]:
            stripped = next_line.lstrip()
            image_match = re.match(r"^>?\s*!\[(?:Table|Tab\.)\s+([A-Za-z]?\d+)\b", stripped, flags=re.I)
            if image_match and (not expected_table or image_match.group(1).lower() == expected_table):
                return True
            if stripped.startswith("## "):
                break
    return False


def check_matrix(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    in_experiment_matrix = False
    in_method_matrix = False

    if "## Quick Navigation" not in text:
        errors.append("missing top-level Quick Navigation section")
    if "### Paper Navigation Matrix" not in text:
        errors.append("missing Paper Navigation Matrix section")
    if "### Evidence Caption Convention" not in text:
        errors.append("missing Evidence Caption Convention section")


    for prefix in ("resource", "method", "exp"):
        linked_plain = set(re.findall(rf"\]\(#{prefix}-([a-z0-9-]+)\)", text))
        linked_block = set(re.findall(rf"\]\(#\^{prefix}-([a-z0-9-]+)\)", text))
        linked_plain.discard("availability-matrix")
        linked_plain.discard("snapshot-matrix")
        linked_plain.discard("test-protocol-matrix")
        if linked_plain:
            errors.append(f"paper row navigation should use Obsidian block-id links for {prefix}: {', '.join(sorted(linked_plain))}")
        anchored_plain = set(re.findall(rf'id="{prefix}-([a-z0-9-]+)"', text))
        anchored_block = set(re.findall(rf'id="\^{prefix}-([a-z0-9-]+)"', text))
        block_ids = set(re.findall(rf"\^{prefix}-([a-z0-9-]+)(?:\s*\||\s*$)", text, flags=re.M))
        missing_plain = sorted(linked_block - anchored_plain)
        missing_block_anchor = sorted(linked_block - anchored_block)
        missing_block_id = sorted(linked_block - block_ids)
        if missing_plain:
            errors.append(f"missing {prefix} html anchors for navigation links: {', '.join(missing_plain)}")
        if missing_block_anchor:
            errors.append(f"missing {prefix} caret html anchors for navigation links: {', '.join(missing_block_anchor)}")
        if missing_block_id:
            errors.append(f"missing {prefix} Obsidian block ids for navigation links: {', '.join(missing_block_id)}")

    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("## Experiment / Test Protocol Matrix"):
            in_experiment_matrix = True
            in_method_matrix = False
        elif line.startswith("## Task / Method Snapshot Matrix"):
            in_method_matrix = True
            in_experiment_matrix = False
        elif line.startswith("## ") and not line.startswith("## Experiment / Test Protocol Matrix"):
            in_experiment_matrix = False
            if not line.startswith("## Task / Method Snapshot Matrix"):
                in_method_matrix = False

        lower = line.lower()
        if line.startswith("|"):
            cols = _pipe_count(line)
            allowed = {8} if in_experiment_matrix else {2, 6, 7, 8, 12}
            if cols not in allowed:
                errors.append(f"{i}: unexpected markdown table column count: {cols}")

        if line.startswith("|") and any(p in lower for p in GENERIC_METRIC_PLACEHOLDERS):
            cells = [c.strip() for c in line.strip("|").split("|")]
            metric_cell = cells[3] if len(cells) >= 4 else line
            errors.append(f"{i}: generic metric placeholder remains: {metric_cell}")

        if in_method_matrix and line.startswith("| Component / Representation Details |"):
            if "<br>" not in line:
                errors.append(f"{i}: component detail row should use <br> to separate ordered component steps")
            if "**" not in line:
                errors.append(f"{i}: component detail row should bold critical component or representation labels")
            if ";" in line:
                errors.append(f"{i}: component detail row should use <br>, not semicolons, to separate components")

        if in_experiment_matrix and line.startswith("|"):
            for benchmark_name in HIGH_PRIORITY_BENCHMARK_NAMES:
                if re.search(rf"(?<!\*)\b{re.escape(benchmark_name)}\b(?!\*)", line):
                    errors.append(f"{i}: high-priority benchmark should be bolded: {benchmark_name}")

        for label, target in re.findall(r"\[([^\]]+)\]\(<([^>]+)>\)", line):
            if target.startswith("http"):
                continue
            if "/images/" in target and "direct asset fallback" not in label.lower():
                errors.append(f"{i}: direct image evidence link must be labeled as fallback: {label}")
            if ".md#" in target:
                file_part, anchor = target.split("#", 1)
                target_path = (path.parent / file_part).resolve()
                if not target_path.exists():
                    errors.append(f"{i}: anchored evidence target file missing: {target}")
                else:
                    target_text = target_path.read_text(encoding="utf-8", errors="ignore")
                    has_html_id = f'id="{anchor}"' in target_text or f"id='{anchor}'" in target_text
                    has_obsidian_block = True
                    if anchor.startswith("^evidence-"):
                        block_id = anchor[1:]
                        has_obsidian_block = re.search(rf"(?m)(?:^|\s)\^{re.escape(block_id)}$", target_text) is not None
                        is_figure_evidence = anchor.startswith("^evidence-source-fig") or label.strip().lower().startswith("fig.")
                        is_table_evidence = (
                            anchor.startswith("^evidence-source-table")
                            or anchor.startswith("^evidence-manual-table")
                            or label.strip().lower().startswith("table")
                        )
                        if is_figure_evidence:
                            has_image_block, has_multiple_image_blocks, has_standard_caption = _has_image_line_block_id(target_text, block_id)
                            if not has_image_block:
                                errors.append(f"{i}: figure evidence target block id must be on image line: {target}")
                            if has_multiple_image_blocks:
                                errors.append(f"{i}: figure evidence image line has multiple block ids: {target}")
                            if not has_standard_caption:
                                errors.append(f"{i}: figure evidence target should use plain image line followed by caption callout: {target}")
                        elif is_table_evidence:
                            has_image_block, has_multiple_image_blocks, has_standard_caption = _has_image_line_block_id(target_text, block_id)
                            if has_image_block:
                                if has_multiple_image_blocks:
                                    errors.append(f"{i}: table evidence image line has multiple block ids: {target}")
                                if not has_standard_caption:
                                    errors.append(f"{i}: table image evidence target should use plain image line followed by caption callout: {target}")
                            elif _standalone_block_has_nearby_image(target_text, block_id, label):
                                errors.append(f"{i}: table evidence with nearby image should put block id on image line: {target}")
                    if not has_html_id:
                        errors.append(f"{i}: anchored evidence target missing html id: {target}")
                    if not has_obsidian_block:
                        errors.append(f"{i}: anchored evidence target missing Obsidian block id: {target}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default="Articulated_WM/Metadata Guide/Paper Resource and Experiment Matrix.md",
        help="Vault-relative matrix path",
    )
    args = parser.parse_args()

    errors = check_matrix(Path(args.input))
    if errors:
        for err in errors:
            print(err)
        return 1
    print("paper-resource-matrix-ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
