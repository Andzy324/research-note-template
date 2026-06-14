#!/usr/bin/env python3
"""Run v1 PDF-only crop recovery and record per-step timing."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__ or "run crop recovery v1")
    p.add_argument("--note", required=True, help="Path to the Markdown note.")
    p.add_argument("--pdf", required=True, help="Path to the source PDF.")
    p.add_argument("--out", default="tmp/DeepPaperNote/crop_recovery_runs", help="Output root for this recovery run.")
    p.add_argument("--paper-short-name", default="", help="Optional output run name.")
    p.add_argument("--max-targets", type=int, default=20)
    p.add_argument("--include-resolved", action="store_true")
    p.add_argument("--render-dpi", type=int, default=300)
    return p


def safe_name(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in value).strip("_")
    return cleaned or "crop_recovery"


def run_step(name: str, command: list[str]) -> dict:
    start = time.perf_counter()
    proc = subprocess.run(command, text=True, capture_output=True)
    elapsed = time.perf_counter() - start
    return {
        "name": name,
        "command": command,
        "returncode": proc.returncode,
        "elapsed_seconds": round(elapsed, 3),
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def write_markdown_summary(path: Path, summary: dict) -> None:
    lines = [
        f"# Crop Recovery v1 Run: {summary['paper_short_name']}",
        "",
        f"- Note: `{summary['note_path']}`",
        f"- PDF: `{summary['pdf_path']}`",
        f"- Total elapsed seconds: {summary['total_elapsed_seconds']}",
        f"- Status: `{summary['status']}`",
        "",
        "## Steps",
        "",
        "| Step | Return Code | Seconds |",
        "| --- | ---: | ---: |",
    ]
    for step in summary["steps"]:
        lines.append(f"| {step['name']} | {step['returncode']} | {step['elapsed_seconds']} |")
    lines.extend(
        [
            "",
            "## Outputs",
            "",
            f"- Audit report: `{summary['outputs']['audit_json']}`",
            f"- Candidates: `{summary['outputs']['candidates_json']}`",
            f"- Scored candidates: `{summary['outputs']['scored_json']}`",
            f"- Manual tasks: `{summary['outputs']['manual_tasks_md']}`",
            f"- Rendered crops: `{summary['outputs']['rendered_dir']}`",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    total_start = time.perf_counter()
    args = parser().parse_args()
    scripts_dir = Path(__file__).resolve().parent
    note_path = Path(args.note).expanduser()
    pdf_path = Path(args.pdf).expanduser()
    if not note_path.exists():
        raise SystemExit(f"Note not found: {note_path}")
    if not pdf_path.exists():
        raise SystemExit(f"PDF not found: {pdf_path}")

    paper_short_name = args.paper_short_name or note_path.stem
    run_root = Path(args.out).expanduser() / safe_name(paper_short_name)
    audit_dir = run_root / "audit"
    candidates_dir = run_root / "candidates"
    rendered_dir = run_root / "rendered_crops"
    manual_tasks = run_root / f"{safe_name(paper_short_name)}_manual_crop_tasks.md"
    scored_json = candidates_dir / "scored_candidates.json"
    audit_json = audit_dir / f"{safe_name(note_path.stem)}_crop_audit.json"
    candidates_json = candidates_dir / "candidates.json"
    run_root.mkdir(parents=True, exist_ok=True)

    steps: list[dict] = []
    py = sys.executable

    steps.append(
        run_step(
            "audit_placeholders",
            [
                py,
                str(scripts_dir / "audit_crop_placeholders.py"),
                "--note",
                str(note_path),
                "--out",
                str(audit_dir),
            ],
        )
    )
    if steps[-1]["returncode"] == 0:
        generate_cmd = [
            py,
            str(scripts_dir / "generate_crop_candidates.py"),
            "--pdf",
            str(pdf_path),
            "--targets",
            str(audit_json),
            "--out",
            str(candidates_dir),
            "--max-targets",
            str(args.max_targets),
        ]
        if args.include_resolved:
            generate_cmd.append("--include-resolved")
        steps.append(run_step("generate_candidates", generate_cmd))

    if steps[-1]["returncode"] == 0:
        steps.append(
            run_step(
                "score_candidates",
                [
                    py,
                    str(scripts_dir / "check_crop_quality.py"),
                    "--pdf",
                    str(pdf_path),
                    "--candidates",
                    str(candidates_json),
                    "--out",
                    str(scored_json),
                ],
            )
        )

    if steps[-1]["returncode"] == 0:
        steps.append(
            run_step(
                "write_manual_tasks",
                [
                    py,
                    str(scripts_dir / "write_manual_crop_tasks.py"),
                    "--targets",
                    str(audit_json),
                    "--scored-candidates",
                    str(scored_json),
                    "--out",
                    str(manual_tasks),
                ],
            )
        )

    if steps[-1]["returncode"] == 0:
        steps.append(
            run_step(
                "render_selected_crops",
                [
                    py,
                    str(scripts_dir / "render_selected_crop.py"),
                    "--pdf",
                    str(pdf_path),
                    "--selected",
                    str(scored_json),
                    "--out",
                    str(rendered_dir),
                    "--dpi",
                    str(args.render_dpi),
                ],
            )
        )

    total_elapsed = time.perf_counter() - total_start
    status = "ok" if all(step["returncode"] == 0 for step in steps) else "failed"
    summary = {
        "status": status,
        "script": "run_crop_recovery_v1.py",
        "paper_short_name": paper_short_name,
        "note_path": str(note_path),
        "pdf_path": str(pdf_path),
        "total_elapsed_seconds": round(total_elapsed, 3),
        "steps": steps,
        "outputs": {
            "audit_json": str(audit_json),
            "candidates_json": str(candidates_json),
            "scored_json": str(scored_json),
            "manual_tasks_md": str(manual_tasks),
            "rendered_dir": str(rendered_dir),
        },
    }
    summary_json = run_root / "run_summary.json"
    summary_md = run_root / "run_summary.md"
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown_summary(summary_md, summary)
    print(f"Run summary written: {summary_json}")
    print(f"Run summary written: {summary_md}")
    print(f"Status: {status}, elapsed: {total_elapsed:.3f}s")
    if status != "ok":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
