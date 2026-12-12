from __future__ import annotations

from typing import TYPE_CHECKING

from app.rag.embeddings import EmbeddingProvider, OnnxMiniLMEmbeddingProvider
from app.schemas.rag import (
    EngineeringDocumentResult,
    EngineeringDocumentSearchInput,
    EngineeringDocumentSearchOutput,
)
from app.tools.exceptions import VectorStoreNotReadyError

if TYPE_CHECKING:
    from app.rag.vector_store import SQLVectorStore

# The pinned FP32 MiniLM backends differed by 7.66e-13 squared L2 for the same text.
# This permits at most 1e-6 L2 and applies only to identical normalized text.
_ONNX_IDENTICAL_TEXT_MAX_SQUARED_DISTANCE = 1e-12


def calculate_relevance_score(distance: float) -> float:
    return 1.0 / (1.0 + max(distance, 0.0))


def applies_to_asset(
    applicable_assets: str,
    asset_code: str | None,
) -> bool:
    if asset_code is None:
        return True

    normalized_assets = applicable_assets.lower()

    return asset_code.lower() in normalized_assets or "all rotating equipment" in normalized_assets


def search_engineering_docs(
    client: SQLVectorStore,
    embedding_provider: EmbeddingProvider,
    collection_name: str,
    tool_input: EngineeringDocumentSearchInput,
) -> EngineeringDocumentSearchOutput:
    collection_count = client.count(collection_name)

    if collection_count == 0:
        raise VectorStoreNotReadyError(collection_name)

    candidate_count = min(
        collection_count,
        max(tool_input.top_k * 5, tool_input.top_k),
    )

    query_embedding = embedding_provider.embed_query(tool_input.query)
    matches = client.search(
        collection_name,
        query_embedding,
        candidate_count,
    )

    results: list[EngineeringDocumentResult] = []

    for match in matches:
        chunk_id = match.chunk_id
        document = match.content
        metadata = match.metadata or {}
        distance = match.distance

        applicable_assets = str(
            metadata.get(
                "applicable_assets",
                "unspecified",
            )
        )
        relevance_score = calculate_relevance_score(float(distance))

        if not applies_to_asset(
            applicable_assets,
            tool_input.asset_code,
        ):
            continue

        if relevance_score < tool_input.minimum_relevance and not (
            isinstance(embedding_provider, OnnxMiniLMEmbeddingProvider)
            and 0.0 < distance <= _ONNX_IDENTICAL_TEXT_MAX_SQUARED_DISTANCE
            and tool_input.query == " ".join(document.split())
        ):
            continue

        document_id = str(metadata.get("document_id", "unknown"))
        section = str(metadata.get("section", "unknown"))
        source_path = str(metadata.get("source_path", "unknown"))

        results.append(
            EngineeringDocumentResult(
                chunk_id=chunk_id,
                document_id=document_id,
                title=str(metadata.get("title", "unknown")),
                section=section,
                source_path=source_path,
                applicable_assets=applicable_assets,
                content=document,
                distance=round(float(distance), 6),
                relevance_score=round(relevance_score, 6),
                citation=f"{document_id} | {section} | {source_path}",
            )
        )

        if len(results) >= tool_input.top_k:
            break

    return EngineeringDocumentSearchOutput(
        query=tool_input.query,
        asset_code=tool_input.asset_code,
        returned_result_count=len(results),
        results=results,
    )
