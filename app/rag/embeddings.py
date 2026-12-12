from __future__ import annotations

import json
from collections.abc import Sequence
from hashlib import file_digest
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import onnxruntime
    from sentence_transformers import SentenceTransformer
    from tokenizers import Tokenizer

    from app.core.config import Settings

MINILM_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MINILM_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MINILM_WEIGHTS_SHA256 = "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db"
MINILM_TOKENIZER_SHA256 = "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"
MINILM_SEQUENCE_LENGTH = 256
MINILM_DIMENSION = 384
ONNX_INPUTS = ("input_ids", "attention_mask", "token_type_ids")


class EmbeddingProvider(Protocol):
    def embed_documents(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbeddingProvider:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: SentenceTransformer | None = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)

        return self._model

    @property
    def dimension(self) -> int:
        dimension = self.model.get_embedding_dimension()

        if dimension is None:
            raise RuntimeError(f"Embedding dimension is unavailable for '{self.model_name}'.")

        return dimension

    def embed_documents(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]:
        if not texts:
            return []

        embeddings = self.model.encode(
            list(texts),
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return embeddings.tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


class OnnxMiniLMEmbeddingProvider:
    model_name = MINILM_MODEL
    dimension = MINILM_DIMENSION
    batch_size = 8

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._runtime: tuple[onnxruntime.InferenceSession, Tokenizer] | None = None
        self._lock = Lock()

    def _load(self) -> tuple[onnxruntime.InferenceSession, Tokenizer]:
        if self._runtime is not None:
            return self._runtime

        import onnxruntime
        from tokenizers import Tokenizer

        try:
            manifest = json.loads((self._directory / "manifest.json").read_text(encoding="utf-8"))
            model = self._directory / "model.onnx"
            tokenizer_path = self._directory / "tokenizer.json"
            expected = {
                "model": MINILM_MODEL,
                "revision": MINILM_REVISION,
                "weights_sha256": MINILM_WEIGHTS_SHA256,
                "tokenizer_sha256": MINILM_TOKENIZER_SHA256,
                "sequence_length": MINILM_SEQUENCE_LENGTH,
                "dimension": MINILM_DIMENSION,
                "opset": 17,
            }
            if not isinstance(manifest, dict) or any(
                manifest.get(key) != value for key, value in expected.items()
            ):
                raise ValueError("unexpected artifact provenance")
            if (
                sha256_file(model) != manifest.get("onnx_sha256")
                or sha256_file(tokenizer_path) != MINILM_TOKENIZER_SHA256
            ):
                raise ValueError("artifact checksum mismatch")

            tokenizer = Tokenizer.from_file(str(tokenizer_path))
            tokenizer.enable_truncation(max_length=MINILM_SEQUENCE_LENGTH)
            tokenizer.no_padding()
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = options.inter_op_num_threads = 1
            options.execution_mode = onnxruntime.ExecutionMode.ORT_SEQUENTIAL
            session = onnxruntime.InferenceSession(
                str(model), options, providers=["CPUExecutionProvider"]
            )
            inputs = session.get_inputs()
            outputs = session.get_outputs()
            if (
                tuple(item.name for item in inputs) != ONNX_INPUTS
                or any(item.type != "tensor(int64)" or len(item.shape) != 2 for item in inputs)
                or len(outputs) != 1
                or outputs[0].name != "embeddings"
                or outputs[0].type != "tensor(float)"
                or len(outputs[0].shape) != 2
                or outputs[0].shape[-1] != self.dimension
            ):
                raise ValueError("unexpected ONNX input or output signature")
        except Exception as error:
            raise RuntimeError(
                "The bundled MiniLM ONNX artifact is missing or invalid. "
                "Verify model.onnx, tokenizer.json and manifest.json."
            ) from error

        self._runtime = session, tokenizer
        return self._runtime

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []

        import numpy as np

        vectors: list[list[float]] = []
        with self._lock:
            session, tokenizer = self._load()
            for start in range(0, len(texts), self.batch_size):
                batch = [
                    tokenizer.encode(text.strip())
                    for text in texts[start : start + self.batch_size]
                ]
                width = max(len(item.ids) for item in batch)
                for item in batch:
                    item.pad(width, pad_id=0, pad_token="[PAD]")
                fields = ("ids", "attention_mask", "type_ids")
                inputs = {
                    name: np.asarray([getattr(item, field) for item in batch], dtype=np.int64)
                    for name, field in zip(ONNX_INPUTS, fields, strict=True)
                }
                (output,) = session.run(["embeddings"], inputs)
                if (
                    output.shape != (len(batch), self.dimension)
                    or not np.isfinite(output).all()
                    or not np.allclose(np.linalg.norm(output, axis=1), 1, atol=1e-5, rtol=0)
                ):
                    raise RuntimeError("MiniLM ONNX returned invalid embedding vectors.")
                vectors.extend(output.tolist())
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def create_embedding_provider(
    settings: Settings,
) -> SentenceTransformerEmbeddingProvider | OnnxMiniLMEmbeddingProvider:
    if settings.embedding_backend == "onnx":
        if settings.embedding_onnx_directory is None:
            raise ValueError("EMBEDDING_ONNX_DIRECTORY is required for ONNX.")
        return OnnxMiniLMEmbeddingProvider(settings.embedding_onnx_directory)
    return SentenceTransformerEmbeddingProvider(settings.embedding_model_name)
