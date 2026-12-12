from math import nextafter
from unittest.mock import Mock

import pytest

from app.rag.embeddings import OnnxMiniLMEmbeddingProvider
from app.rag.vector_store import SQLVectorStore, VectorMatch
from app.schemas.rag import EngineeringDocumentResult, EngineeringDocumentSearchInput
from app.tools.rag import calculate_relevance_score, search_engineering_docs

QUERY = "Verify the evidence before issuing a work order."
OBSERVED_SQUARED_DISTANCE = 7.656287171094178e-13


def match(name: str, distance: float, *, content: str = QUERY, asset: str = "P-101") -> VectorMatch:
    return VectorMatch(
        chunk_id=name,
        content=content,
        metadata={
            "document_id": name,
            "section": "Evidence",
            "source_path": "synthetic.md",
            "applicable_assets": asset,
        },
        distance=distance,
    )


def search(
    matches: list[VectorMatch], threshold: float, *, onnx: bool
) -> list[EngineeringDocumentResult]:
    store = Mock(spec=SQLVectorStore)
    store.count.return_value = len(matches)
    store.search.return_value = matches
    provider = Mock(spec=OnnxMiniLMEmbeddingProvider) if onnx else Mock()
    provider.embed_query.return_value = [1.0]
    return search_engineering_docs(
        store,
        provider,
        "synthetic",
        EngineeringDocumentSearchInput(
            asset_code="P-101", query=QUERY, top_k=10, minimum_relevance=threshold
        ),
    ).results


def test_exact_legacy_score_one_remains_eligible() -> None:
    assert calculate_relevance_score(0) == 1.0
    assert [result.chunk_id for result in search([match("exact", 0)], 1, onnx=False)] == ["exact"]


def test_exact_onnx_text_with_measured_distance_preserves_tied_citations() -> None:
    assert calculate_relevance_score(OBSERVED_SQUARED_DISTANCE) < 1.0
    matches = [
        match("exact-a", OBSERVED_SQUARED_DISTANCE),
        match(
            "exact-b",
            OBSERVED_SQUARED_DISTANCE,
            content=QUERY.replace("evidence before", "evidence\n before"),
        ),
    ]
    results = search(matches, 1, onnx=True)
    assert [result.citation for result in results] == [
        "exact-a | Evidence | synthetic.md",
        "exact-b | Evidence | synthetic.md",
    ]


def test_score_one_excludes_different_text_wrong_asset_and_excess_distance() -> None:
    matches = [
        match("different", OBSERVED_SQUARED_DISTANCE, content=QUERY.replace("before", "after")),
        match("wrong-asset", OBSERVED_SQUARED_DISTANCE, asset="M-201"),
        match("too-far", nextafter(1e-12, 1)),
        match("irrelevant", 2.0, content="The cafeteria closes at five."),
    ]
    assert search(matches, 1, onnx=True) == []
    assert search([match("close", OBSERVED_SQUARED_DISTANCE)], 1, onnx=False) == []
    assert [r.chunk_id for r in search([match("limit", 1e-12)], 1, onnx=True)] == ["limit"]


def test_identical_text_equivalence_preserves_monotonic_cutoff_eligibility() -> None:
    raw_score = calculate_relevance_score(OBSERVED_SQUARED_DISTANCE)
    matches = [
        match("different", OBSERVED_SQUARED_DISTANCE, content=QUERY + " Extra text."),
        match("identical", OBSERVED_SQUARED_DISTANCE),
    ]
    assert [r.chunk_id for r in search(matches, raw_score, onnx=True)] == ["different", "identical"]
    for cutoff in (nextafter(raw_score, 1), nextafter(1, 0), 1):
        assert [r.chunk_id for r in search(matches, cutoff, onnx=True)] == ["identical"]


@pytest.mark.parametrize("threshold", [0.01, 0.25, 0.5, 0.75, 0.99, 1 - 1e-8])
def test_interior_cutoffs_use_raw_unrounded_relevance(threshold: float) -> None:
    above = threshold + 1e-9
    below = threshold - 1e-9
    assert round(above, 6) == round(below, 6)
    matches = [match("above", 1 / above - 1), match("below", 1 / below - 1)]
    assert [result.chunk_id for result in search(matches, threshold, onnx=True)] == ["above"]


def test_zero_cutoff_and_default_irrelevance_exclusion() -> None:
    matches = [match("relevant", 1.0), match("irrelevant", 5.0, content="Cafeteria hours")]
    assert [result.chunk_id for result in search(matches, 0, onnx=True)] == [
        "relevant",
        "irrelevant",
    ]
    assert [result.chunk_id for result in search(matches, 0.25, onnx=True)] == ["relevant"]
