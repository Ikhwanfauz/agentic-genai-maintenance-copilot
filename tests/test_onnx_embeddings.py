import sys
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.rag.embeddings import (
    OnnxMiniLMEmbeddingProvider,
    SentenceTransformerEmbeddingProvider,
    create_embedding_provider,
)


def test_sentence_transformer_remains_the_default() -> None:
    settings = Settings(_env_file=None, embedding_model_name="local-test-model")
    provider = create_embedding_provider(settings)
    assert isinstance(provider, SentenceTransformerEmbeddingProvider)
    assert provider.model_name == "local-test-model"


@pytest.mark.parametrize(
    "overrides",
    [
        {"embedding_backend": "unsupported"},
        {"embedding_backend": "onnx"},
        {
            "embedding_backend": "onnx",
            "embedding_onnx_directory": "/tmp/minilm",
            "embedding_model_name": "other-model",
        },
    ],
)
def test_invalid_onnx_configuration_is_rejected(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)


def test_onnx_selection_is_lazy_and_preserves_empty_documents(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, embedding_backend="onnx", embedding_onnx_directory=tmp_path)
    provider = create_embedding_provider(settings)
    assert isinstance(provider, OnnxMiniLMEmbeddingProvider)
    assert provider.dimension == 384
    assert provider.embed_documents([]) == []


@pytest.mark.parametrize("manifest", [None, "null", "{}", "{"])
def test_missing_or_invalid_artifact_has_a_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, manifest: str | None
) -> None:
    monkeypatch.setitem(sys.modules, "onnxruntime", ModuleType("onnxruntime"))
    if manifest is not None:
        (tmp_path / "manifest.json").write_text(manifest, encoding="utf-8")
    with pytest.raises(RuntimeError, match="bundled MiniLM ONNX artifact is missing or invalid"):
        OnnxMiniLMEmbeddingProvider(tmp_path).embed_query("pump vibration")
