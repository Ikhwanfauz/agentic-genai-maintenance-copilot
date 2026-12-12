"""Export the pinned cached MiniLM snapshot without accessing the network."""

import argparse
import json
from importlib.metadata import version
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import onnx
import torch
from transformers import AutoModel

from app.rag.embeddings import (
    MINILM_DIMENSION,
    MINILM_MODEL,
    MINILM_REVISION,
    MINILM_SEQUENCE_LENGTH,
    MINILM_TOKENIZER_SHA256,
    MINILM_WEIGHTS_SHA256,
    ONNX_INPUTS,
    sha256_file,
)

ENCODER_CONFIG_SHA256 = "953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41"
SENTENCE_CONFIG_SHA256 = "fc1993fde0a95c24ec6c022539d41cf6e2f7c9721e5415d6fb6897472a9cd4b7"


class MiniLM(torch.nn.Module):
    def __init__(self, encoder: torch.nn.Module) -> None:
        super().__init__()
        self.encoder = encoder

    def forward(self, input_ids, attention_mask, token_type_ids):
        hidden = self.encoder(
            input_ids=input_ids,
            attention_mask=attention_mask,
            token_type_ids=token_type_ids,
            return_dict=False,
        )[0]
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
        pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
        return torch.nn.functional.normalize(pooled, p=2, dim=1).reshape(-1, MINILM_DIMENSION)


def export(snapshot: Path, output: Path, license_file: Path) -> None:
    if output.exists():
        raise FileExistsError("Choose a new output directory for the MiniLM bundle.")
    assets = {
        "config.json": ENCODER_CONFIG_SHA256,
        "sentence_bert_config.json": SENTENCE_CONFIG_SHA256,
        "model.safetensors": MINILM_WEIGHTS_SHA256,
        "tokenizer.json": MINILM_TOKENIZER_SHA256,
    }
    for filename, digest in assets.items():
        if sha256_file(snapshot / filename) != digest:
            raise ValueError(f"Unexpected cached MiniLM file: {filename}")
    model_card = snapshot / "README.md"
    if "license: apache-2.0" not in model_card.read_text(encoding="utf-8"):
        raise ValueError("The cached MiniLM model card must identify Apache-2.0.")
    if "Apache License" not in license_file.read_text(encoding="utf-8"):
        raise ValueError("Supply the Apache-2.0 license text.")
    config = json.loads((snapshot / "sentence_bert_config.json").read_text(encoding="utf-8"))
    if config.get("max_seq_length") != MINILM_SEQUENCE_LENGTH:
        raise ValueError("Unexpected cached MiniLM sequence length.")

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    encoder = AutoModel.from_pretrained(
        snapshot,
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True,
        attn_implementation="eager",
    ).float()
    if encoder.config.hidden_size != MINILM_DIMENSION:
        raise ValueError("Unexpected cached MiniLM hidden size.")
    axes = {name: {0: "batch", 1: "sequence"} for name in ONNX_INPUTS}
    axes["embeddings"] = {0: "batch"}
    input_ids = torch.arange(74, dtype=torch.int64).reshape(2, 37)
    with TemporaryDirectory(dir=output.parent) as temporary:
        bundle = Path(temporary) / "bundle"
        bundle.mkdir()
        model = bundle / "model.onnx"
        with torch.inference_mode():
            torch.onnx.export(
                MiniLM(encoder).eval(),
                (input_ids, torch.ones_like(input_ids), torch.zeros_like(input_ids)),
                model,
                input_names=list(ONNX_INPUTS),
                output_names=["embeddings"],
                dynamic_axes=axes,
                opset_version=17,
                dynamo=False,
                external_data=False,
            )
        exported = onnx.load(model, load_external_data=False)
        graph = exported.graph
        dimensions = graph.output[0].type.tensor_type.shape.dim
        if (
            len(dimensions) != 2
            or (
                dimensions[-1].HasField("dim_value")
                and dimensions[-1].dim_value != MINILM_DIMENSION
            )
            or any(item.data_location == onnx.TensorProto.EXTERNAL for item in graph.initializer)
        ):
            raise ValueError("Unexpected MiniLM ONNX shape or external data dependency.")
        # The legacy exporter may label the Reshape output with a symbolic column extent.
        # The final Reshape fixes this extent, and the image build exercises the actual output.
        dimensions[-1].dim_value = MINILM_DIMENSION
        onnx.save(exported, model)
        onnx.checker.check_model(model, full_check=True)
        copyfile(snapshot / "tokenizer.json", bundle / "tokenizer.json")
        copyfile(model_card, bundle / "MODEL_CARD.md")
        copyfile(license_file, bundle / "LICENSE")
        upstream_notice = snapshot / "NOTICE"
        notice = "MiniLM-L6-v2 exported to FP32 ONNX with mean pooling and normalization.\n"
        if upstream_notice.is_file():
            notice += "\n" + upstream_notice.read_text(encoding="utf-8")
        (bundle / "NOTICE").write_text(notice, encoding="utf-8")
        manifest = {
            "model": MINILM_MODEL,
            "revision": MINILM_REVISION,
            "encoder_config_sha256": ENCODER_CONFIG_SHA256,
            "sentence_config_sha256": SENTENCE_CONFIG_SHA256,
            "weights_sha256": MINILM_WEIGHTS_SHA256,
            "tokenizer_sha256": MINILM_TOKENIZER_SHA256,
            "onnx_sha256": sha256_file(model),
            "sequence_length": MINILM_SEQUENCE_LENGTH,
            "dimension": MINILM_DIMENSION,
            "opset": 17,
            "export_dependencies": {
                package: version(package)
                for package in ("torch", "transformers", "onnx", "numpy", "protobuf")
            },
        }
        (bundle / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        bundle.rename(output)
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--license", required=True, type=Path)
    args = parser.parse_args()
    export(args.snapshot, args.output, args.license)
