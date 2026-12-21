"""Measure AI quality on fixed questions, so claims about it can be checked."""

import json
from pathlib import Path

RETRIEVAL_FILE = Path(__file__).parents[2] / "evaluation" / "retrieval.json"


def retrieval_scores(rank, questions: list[tuple[str, str | None]], threshold: float) -> dict:
    """`rank(question)` returns [(heading, similarity), ...], best first, without a threshold."""
    first = top4 = missed = refused = 0
    answerable = [q for q in questions if q[1] is not None]
    off_topic = [q for q in questions if q[1] is None]
    for question, expected in answerable:
        headings = [h for h, score in rank(question)[:4] if score >= threshold]
        first += headings[:1] == [expected]
        top4 += expected in headings
        missed += not headings
    for question, _ in off_topic:
        refused += not any(score >= threshold for _, score in rank(question))
    share = lambda n, total: round(100 * n / total, 1)  # noqa: E731
    return {
        "right_passage_first": share(first, len(answerable)),
        "right_passage_in_top_4": share(top4, len(answerable)),
        "answerable_but_nothing_found": share(missed, len(answerable)),
        "off_topic_refused": share(refused, len(off_topic)),
        "answerable": len(answerable),
        "off_topic": len(off_topic),
    }


def retrieval_questions(part: str) -> list[tuple[str, str | None]]:
    return [tuple(q) for q in json.loads(RETRIEVAL_FILE.read_text())[part]]


CLASSIFICATION_FILE = RETRIEVAL_FILE.with_name("classification.json")


def classification_scores(classify) -> tuple[int, dict]:
    """`classify(text)` returns (category, priority)."""
    items = json.loads(CLASSIFICATION_FILE.read_text())["items"]
    category_right = priority_right = 0
    for text, category, priorities in items:
        got_category, got_priority = classify(text)
        category_right += got_category == category
        priority_right += got_priority in priorities
    return len(items), {
        "category_right": round(100 * category_right / len(items), 1),
        "priority_acceptable": round(100 * priority_right / len(items), 1),
    }


def answer_scores(answer, questions: list[tuple[str, str | None]]) -> dict:
    """`answer(question)` returns the cited headings, or None if it declined to answer."""
    answerable = [q for q in questions if q[1] is not None]
    off_topic = [q for q in questions if q[1] is None]
    results = [(answer(q), expected) for q, expected in answerable]
    return {
        "answered_citing_right_passage": round(
            100 * sum(got is not None and want in got for got, want in results) / len(results), 1
        ),
        "answerable_but_declined": round(
            100 * sum(got is None for got, _ in results) / len(results), 1
        ),
        "off_topic_declined": round(
            100 * sum(answer(q) is None for q, _ in off_topic) / len(off_topic), 1
        ),
    }
