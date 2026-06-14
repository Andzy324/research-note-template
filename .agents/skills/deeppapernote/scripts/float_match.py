#!/usr/bin/env python3
"""Match note figure/table callouts to recovered arXiv source floats."""

from __future__ import annotations

import re
from typing import Any

CALLOUT_RE = re.compile(r"^\s*>\s*\[!figure\]\s*(.*)$", re.IGNORECASE)
STATUS_RE = re.compile(r"^\s*>\s*Current status:\s*(.*)$", re.IGNORECASE)
LABEL_IN_TEXT_RE = re.compile(r"`((?:fig|tab|table|app):[a-zA-Z0-9:_-]+)`")
ORIGINAL_FIGURE_RE = re.compile(r"\*\*Original figure:\*\*\s*(.+)", re.IGNORECASE)
PLACEMENT_REASON_RE = re.compile(r"Placement reason:\s*(.+)", re.IGNORECASE)
TARGET_RE = re.compile(r"\b(Fig(?:ure)?|Table)\.?\s*([0-9]+)\b", re.IGNORECASE)
TARGET_PREFIX_RE = re.compile(r"^\s*(?:Fig(?:ure)?|Table)\.?\s*[0-9]+\s*:?\s*", re.IGNORECASE)

# Strong caption correlation: require meaningful token overlap, not generic words only.
STRONG_CAPTION_THRESHOLD = 0.28
MIN_TOKEN_OVERLAP = 2
MIN_ORDER_CAPTION_SCORE = 0.30
AMBIGUITY_MARGIN = 0.06
PDF_CAPTION_IDENTITY_THRESHOLD = 0.75
CROSS_ORDER_CAPTION_OVERRIDE_THRESHOLD = 0.68
CROSS_ORDER_CAPTION_OVERRIDE_MARGIN = 0.12

STOPWORDS = {
    "figure",
    "table",
    "fig",
    "current",
    "status",
    "original",
    "placement",
    "reason",
    "suggested",
    "real",
    "image",
    "inserted",
    "from",
    "with",
    "that",
    "this",
    "the",
    "and",
    "for",
    "our",
    "paper",
    "shows",
    "illustrates",
    "using",
    "into",
    "through",
    "where",
    "which",
    "while",
    "then",
    "than",
    "also",
    "such",
    "over",
    "under",
    "between",
    "across",
    "method",
    "results",
    "model",
    "scene",
    "scenes",
    "object",
    "objects",
    "visualization",
    "overview",
    "comparison",
    "comparisons",
    "state",
    "art",
}


def target_from_text(text: str) -> tuple[str, int] | None:
    match = TARGET_RE.search(text or "")
    if not match:
        return None
    kind = "table" if match.group(1).lower().startswith("table") else "figure"
    return kind, int(match.group(2))


def tokens(text: str) -> set[str]:
    normalized = (text or "").lower().replace("-", " ")
    out = set()
    for tok in re.findall(r"[A-Za-z][A-Za-z]{2,}", normalized):
        if tok in STOPWORDS:
            continue
        if len(tok) > 4 and tok.endswith("s"):
            tok = tok[:-1]
        out.add(tok)
    return out


def label_tokens(label: str) -> set[str]:
    if not label:
        return set()
    slug = label.split(":", 1)[-1]
    return tokens(slug.replace("_", " "))


def record_kind(record: dict[str, Any]) -> str:
    """Return semantic figure/table kind, allowing figure-like floats in table envs."""
    label = str(record.get("label", "")).strip().lower()
    if label.startswith("fig:"):
        return "figure"
    if label.startswith(("tab:", "table:")):
        return "table"
    return str(record.get("type", "")).lower()


def token_similarity(a: str, b: str) -> float:
    ta = tokens(a)
    tb = tokens(b)
    if not ta or not tb:
        return 0.0
    intersection = len(ta & tb)
    if intersection < MIN_TOKEN_OVERLAP:
        return 0.0
    jaccard = intersection / len(ta | tb)
    overlap = intersection / min(len(ta), len(tb))
    return max(jaccard, overlap * 0.8)


def normalize_phrase(text: str) -> str:
    stripped = TARGET_PREFIX_RE.sub("", text or "")
    stripped = re.sub(r"\[[0-9,\s-]+\]", " ", stripped)
    stripped = re.sub(r"[^a-zA-Z0-9]+", " ", stripped.lower()).strip()
    return re.sub(r"\s+", " ", stripped)


def compact_phrase(text: str) -> str:
    """Normalize caption text for PDF hyphenation and source CamelCase variants."""
    return re.sub(r"[^a-z0-9]+", "", normalize_phrase(text))


def exact_caption_body_match(query: str, corpus: str) -> bool:
    """Return True only when the meaningful caption bodies are identical.

    Figure/Table prefixes may differ between PDF captions and source captions,
    but after removing that prefix the remaining text must match completely.
    """
    query_body = normalize_phrase(query)
    corpus_body = normalize_phrase(corpus)
    if not query_body or not corpus_body:
        return False
    if query_body == corpus_body:
        return True
    compact_query = compact_phrase(query)
    compact_corpus = compact_phrase(corpus)
    return bool(compact_query and compact_query == compact_corpus)


def exact_caption_phrase_score(query: str, corpus: str) -> float:
    """High-confidence match for a real note title/caption embedded in source caption."""
    if exact_caption_body_match(query, corpus):
        return 1.0
    phrase = normalize_phrase(query)
    target = normalize_phrase(corpus)
    if len(phrase) < 18 or len(target) < 18:
        return 0.0
    if phrase in target or target in phrase:
        return 0.96
    compact_query = compact_phrase(query)
    compact_corpus = compact_phrase(corpus)
    if len(compact_query) >= 18 and len(compact_corpus) >= 18:
        if compact_query in compact_corpus or compact_corpus in compact_query:
            return 0.96
    # Permit short leading-caption agreement such as "Ablation of ..." before details.
    phrase_words = phrase.split()
    target_words = target.split()
    if len(phrase_words) >= 4 and target_words[: len(phrase_words)] == phrase_words:
        return 0.92
    if len(target_words) >= 4 and phrase_words[: len(target_words)] == target_words:
        return 0.92
    min_len = min(len(phrase_words), len(target_words))
    if min_len >= 6 and phrase_words[:min_len] == target_words[:min_len]:
        return 0.88
    return 0.0


def placement_reason_from_block(block_text: str) -> str:
    match = PLACEMENT_REASON_RE.search(block_text or "")
    return match.group(1).strip() if match else ""


def collect_callout_context(lines: list[str], image_line_index: int) -> dict[str, str]:
    block: list[str] = []
    title = ""
    for idx in range(image_line_index, max(-1, image_line_index - 16), -1):
        line = lines[idx]
        match = CALLOUT_RE.match(line)
        if match:
            title = match.group(1).strip()
            block = lines[idx : image_line_index + 1]
            break
        if line.strip().startswith(">") or not block:
            block.insert(0, line)
        elif block:
            break
    block_text = "\n".join(block)
    status = ""
    original_figure = ""
    labels: list[str] = []
    for line in block:
        status_match = STATUS_RE.match(line)
        if status_match:
            status = status_match.group(1).strip()
            labels.extend(LABEL_IN_TEXT_RE.findall(status))
        original_match = ORIGINAL_FIGURE_RE.search(line)
        if original_match:
            original_figure = original_match.group(1).strip()
    return {
        "title": title,
        "block_text": block_text,
        "placement_reason": placement_reason_from_block(block_text),
        "status": status,
        "original_figure": original_figure,
        "labels": labels,
    }


def build_match_query(alt: str, context: dict[str, str]) -> str:
    """Use only direct caption-like text for automatic matching."""
    parts = [
        alt,
        context.get("title", ""),
        context.get("original_figure", ""),
    ]
    return " ".join(part for part in parts if part).strip()


def record_caption_corpus(record: dict[str, Any]) -> str:
    caption = str(record.get("caption", "") or record.get("caption_short", ""))
    label = str(record.get("label", ""))
    display = str(record.get("display_name", ""))
    label_text = " ".join(sorted(label_tokens(label)))
    return " ".join(part for part in [caption, label, label_text, display] if part).strip()


def has_source_caption_text(record: dict[str, Any]) -> bool:
    return bool(str(record.get("caption", "") or record.get("caption_short", "")).strip())


def has_strong_caption_coverage(query: str, record: dict[str, Any]) -> bool:
    """Reject broad PDF captions that only partially overlap a short source caption."""
    if exact_caption_phrase_score(query, record_caption_corpus(record)) >= 0.88:
        return True
    query_tokens = tokens(query)
    corpus_tokens = tokens(record_caption_corpus(record))
    if not query_tokens or not corpus_tokens:
        return False
    query_coverage = len(query_tokens & corpus_tokens) / len(query_tokens)
    required_coverage = 0.55 if len(query_tokens) <= 12 else 0.35
    return query_coverage >= required_coverage


def strong_caption_score(record: dict[str, Any], *, target_type: str, query: str) -> float:
    corpus = record_caption_corpus(record)
    if not corpus.strip():
        return 0.0

    caption_only = str(record.get("caption", "") or record.get("caption_short", ""))
    score = max(
        exact_caption_phrase_score(query, caption_only),
        exact_caption_phrase_score(query, corpus),
        token_similarity(query, corpus),
    )
    label = str(record.get("label", "")).strip().lower()
    query_lower = query.lower()

    if label and label in query_lower:
        score = max(score, 0.55)

    overlap = label_tokens(label) & tokens(query)
    if len(overlap) >= 2:
        score = max(score, 0.45 + min(0.2, 0.05 * len(overlap)))
    elif len(overlap) == 1:
        token = next(iter(overlap))
        if len(token) >= 6:
            score = max(score, 0.42)

    slug = label.split(":", 1)[-1].replace("_", "").lower()
    query_toks = tokens(query)
    if slug and query_toks:
        substr_hits = sum(1 for tok in query_toks if tok in slug or tok.rstrip("s") in slug)
        if substr_hits >= 2:
            score = max(score, 0.4 + min(0.25, 0.06 * substr_hits))

    # Deprioritize appendix-only floats unless the note mentions them.
    if label.startswith("app:") and "appendix" not in query_lower and "app:" not in query_lower:
        score *= 0.25

    if record_kind(record) == target_type:
        score += 0.04

    if not str(record.get("caption", "")).strip() and not overlap:
        score = min(score, 0.08)

    return min(1.0, score)


def index_source_floats(floats: list[dict[str, Any]]) -> tuple[dict[tuple[str, int], dict[str, Any]], dict[str, dict[str, Any]]]:
    by_order: dict[tuple[str, int], dict[str, Any]] = {}
    by_label: dict[str, dict[str, Any]] = {}
    for record in floats:
        kind = str(record.get("type", "")).lower()
        try:
            order = int(record.get("order"))
        except Exception:
            continue
        if kind in {"figure", "table"}:
            by_order[(kind, order)] = record
        label = str(record.get("label", "")).strip().lower()
        if label:
            by_label[label] = record
    return by_order, by_label


def rank_caption_candidates(
    floats: list[dict[str, Any]],
    *,
    target_type: str,
    query: str,
) -> list[tuple[float, dict[str, Any]]]:
    scored: list[tuple[float, dict[str, Any]]] = []
    for record in floats:
        score = strong_caption_score(record, target_type=target_type, query=query)
        if score > 0:
            scored.append((score, record))
    scored.sort(
        key=lambda item: (
            0 if exact_caption_body_match(query, str(item[1].get("caption", "") or item[1].get("caption_short", ""))) else 1,
            -item[0],
            str(item[1].get("label", "")),
        )
    )
    return scored


def find_source_record(
    floats: list[dict[str, Any]],
    by_order: dict[tuple[str, int], dict[str, Any]],
    by_label: dict[str, dict[str, Any]],
    *,
    target_type: str,
    target_order: int,
    query: str,
    context_labels: list[str],
    allow_cross_order_caption_identity: bool = False,
) -> tuple[dict[str, Any] | None, str, float]:
    for raw_label in context_labels:
        record = by_label.get(raw_label.strip().lower())
        if record is not None and record_kind(record) == target_type:
            return record, "label", 1.0

    for record in floats:
        if record_kind(record) != target_type:
            continue
        label = str(record.get("label", "")).strip().lower()
        if label and label in query.lower():
            return record, "label", 0.95

    typed_floats = [record for record in floats if record_kind(record) == target_type]
    ranked = rank_caption_candidates(typed_floats, target_type=target_type, query=query)
    order_record = by_order.get((target_type, target_order))
    if ranked:
        best_score, best = ranked[0]
        second_score = ranked[1][0] if len(ranked) > 1 else 0.0
        if exact_caption_body_match(query, str(best.get("caption", "") or best.get("caption_short", ""))):
            return best, "caption_exact", 1.0
        best_order = int(best.get("order", -1))
        order_score = strong_caption_score(order_record, target_type=target_type, query=query) if order_record is not None else 0.0
        if best_order != target_order and best_score >= STRONG_CAPTION_THRESHOLD:
            if order_record is not None and order_score >= STRONG_CAPTION_THRESHOLD and (best_score - order_score) <= AMBIGUITY_MARGIN:
                return order_record, "caption_order_tiebreak", order_score
            if (
                allow_cross_order_caption_identity
                and best_score >= PDF_CAPTION_IDENTITY_THRESHOLD
                and ((best_score - second_score) >= AMBIGUITY_MARGIN or second_score < PDF_CAPTION_IDENTITY_THRESHOLD)
            ):
                return best, "pdf_caption_identity_cross_order", best_score
            if (
                allow_cross_order_caption_identity
                and has_source_caption_text(best)
                and has_strong_caption_coverage(query, best)
                and (best_score - second_score) >= AMBIGUITY_MARGIN
            ):
                return best, "pdf_caption_strong_cross_order", best_score
            return None, "caption_number_mismatch", best_score
        if best_score >= STRONG_CAPTION_THRESHOLD and (best_score - second_score) >= AMBIGUITY_MARGIN:
            return best, "caption", best_score
        if best_score >= STRONG_CAPTION_THRESHOLD and second_score < STRONG_CAPTION_THRESHOLD:
            return best, "caption", best_score

    if order_record is not None:
        order_score = strong_caption_score(order_record, target_type=target_type, query=query)
        return None, "order_only_disabled", order_score

    return None, "unmatched", ranked[0][0] if ranked else 0.0
