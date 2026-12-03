import os
import subprocess
import sys
from collections.abc import Sequence


def build_initialization_commands() -> tuple[
    tuple[str, ...],
    ...,
]:
    return (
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


def initialize_application_data() -> None:
    for command in build_initialization_commands():
        subprocess.run(
            command,
            check=True,
        )


def main(
    arguments: Sequence[str] | None = None,
) -> None:
    command = list(sys.argv[1:] if arguments is None else arguments)

    if not command:
        raise SystemExit("A container application command is required.")

    if command == ["bootstrap"]:
        initialize_application_data()
        return

    os.execvp(
        command[0],
        command,
    )


if __name__ == "__main__":
    main()
