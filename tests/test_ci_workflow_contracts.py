from pathlib import Path

WORKFLOW_PATH = Path(".github/workflows/ci.yml")
IMAGE_TAG = '"$V2_IMAGE"'
CONTAINER_NAME = '"$V2_CONTAINER"'


def load_workflow_text() -> str:
    return WORKFLOW_PATH.read_text(encoding="utf-8")


def load_container_job_text() -> str:
    workflow = load_workflow_text()
    marker = "\n  container:\n"

    assert marker in workflow

    return workflow.split(marker, maxsplit=1)[1]


def test_quality_job_compiles_azure_infrastructure() -> None:
    workflow = load_workflow_text()
    foundation_bicep_command = "az bicep build --file infra/foundation.bicep --stdout > /dev/null"
    apps_bicep_command = "az bicep build --file infra/apps.bicep --stdout > /dev/null"

    assert foundation_bicep_command in workflow
    assert apps_bicep_command in workflow
    assert workflow.index(foundation_bicep_command) < workflow.index("python -m pytest")
    assert workflow.index(apps_bicep_command) < workflow.index("python -m pytest")


def test_container_job_waits_for_quality_gate() -> None:
    container_job = load_container_job_text()

    assert "needs: quality" in container_job
    assert "runs-on: ubuntu-latest" in container_job
    assert "timeout-minutes: 25" in container_job


def test_container_job_builds_and_verifies_non_root_image() -> None:
    container_job = load_container_job_text()

    assert f"docker build --tag {IMAGE_TAG} ." in container_job
    assert f"docker image inspect {IMAGE_TAG}" in container_job
    assert ')" = "maintenance"' in container_job


def test_container_job_starts_without_hosted_model_credentials() -> None:
    container_job = load_container_job_text()

    assert f"--name {CONTAINER_NAME}" in container_job
    assert "--publish 127.0.0.1:18000:8000" in container_job
    assert "--env-file" not in container_job
    assert "AZURE_OPENAI_API_KEY" not in container_job


def test_container_job_requires_successful_health_response() -> None:
    container_job = load_container_job_text()

    assert "curl --fail --silent" in container_job
    assert "http://127.0.0.1:18000/health" in container_job
    assert "API did not become healthy within 300 seconds." in container_job


def test_container_job_always_logs_and_removes_container() -> None:
    container_job = load_container_job_text()

    assert container_job.count("if: always()") == 2
    assert f"docker logs {CONTAINER_NAME} || true" in container_job
    assert f"docker rm --force {CONTAINER_NAME} || true" in container_job


def test_postgres_job_migrates_an_isolated_database_before_opt_in_tests() -> None:
    postgres_job = (
        load_workflow_text().split("\n  postgres:\n", 1)[1].split("\n  container:\n", 1)[0]
    )
    assert "pgvector/pgvector:" in postgres_job
    assert "POSTGRES_DB: maintenance_copilot_v2_test" in postgres_job
    assert "POSTGRES_USER: maintenance_v2_test" in postgres_job
    assert "127.0.0.1:15432:5432" in postgres_job
    assert 'RUN_POSTGRES_TESTS: "1"' in postgres_job
    assert postgres_job.index("alembic upgrade head") < postgres_job.index(
        "pytest -q tests/test_pgvector_store.py"
    )
