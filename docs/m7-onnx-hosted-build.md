# M7.1D ONNX export and hosted API build

The local application still selects SentenceTransformer by default. The separate hosted API image
sets `EMBEDDING_BACKEND=onnx`, `EMBEDDING_ONNX_DIRECTORY=/opt/minilm` and uses PostgreSQL checkpoints.
The ONNX provider supports the pinned `sentence-transformers/all-MiniLM-L6-v2` snapshot only. It
opens the bundle on first embedding use and validates the manifest, model and tokenizer. The image
also runs a real embedding at build time with networking disabled and a non-root user.

## Export the existing snapshot

Use CPython 3.11 on Linux AMD64 in a disposable environment. The verified clean export used
`python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1`.
Supply the existing upstream
snapshot `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` as a read-only path. Supply an Apache-2.0 license
file such as Debian's `/usr/share/common-licenses/Apache-2.0`. Stage the official PyTorch CPU wheel
and PyPI wheels in a new directory outside the repository. The platform-specific
`requirements-onnx-export-linux-amd64.lock` pins all 41 wheels and their SHA-256 hashes, including
transitive dependencies. `requirements-onnx-export.txt` lists resolver inputs.

```sh
python -m pip --isolated download --only-binary=:all: --no-deps \
  --index-url https://download.pytorch.org/whl/cpu --dest /approved-wheels 'torch==2.11.0+cpu'
python -m pip --isolated download --only-binary=:all: --require-hashes \
  --index-url https://pypi.org/simple --find-links /approved-wheels --dest /approved-wheels \
  -r requirements-onnx-export-linux-amd64.lock
```

Disable network access for the following commands. The hash-checked install also verifies
the staged CPU wheel. Create the output parent outside the repository before starting.
The output directory must be new.

```sh
python -m venv /tmp/minilm-export
/tmp/minilm-export/bin/python -m pip --isolated install --no-index --force-reinstall \
  --find-links /approved-wheels --require-hashes --only-binary=:all: \
  -r requirements-onnx-export-linux-amd64.lock
/tmp/minilm-export/bin/python -m pip check
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 /tmp/minilm-export/bin/python -m scripts.export_minilm \
  --snapshot /approved-cache/minilm-snapshot --output /approved-artifacts/minilm \
  --license /usr/share/common-licenses/Apache-2.0
```

The exporter checks the source weight, tokenizer, encoder `config.json`, and
SentenceTransformer `sentence_bert_config.json` SHA-256 digests before loading the model.
It records all four fingerprints in the manifest, verifies the original
sequence length and ONNX graph, and writes a single FP32 opset 17 model with dynamic batch and
sequence axes. It includes attention-mask-aware mean pooling and L2 normalization. The generated
bundle contains `model.onnx`, `tokenizer.json`, `manifest.json`, `LICENSE`, `NOTICE`, and the
upstream `MODEL_CARD.md`. Keep this bundle together in an approved, access-controlled artifact
location outside Git. Hand off the manifest and reviewed ONNX digest over a trusted channel.
The manifest checks integrity within a trusted bundle. It does not authenticate a third-party
bundle. Re-export and review parity if the bundle or any export dependency changes.

## Build the API image

From one reviewed checkout, pass the previously exported bundle explicitly. The box running
BuildKit needs the bundle directory and access to the pinned base and PyPI wheels or their approved
cached copies. It needs no Hugging Face cache, Python model weights, database or provider keys.

```powershell
docker buildx build --platform linux/amd64 --load --file Dockerfile.hosted `
  --build-context minilm=C:\approved-artifacts\minilm `
  --tag maintenance-copilot-v2:hosted-onnx .
```

The build uses the pinned base digest, hash-locked Linux AMD64 wheels, and an allowlist for the
application, migrations and bundled engineering documents. The direct requirements are in
`requirements-hosted.txt`. Review and regenerate the Linux/AMD64 lock using a clean matching
Python container and pip's `--dry-run --ignore-installed --only-binary=:all: --report` before a
dependency update. Do not pass credentials or an environment-file build context.

The M7.1D local image measured 936 MB in the Docker Desktop **DISK USAGE** column and 252 MB
in **CONTENT SIZE**. Engine inspection returned 251,586,488 bytes, which matches the rounded
content size. The columns measure different representations of the same image.
The M7.1D.1 rebuild reported the same rounded values and 251,586,711 bytes of content.
To reproduce the distinction, run `docker image ls --tree <tag>` and
`docker image inspect <tag> --format '{{.Size}}'`.
Two offline exports produced a 90,370,757-byte ONNX model with
SHA-256 `6cdefcee02f341bb469b6d32bf2344814b02c4691db9a0e9438b910528ef798e`.

Start the ordinary Uvicorn command with a separately provisioned PostgreSQL database and existing
runtime authentication configuration. The PostgreSQL schema and checkpoint schema must already
be ready. A normal start does not run migrations, seed data, or index documents. The existing
`/health` and `/ready` checks retain their roles. Build again from one revision if the image's
migration version differs from the database's approved revision.

## Rollback and release checks

Switch back to the reviewed prior app image and its matching database revision, or select the
existing SentenceTransformer provider in a local image that contains its dependencies. The
provider change introduces no migration or vector rewrite. Compare exact citation identities
and rankings on representative existing vectors before any hosted use. Retain the original
vectors while validating. Validate readiness, durable approval recovery and constrained memory
on the final image before considering hosting. Local timing cannot establish Render performance.

### Exact-text compatibility

M7.1D.1 reproduced the exact-cutoff difference in fresh pgvector. The query and stored chunk
matched after the existing query whitespace normalization. PyTorch produced zero squared L2
distance, while ONNX produced `7.656287171094178e-13` against the same PyTorch index.
The score conversion `1 / (1 + squared L2)` yielded `1.0` and `0.9999999999992344`.
Computing the distance independently from the two vectors reproduced the pgvector result.

For the pinned ONNX provider, passing the asset filter and matching the full normalized text
permits equivalence within `1e-12` squared L2, or `1e-6` L2. The exception operates only when
the raw score would fail and can bridge at most approximately `1e-12` of relevance around 1.
This also covers the tiny interval below 1 to keep eligibility monotonic as the cutoff rises.
Raw scores, sort order, response rounding, the legacy provider and filtering for different text
are preserved. No citation, grounding or evidence-source checks were changed.
