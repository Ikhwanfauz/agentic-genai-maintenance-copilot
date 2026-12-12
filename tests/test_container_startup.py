import subprocess
import sys

import pytest

from app import container_startup


def test_initialization_commands_are_ordered() -> None:
    assert container_startup.build_initialization_commands() == (
        (
            sys.executable,
            "-m",
            "alembic",
            "upgrade",
            "head",
        ),
        (
            sys.executable,
            "-m",
            "app.db.seed",
        ),
        (
            sys.executable,
            "-m",
            "app.rag.indexer",
        ),
    )


def test_initialization_runs_every_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed_commands: list[tuple[tuple[str, ...], bool]] = []

    def record_command(
        command: tuple[str, ...],
        *,
        check: bool,
    ) -> subprocess.CompletedProcess[str]:
        observed_commands.append(
            (
                command,
                check,
            )
        )
        return subprocess.CompletedProcess(
            command,
            0,
        )

    monkeypatch.setattr(
        container_startup.subprocess,
        "run",
        record_command,
    )

    container_startup.initialize_application_data()

    assert observed_commands == [
        (
            command,
            True,
        )
        for command in (container_startup.build_initialization_commands())
    ]


@pytest.mark.parametrize("legacy_flag", [None, "1", "true", "YES", "0", "false", "No", "tru"])
def test_main_executes_application_without_initialization(
    monkeypatch: pytest.MonkeyPatch,
    legacy_flag: str | None,
) -> None:
    initialized: list[bool] = []
    executed: list[tuple[str, list[str]]] = []
    command = [
        "python",
        "-m",
        "uvicorn",
    ]

    if legacy_flag is None:
        monkeypatch.delenv("INITIALIZE_APPLICATION_DATA", raising=False)
    else:
        monkeypatch.setenv("INITIALIZE_APPLICATION_DATA", legacy_flag)
    monkeypatch.setattr(
        container_startup,
        "initialize_application_data",
        lambda: initialized.append(True),
    )
    monkeypatch.setattr(
        container_startup.os,
        "execvp",
        lambda executable, arguments: executed.append(
            (
                executable,
                arguments,
            )
        ),
    )

    container_startup.main(command)

    assert initialized == []
    assert executed == [
        (
            "python",
            command,
        )
    ]


def test_main_bootstraps_only_on_explicit_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(
        container_startup,
        "initialize_application_data",
        lambda: events.append("initialize"),
    )
    monkeypatch.setattr(
        container_startup.os,
        "execvp",
        lambda executable, arguments: events.append(f"execute:{executable}:{arguments[1]}"),
    )

    container_startup.main(["bootstrap"])

    assert events == ["initialize"]


def test_main_requires_application_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["container_startup"],
    )

    with pytest.raises(
        SystemExit,
        match="application command is required",
    ):
        container_startup.main()
