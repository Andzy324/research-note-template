from __future__ import annotations

from pathlib import Path

from image_link_index import (
    count_link_in_note,
    count_link_in_text,
    projected_reference_count_after_note_replacements,
    total_reference_count,
)


def test_count_markdown_and_wiki_image_links() -> None:
    text = "![Fig. 1](images/page_001.png) and ![[page_001.png]]"
    assert count_link_in_text(text, "images/page_001.png") == 2


def test_projected_reference_count_after_replacements(tmp_path: Path) -> None:
    note_a = tmp_path / "PaperA" / "PaperA.md"
    note_b = tmp_path / "PaperB" / "PaperB.md"
    note_a.parent.mkdir(parents=True)
    note_b.parent.mkdir(parents=True)
    note_a.write_text("![Fig. 1](images/page_001.png)\n", encoding="utf-8")
    note_b.write_text("See shared ![x](images/page_001.png)\n", encoding="utf-8")
    assert total_reference_count(tmp_path, "images/page_001.png") == 2
    projected = projected_reference_count_after_note_replacements(
        tmp_path,
        note_a,
        "images/page_001.png",
        replacements_in_note=1,
    )
    assert projected == 1
    assert count_link_in_note(note_a, "images/page_001.png") == 1
