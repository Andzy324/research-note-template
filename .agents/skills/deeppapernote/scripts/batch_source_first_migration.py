#!/usr/bin/env python3
"""Run source recovery and source-first image migration for many notes."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "batch source-first migration")
    p.add_argument("--inventory", required=True, help="arxiv_source_availability.json from check_arxiv_source_availability.py.")
    p.add_argument("--source-root", default="tmp/DeepPaperNote/arxiv_source", help="Output root for recovered arXiv source.")
    p.add_argument("--report-root", default="tmp/DeepPaperNote/source_first_migration_reports", help="Output root for reports.")
    p.add_argument("--reference-root", default="", help="Vault root for image reference checks before deleting page_* crops.")
    p.add_argument("--timeout", type=float, default=30.0, help="Download/render timeout passed to recovery script.")
    p.add_argument("--limit", type=int, default=0, help="Process at most N papers.")
    p.add_argument("--skip-existing-source", action="store_true", help="Skip source recovery if source_floats.json already exists.")
    p.add_argument("--skip-recover", action="store_true", help="Do not download or recover arXiv source; migrate only.")
    p.add_argument("--apply", action="store_true", help="Apply note migration; otherwise dry-run only.")
    p.add_argument(
        "--min-replacement-score",
        type=float,
        default=0.0,
        help="Pass through to migration; skip replacements below this score.",
    )
    p.add_argument(
        "--delete-replaced-page-crops",
        action="store_true",
        help="Pass through to migrate script; delete page_* files only when unreferenced.",
    )
    return p


def run(cmd: list[str]) -> tuple[int, float, str]:
    started = time.perf_counter()
    proc = subprocess.run(cmd, text=True, capture_output=True)
    return proc.returncode, time.perf_counter() - started, (proc.stdout + proc.stderr)[-4000:]


def load_migration_summary(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "summary": payload.get("summary", {}),
        "status": payload.get("status", ""),
        "replacements": payload.get("replacements", []),
        "skipped": payload.get("skipped", []),
        "manual_screenshot_tasks": payload.get("manual_screenshot_tasks", []),
        "would_delete": payload.get("would_delete", []),
        "deleted": payload.get("deleted", []),
        "delete_skipped": payload.get("delete_skipped", []),
    }


def write_markdown_report(path: Path, payload: dict[str, Any]) -> None:
    summary = payload.get("summary", {})
    apply = bool(summary.get("apply"))
    mode = "apply" if apply else "dry-run"
    lines = [
        "# Source-First Batch Migration Report",
        "",
        f"- Mode: `{mode}`",
        f"- Papers: {summary.get('papers', 0)}",
        f"- Planned/applied replacements: {summary.get('total_replacements', 0)}",
        f"- Skipped targets: {summary.get('total_skipped', 0)}",
        f"- Manual screenshot tasks: {summary.get('total_manual_screenshot_tasks', 0)}",
        f"- Recover failures: {summary.get('recover_failed', 0)}",
        f"- Migrate failures: {summary.get('migrate_failed', 0)}",
        f"- Minimum replacement score: {summary.get('min_replacement_score', 0)}",
    ]
    if apply:
        lines.append(f"- Deleted page_* files: {summary.get('total_deleted', 0)}")
        lines.append(f"- Delete skipped: {summary.get('total_delete_skipped', 0)}")
    else:
        lines.append(f"- Would delete after apply: {summary.get('total_would_delete', 0)}")
        lines.append(f"- Delete blocked (still referenced): {summary.get('total_delete_skipped', 0)}")
    lines.extend(
        [
            "",
            "## Per-Paper Summary",
            "",
            "| Paper | arXiv | Migrate | Replacements | Skipped | Manual screenshots | Would delete | Deleted | Delete skipped | Note |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for row in payload.get("papers", []):
        migrate = row.get("migrate", {})
        migrate_summary = migrate.get("summary", {})
        note_path = str(row.get("note_path", ""))
        if len(note_path) > 72:
            note_path = "..." + note_path[-69:]
        lines.append(
            f"| {row.get('paper_short_name', '')} | `{row.get('arxiv_id', '')}` | "
            f"`{migrate.get('status', '')}` | {migrate_summary.get('replacements', 0)} | "
            f"{migrate_summary.get('skipped', 0)} | {migrate_summary.get('manual_screenshot_tasks', 0)} | "
            f"{migrate_summary.get('would_delete', 0)} | "
            f"{migrate_summary.get('deleted', 0)} | {migrate_summary.get('delete_skipped', 0)} | `{note_path}` |"
        )

    lines.extend(["", "## Review First", ""])
    flagged = False
    for row in payload.get("papers", []):
        migrate = row.get("migrate", {})
        detail = migrate.get("detail", {})
        replacements = detail.get("replacements", [])
        skipped = detail.get("skipped", [])
        manual_tasks = detail.get("manual_screenshot_tasks", [])
        delete_skipped = detail.get("delete_skipped", [])
        if not replacements and not skipped and not manual_tasks and not delete_skipped:
            continue
        flagged = True
        short = row.get("paper_short_name", "")
        lines.append(f"### {short}")
        if replacements:
            lines.append("")
            lines.append("**Planned/applied replacements:**")
            for item in replacements[:20]:
                method = item.get("match_method", "")
                score = item.get("match_score", "")
                label = item.get("source_label", "")
                label_text = f", label={label}" if label else ""
                pdf_caption_text = ", pdf_caption" if item.get("pdf_caption_used") else ""
                lines.append(
                    f"- line {item.get('line')}: `{item.get('target')}` "
                    f"`{item.get('old_link')}` -> `{item.get('new_link')}` "
                    f"({method}, score={score}{label_text}{pdf_caption_text})"
                )
        if skipped:
            lines.append("")
            lines.append("**Skipped replacements:**")
            for item in skipped[:20]:
                target = item.get("target", "")
                if isinstance(target, list) and len(target) == 2:
                    target_text = f" `{target[0]} {target[1]}`"
                elif target:
                    target_text = f" `{target}`"
                else:
                    target_text = ""
                method = item.get("match_method", "")
                score = item.get("match_score", "")
                pdf_caption_text = ", pdf_caption" if item.get("pdf_caption_used") else ""
                match_text = f" ({method}, score={score}{pdf_caption_text})" if method else ""
                lines.append(
                    f"- line {item.get('line')}:{target_text} `{item.get('old_link')}` — `{item.get('reason')}`{match_text}"
                )
        if manual_tasks:
            lines.append("")
            lines.append("**Manual screenshot tasks:**")
            for item in manual_tasks[:20]:
                target = item.get("target", "")
                if isinstance(target, list) and len(target) >= 2:
                    target_text = f" `{target[0]} {target[1]}`"
                elif target:
                    target_text = f" `{target}`"
                else:
                    target_text = ""
                lines.append(
                    f"- line {item.get('line')}:{target_text} save as "
                    f"`{item.get('suggested_save_path')}`; embed `{item.get('suggested_embed')}` "
                    f"({item.get('reason')})"
                )
        if delete_skipped:
            lines.append("")
            lines.append("**Delete blocked:**")
            for item in delete_skipped[:20]:
                refs = item.get("remaining_references", 0)
                lines.append(f"- `{item.get('old_link')}` — `{item.get('reason')}` ({refs} refs)")
        lines.append("")

    if not flagged:
        lines.append("- No skipped replacements or blocked deletions in this run.")

    lines.extend(["", "## Per-Paper JSON", ""])
    for row in payload.get("papers", []):
        short = row.get("paper_short_name", "")
        lines.append(f"- `{short}`: `{short}_migration.json`")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parser().parse_args()
    scripts_dir = Path(__file__).resolve().parent
    inventory = json.loads(Path(args.inventory).expanduser().read_text(encoding="utf-8"))
    papers = inventory.get("papers", [])
    if args.limit:
        papers = papers[: args.limit]
    source_root = Path(args.source_root).expanduser()
    report_root = Path(args.report_root).expanduser()
    report_root.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    rows: list[dict[str, Any]] = []

    for paper in papers:
        short = str(paper["paper_short_name"])
        arxiv_id = str(paper["arxiv_id"])
        note = str(paper["note_path"])
        out_dir = source_root / short
        recover_report: dict[str, Any] = {"skipped": False}
        if args.skip_recover:
            recover_report["skipped"] = True
            recover_report["skip_recover"] = True
            recover_report["returncode"] = 0
            recover_report["elapsed_seconds"] = 0.0
        elif args.skip_existing_source and (out_dir / "source_floats.json").exists():
            recover_report["skipped"] = True
            recover_report["returncode"] = 0
            recover_report["elapsed_seconds"] = 0.0
        else:
            code, elapsed, output = run(
                [
                    py,
                    str(scripts_dir / "recover_arxiv_source_assets.py"),
                    "--arxiv-id",
                    arxiv_id,
                    "--note",
                    note,
                    "--out",
                    str(out_dir),
                    "--timeout",
                    str(args.timeout),
                    "--render-tables",
                ]
            )
            recover_report.update({"returncode": code, "elapsed_seconds": round(elapsed, 3), "output_tail": output})

        migrate_json = report_root / f"{short}_migration.json"
        migrate_cmd = [
            py,
            str(scripts_dir / "migrate_note_to_source_assets.py"),
            "--note",
            note,
            "--source-root",
            str(source_root),
            "--out",
            str(migrate_json),
            "--min-replacement-score",
            str(args.min_replacement_score),
        ]
        if args.reference_root:
            migrate_cmd.extend(["--reference-root", args.reference_root])
        if args.apply:
            migrate_cmd.append("--apply")
        if args.delete_replaced_page_crops:
            migrate_cmd.append("--delete-replaced-page-crops")
        code, elapsed, output = run(migrate_cmd)
        migrate_report: dict[str, Any] = {"returncode": code, "elapsed_seconds": round(elapsed, 3), "output_tail": output}
        if migrate_json.exists():
            try:
                detail = load_migration_summary(migrate_json)
                migrate_report["summary"] = detail["summary"]
                migrate_report["status"] = detail["status"]
                migrate_report["detail"] = {
                    "replacements": detail["replacements"],
                    "skipped": detail["skipped"],
                    "manual_screenshot_tasks": detail["manual_screenshot_tasks"],
                    "would_delete": detail["would_delete"],
                    "deleted": detail["deleted"],
                    "delete_skipped": detail["delete_skipped"],
                }
            except Exception as exc:
                migrate_report["json_error"] = str(exc)

        rows.append(
            {
                "paper_short_name": short,
                "arxiv_id": arxiv_id,
                "note_path": note,
                "source_dir": str(out_dir),
                "recover": recover_report,
                "migrate": migrate_report,
            }
        )
        print(
            f"{short}: recover={recover_report.get('returncode')} "
            f"migrate={migrate_report.get('returncode')} "
            f"summary={migrate_report.get('summary', {})}"
        )

    summary = {
        "papers": len(rows),
        "apply": args.apply,
        "min_replacement_score": args.min_replacement_score,
        "recover_failed": sum(1 for row in rows if row["recover"].get("returncode") not in {0, None}),
        "migrate_failed": sum(1 for row in rows if row["migrate"].get("returncode") != 0),
        "total_replacements": sum(int(row["migrate"].get("summary", {}).get("replacements", 0)) for row in rows),
        "total_skipped": sum(int(row["migrate"].get("summary", {}).get("skipped", 0)) for row in rows),
        "total_manual_screenshot_tasks": sum(
            int(row["migrate"].get("summary", {}).get("manual_screenshot_tasks", 0)) for row in rows
        ),
        "total_would_delete": sum(int(row["migrate"].get("summary", {}).get("would_delete", 0)) for row in rows),
        "total_deleted": sum(int(row["migrate"].get("summary", {}).get("deleted", 0)) for row in rows),
        "total_delete_skipped": sum(int(row["migrate"].get("summary", {}).get("delete_skipped", 0)) for row in rows),
    }
    payload = {"status": "ok", "script": "batch_source_first_migration.py", "summary": summary, "papers": rows}
    report_stem = "batch_apply_report" if args.apply else "batch_dry_run_report"
    json_path = report_root / f"{report_stem}.json"
    md_path = report_root / f"{report_stem}.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown_report(md_path, payload)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {md_path}")


if __name__ == "__main__":
    main()
