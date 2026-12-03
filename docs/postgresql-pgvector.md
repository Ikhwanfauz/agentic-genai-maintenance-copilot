# PostgreSQL and pgvector

## Overview

The current integration replaces SQLite application storage with PostgreSQL and
Chroma document retrieval with pgvector.

PostgreSQL stores assets, maintenance records, sensor readings, work orders,
approvals, agent observability, document chunks, metadata, and embeddings.

LangGraph checkpoints remain in a separate SQLite database. PostgreSQL migration
does not migrate or replace the checkpoint store.

Implementation checkpoint: `4974d98`.

## Storage architecture

| Data | Current storage |
|---|---|
| Assets and maintenance history | PostgreSQL |
| Sensor readings | PostgreSQL |
| Work orders and human decisions | PostgreSQL |
| Agent runs, steps, and tool calls | PostgreSQL |
| Engineering documents and embeddings | PostgreSQL with pgvector |
| LangGraph checkpoints | SQLite |
| Embedding model cache | Local filesystem or Docker runtime volume |
| Telegram alert state | n8n Data Table |

The application uses SQLAlchemy and Psycopg to communicate with PostgreSQL.
`SQLVectorStore` provides document indexing and retrieval.

PostgreSQL performs vector-distance queries through pgvector. Isolated SQLite
tests and deterministic evaluation use JSON vector storage and Python distance
calculation through the same storage interface.

## Versions verified locally

| Component | Version |
|---|---|
| PostgreSQL image family | PostgreSQL 17 |
| pgvector extension | 0.8.7 |
| Docker image | `pgvector/pgvector:0.8.7-pg17-trixie` |
| Python pgvector package | 0.5.1 |
| Psycopg and binary package | 3.3.9 |
| Alembic | 1.19.2 |

The image tag pins the pgvector release and PostgreSQL major version; it does not
pin an immutable image digest.

## Database schema

Application tables:

- `assets`
- `maintenance_records`
- `sensor_readings`
- `work_orders`
- `approvals`
- `agent_runs`
- `agent_steps`
- `tool_calls`

RAG tables:

- `rag_collections`
- `rag_chunks`

Alembic tracks the active schema in `alembic_version`.

`rag_collections` records the collection name, embedding dimension, and embedding
model identifier. `rag_chunks` stores the chunk ID, content, metadata, dimension,
and embedding.

A composite foreign key connects each chunk to its collection and dimension.
PostgreSQL also checks that the stored vector dimension matches the declared
chunk dimension.

Migration revisions:

| Revision | Purpose |
|---|---|
| `0e66bfb68f1d` | Industrial application schema |
| `6f4506da2226` | Engineering-document vector storage |

## V2 local bootstrap and restart

Use a dedicated PowerShell session from the V2 worktree. Build, startup,
database writes, and teardown require owner approval. Use only synthetic data.
Store the dev-only alphanumeric password as `V2_DEV_POSTGRES_PASSWORD` in the
ignored `.env.v2-dev`. Pass the file explicitly to Compose for interpolation.
Remove any inherited password variable in the dedicated shell because even an
empty variable overrides the file value. Embedding offline flags and the
container DB URL come from Compose.

| Project | Database / role | Network and volumes | Published loopback ports |
|---|---|---|---|
| `maintenance-copilot-v2-dev` | `maintenance_copilot_v2_dev` / `maintenance_v2_dev` | `maintenance-copilot-v2-dev_default`, `maintenance-copilot-v2-dev_pgdata`, `maintenance-copilot-v2-dev_runtime` | API `18000`, dashboard `18501` |
| `maintenance-copilot-v2-test` | `maintenance_copilot_v2_test` / `maintenance_v2_test` | `maintenance-copilot-v2-test_default`, `maintenance-copilot-v2-test_pgdata` | PostgreSQL `15432` |

The dev API uses `postgres:5432` over the project network. The dashboard uses
`http://api:8000` internally. The dev image is `maintenance-copilot-v2:dev`. Verify
resource names and free ports before starting. Use `config --quiet`, `config --services`,
`config --volumes`, and `config --images` to check configuration without printing
credentials. Use the same explicit env-file, Compose file, and project options for
dev commands elsewhere in the documentation. Keep the original project, its volumes,
and any restored backup isolated.

Set the dev Compose arguments and validate configuration:

```powershell
Remove-Item Env:V2_DEV_POSTGRES_PASSWORD -ErrorAction SilentlyContinue
$devCompose = @('--env-file', '.env.v2-dev', '-f', 'compose.yaml', '-p', 'maintenance-copilot-v2-dev')
docker --context desktop-linux compose @devCompose config --quiet
```

For a fresh dev database, build the image if needed and start PostgreSQL first.
The build can download its base image and package dependencies. The startup
command requires the PostgreSQL image to already be local.

```powershell
docker --context desktop-linux build --progress=plain --tag maintenance-copilot-v2:dev --file Dockerfile .
docker --context desktop-linux compose @devCompose up -d --wait --wait-timeout 30 --pull never --no-build --no-deps postgres
docker --context desktop-linux compose @devCompose exec -T postgres psql -X -qAtw -v ON_ERROR_STOP=1 -U maintenance_v2_dev -d maintenance_copilot_v2_dev -c "BEGIN READ ONLY; SELECT current_database(), current_user, current_setting('transaction_read_only'); ROLLBACK;"
```

Check the database and role against the table above and confirm read-only mode is
`on`. After verifying the target, use explicit bootstrap only when indexing is
authorized and the approved embedding model is already cached in the V2 runtime
volume:

```powershell
docker --context desktop-linux compose @devCompose run --rm --no-deps --pull never api bootstrap
```

Bootstrap runs Alembic, synthetic seeding, and RAG indexing in order. These are
separate operations. If indexing is deferred, explicitly prepare the database
with the first two commands and validate indexing separately with deterministic
fixtures. The dashboard can start after database preparation, but investigations
that need RAG require a compatible index.

```powershell
docker --context desktop-linux compose @devCompose run --rm --no-deps --pull never api python -m alembic upgrade head
docker --context desktop-linux compose @devCompose run --rm --no-deps --pull never api python -m app.db.seed
```

Start the API and dashboard from the verified local image after PostgreSQL is
healthy and the schema is ready. Restart only the application services:

```powershell
docker --context desktop-linux compose @devCompose up -d --no-deps --no-build --pull never --wait --wait-timeout 90 api dashboard
docker --context desktop-linux compose @devCompose restart --no-deps --timeout 20 api dashboard
```

`/health` is process liveness. `/ready` checks PostgreSQL connectivity, required
tables, the vector extension, the migration revision, and checkpoint path permissions.
RAG collection contents and model access are checked separately.

On rollback, stop only the named V2 services and retain their volumes. Use the
previous compatible image and configuration. If a future migration is incompatible
with that image, review recovery against a V2-only snapshot before any database
operation. Do not reset volumes to recover from a bootstrap error.

## SQLite data migration

`migrate_sqlite_to_postgres.py` transfers the original application records from
`data/maintenance_copilot.db` to the PostgreSQL URL configured in `.env`.

The script:

1. Opens the SQLite source in read-only mode.
2. Checks that the source contains the expected application tables.
3. Refuses to overwrite non-empty destination application tables.
4. Copies records in dependency order while preserving IDs.
5. Restores asset parent relationships.
6. Treats naive source timestamps as UTC and normalizes timestamps to UTC.
7. Compares every copied row before committing.
8. Advances PostgreSQL-generated ID sequences beyond imported IDs.

The UTC interpretation follows the application's UTC timestamp and seed
conventions. It is not a general timezone-conversion rule for arbitrary SQLite
databases.

The verified migration copied:

| Table | Records |
|---|---:|
| `assets` | 4 |
| `maintenance_records` | 7 |
| `sensor_readings` | 2,520 |
| `work_orders` | 2 |
| `approvals` | 2 |
| `agent_runs` | 2 |
| `agent_steps` | 12 |
| `tool_calls` | 2 |
| **Total** | **2,551** |

These counts describe the migration checkpoint. Later investigations and human
decisions add application records.

### Reproducing migration

This is a historical import path for the original application schema. V2 local
bootstrap uses fresh synthetic fixtures. Keep the original SQLite source and
backups outside M1 operations.

## Engineering-document indexing

The corpus contains three synthetic engineering documents, split into nine stable
section-level chunks.

The embedding model remains:

```text
sentence-transformers/all-MiniLM-L6-v2
```

Production embeddings contain 384 normalized dimensions.

Indexing stores the original chunk IDs, content, and metadata:

- Document ID
- Title
- Section
- Source path
- Applicable assets

The current process rebuilds embeddings from the source documents. It does not
copy an existing Chroma index or claim bit-for-bit embedding equality with a
previous index.

Index locally:

```bat
python -m app.rag.indexer
```

Expected output includes:

```text
Collection: engineering_docs
Source documents: 3
Indexed chunks: 9
Embedding dimension: 384
Stored chunks: 9
```

Indexing replaces only the named collection in one transaction. Repeated indexing
does not duplicate chunks, and chunks removed from the source corpus are removed
from that collection.

## Retrieval behavior

The search tool:

1. Checks that the collection contains documents.
2. Embeds the query.
3. Retrieves a bounded candidate set using vector distance.
4. Applies the existing asset-applicability filter.
5. Applies minimum relevance filtering.
6. Returns up to the requested number of results with citations.

PostgreSQL's L2 distance is squared before returning it through the application
interface. The SQLite path calculates squared L2 directly.

The relevance calculation is:

```text
relevance_score = 1 / (1 + max(distance, 0))
```

This score is a retrieval heuristic, not a probability that a diagnosis is correct.

Retrieval uses exact distance ordering. No HNSW or IVFFlat index is configured for
the nine-chunk demo corpus. Large-corpus performance has not been benchmarked.

Asset filtering occurs after candidate retrieval. A restrictive filter can return
fewer than `top_k` results even when additional applicable chunks exist outside
the candidate set.

The collection stores an embedding model identifier, but search currently checks
vector dimension rather than enforcing model identity. Use the same model for
indexing and querying; reindex when changing it.

## Automated verification

The verified local suite completed with:

```text
536 passed
```

This included five integration tests against real PostgreSQL and pgvector:

- Retrieval ordering, metadata, content, and squared distance.
- Repeated indexing and removal of obsolete chunks.
- Transaction rollback after a database insert failure.
- Rejection of incorrect query dimensions.
- Missing and cleared collection behavior.

The integration tests create and clean up uniquely named collections in the
disposable V2 test database. Store the test-only alphanumeric password as
`V2_TEST_POSTGRES_PASSWORD` in the ignored `.env.v2-test`. Use the exact test
Compose options below. After owner approval, start the database from the local
image and verify its network, volume, port, and server-side identity before any
migration or test writes.

```powershell
Remove-Item Env:V2_TEST_POSTGRES_PASSWORD -ErrorAction SilentlyContinue
$testCompose = @('--env-file', '.env.v2-test', '-f', 'compose.postgres.yaml', '-p', 'maintenance-copilot-v2-test')
docker --context desktop-linux compose @testCompose config --quiet
docker --context desktop-linux compose @testCompose up -d --wait --wait-timeout 30 --pull never --no-build --no-deps postgres
docker --context desktop-linux compose @testCompose exec -T postgres psql -X -qAtw -v ON_ERROR_STOP=1 -U maintenance_v2_test -d maintenance_copilot_v2_test -c "BEGIN READ ONLY; SELECT current_database(), current_user, current_setting('transaction_read_only'); ROLLBACK;"
```

Confirm `maintenance_copilot_v2_test`, `maintenance_v2_test` and read-only
mode `on`. Compose does not export env-file values to host Python. Load the
test-only value without displaying it, verify the host TCP connection to
`127.0.0.1:15432` returns the same database and role, and obtain approval for the
migration and opt-in tests before running the last block.

```powershell
$assignment = @(Get-Content -LiteralPath .env.v2-test | Where-Object { $_ -cmatch '^V2_TEST_POSTGRES_PASSWORD=[A-Za-z0-9]+$' })
if ($assignment.Count -ne 1) { throw 'Expected one V2 test password assignment.' }
$testPassword = ($assignment[0] -split '=', 2)[1]
$env:V2_POSTGRES_TEST_URL = "postgresql+psycopg://maintenance_v2_test:$testPassword@127.0.0.1:15432/maintenance_copilot_v2_test"
Remove-Variable assignment, testPassword
```

```powershell
$env:DATABASE_URL = $env:V2_POSTGRES_TEST_URL
python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'V2 test migration failed.' }
$env:RUN_POSTGRES_TESTS = "1"
python -m pytest -q -p no:cacheprovider tests/test_pgvector_store.py
```

Close the dedicated shell when finished. Authorized teardown uses
`docker --context desktop-linux compose @testCompose down` and retains the test
volume. With the flag unset, the default regression skips the five PostgreSQL
tests. CI defines a separate pgvector job with a runner-local test database and
no production secrets.

Additional checks:

```bat
python -m ruff format --check .
python -m ruff check .
python -m pip check
python -m alembic check
```

Alembic 1.19.2 is used with named CHECK-constraint comparison explicitly enabled.
Version 1.19.1 produced false enum-constraint removal reports during migration
verification.

## Manual validation

The following were verified with the local Docker stack:

- All three services became healthy.
- Latest-temperature and last-service endpoints returned HTTP 200.
- P-101 retained temperature reading ID `837` with value `77.124 degC`.
- P-101 retained latest maintenance record ID `3`.
- Real pgvector retrieval returned engineering excerpts and citations.
- A live Azure OpenAI investigation collected all four evidence categories.
- The dashboard displayed a diagnosis with 13 evidence references.
- A human approval persisted in PostgreSQL.
- Telegram and MCP continued retrieving maintenance history through the Docker API.

These checks establish the demonstrated integration behavior. They are not
large-scale load tests or proof of diagnosis accuracy on real machinery.

## Existing database behavior

Routine startup leaves database contents alone. An explicit seed rerun preserves
existing work orders and approvals. It stops for review if the populated database
is missing the minimum reference fixture rows. Do not delete valid records or
reset the PostgreSQL volume in response.

## Deployment scope and known limits

- PostgreSQL and pgvector were verified locally and through Docker.
- Azure templates now accept the database URL through a secret parameter.
- This upgraded stack has not been redeployed with an Azure-accessible PostgreSQL
  service.
- LangGraph checkpoints remain SQLite. Local Compose persists them in a volume;
  the Azure template keeps them replica-local.
- The proposed-work-order panel can retain a stale pending status after approval.
  The decision panel and PostgreSQL records showed the approved state.
- An old dashboard banner still refers to approval controls as a future feature.
- Concurrent first-time indexing of the same new collection has not been verified.
- Synthetic sensor data and documents are demonstration inputs.

Human approval changes application records only. It does not perform physical
maintenance or control machinery.
