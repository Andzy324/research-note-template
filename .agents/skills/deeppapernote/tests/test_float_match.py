from __future__ import annotations

from crop_recovery_schema import slugify_id
from float_match import (
    build_match_query,
    collect_callout_context,
    find_source_record,
    index_source_floats,
    strong_caption_score,
)


def test_slugify_truncates_long_labels() -> None:
    long_text = "a" * 200
    slug = slugify_id(long_text, max_length=48)
    assert len(slug) <= 48
    assert "_" in slug


def test_label_match_prefers_fig_label_over_order() -> None:
    floats = [
        {
            "type": "table",
            "order": 6,
            "display_name": "Table 6",
            "label": "fig:sage10k",
            "caption": "SAGE-10k dataset preview and statistics",
            "recovered_assets": [],
        },
        {
            "type": "figure",
            "order": 6,
            "display_name": "Figure 6",
            "label": "fig:other",
            "caption": "unrelated caption",
            "recovered_assets": [],
        },
    ]
    by_order, by_label = index_source_floats(floats)
    context = {
        "title": "",
        "placement_reason": "Fig. 6 documents the scale of the released SAGE-10k dataset.",
        "original_figure": "Fig. 6",
        "labels": ["fig:sage10k"],
        "block_text": "",
        "status": "",
    }
    query = build_match_query("Figure 6", context)
    record, method, _score = find_source_record(
        floats,
        by_order,
        by_label,
        target_type="figure",
        target_order=6,
        query=query,
        context_labels=context["labels"],
    )
    assert method == "label"
    assert record is not None
    assert record["label"] == "fig:sage10k"


def test_sceneweaver_toolcards_beats_appendix_prompt() -> None:
    floats = [
        {
            "type": "figure",
            "order": 3,
            "display_name": "Figure 3",
            "label": "fig:toolcards",
            "caption": "A visualization of standardized tool interfaces and the reflective planning process.",
            "recovered_assets": ["/tmp/toolcard.png"],
        },
        {
            "type": "figure",
            "order": 20,
            "display_name": "Figure 20",
            "label": "app:tab:tool_refine_rotation",
            "caption": "Metadata of Refiner: VLM - Update Rotation.",
            "recovered_assets": [],
        },
    ]
    by_order, by_label = index_source_floats(floats)
    lines = [
        "> [!figure]",
        "> **Original figure:** Fig. 3",
        "> Placement reason: Fig. 3 illustrates tool cards and a planning example where the agent first fixes rotation and then adds laundry objects.",
        "> ![Figure 3](images/page_005_fig_figure_3.png)",
    ]
    context = collect_callout_context(lines, 3)
    query = build_match_query("Figure 3", context)
    record, method, score = find_source_record(
        floats,
        by_order,
        by_label,
        target_type="figure",
        target_order=3,
        query=query,
        context_labels=[],
    )
    assert record is not None
    assert record["label"] == "fig:toolcards"
    assert method == "caption"
    assert score >= 0.28
    assert strong_caption_score(floats[1], target_type="figure", query=query) < strong_caption_score(
        floats[0], target_type="figure", query=query
    )
