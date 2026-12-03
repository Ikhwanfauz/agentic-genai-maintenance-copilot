from pathlib import Path

COMPOSE_PATH = Path("compose.yaml")
POSTGRES_COMPOSE_PATH = Path("compose.postgres.yaml")


def load_compose_content() -> str:
    return COMPOSE_PATH.read_text(encoding="utf-8")


def split_service_content() -> tuple[str, str]:
    content = load_compose_content()
    api_content, dashboard_content = content.split(
        "  dashboard:",
        maxsplit=1,
    )

    return api_content, dashboard_content


def test_compose_declares_api_dashboard_and_volume() -> None:
    content = load_compose_content()

    assert "  api:" in content
    assert "  dashboard:" in content
    assert "  runtime:" in content
    assert "runtime:/app/runtime" in content


def test_compose_requires_explicit_bootstrap_and_limits_api_environment() -> None:
    api_content, dashboard_content = split_service_content()

    assert "INITIALIZE_APPLICATION_DATA" not in api_content
    assert "INITIALIZE_APPLICATION_DATA" not in dashboard_content
    assert "path: .env.v2-dev" in api_content
    assert "env_file:" not in dashboard_content
    assert "http://127.0.0.1:8000/ready" in api_content
    assert 'HF_HUB_OFFLINE: "1"' in api_content
    assert 'TRANSFORMERS_OFFLINE: "1"' in api_content


def test_compose_uses_distinct_v2_projects_and_loopback_ports() -> None:
    dev = load_compose_content()
    test = POSTGRES_COMPOSE_PATH.read_text(encoding="utf-8")

    assert dev.startswith("name: maintenance-copilot-v2-dev\n")
    assert test.startswith("name: maintenance-copilot-v2-test\n")
    assert "image: maintenance-copilot-v2:dev" in dev
    assert '"127.0.0.1:18000:8000"' in dev
    assert '"127.0.0.1:18501:8501"' in dev
    assert ":5432:5432" not in dev
    assert '"127.0.0.1:15432:5432"' in test
    for content, suffix in ((dev, "dev"), (test, "test")):
        assert f"POSTGRES_DB: maintenance_copilot_v2_{suffix}" in content
        assert f"POSTGRES_USER: maintenance_v2_{suffix}" in content
        assert "pgdata:/var/lib/postgresql/data" in content
        assert "external:" not in content


def test_dashboard_uses_internal_healthy_api() -> None:
    _, dashboard_content = split_service_content()

    assert "MAINTENANCE_API_BASE_URL: http://api:8000" in dashboard_content
    assert "condition: service_healthy" in (dashboard_content)
    assert "http://127.0.0.1:8501/_stcore/health" in dashboard_content


def test_compose_applies_container_security_boundary() -> None:
    content = load_compose_content()

    assert content.count("no-new-privileges:true") == 2
    assert content.count("cap_drop:") == 2
    assert content.count("restart: unless-stopped") == 3
