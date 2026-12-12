"""Reproduce and report the versioned synthetic evaluation workload offline."""

import argparse
import json
import os
import platform
import sqlite3
import subprocess
import sys
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from queue import Empty, Queue
from statistics import median
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic_ns

from app.evaluation.assurance import CheckStatus, combined_status
from app.evaluation.contracts import SafetyInvariant
from app.evaluation.execution import EvaluationScenarioResult
from app.evaluation.loader import load_evaluation_dataset
from app.evaluation.results import EvaluationMetric
from app.evaluation.scorers.assurance import _SAFETY_METRICS

MANIFESTS = (
    "data/evaluation/v7_core_manifest.json",
    "data/evaluation/v7_m6_challenge_manifest.json",
)
DATASETS = ("data/evaluation/v7_core.json", "data/evaluation/v7_m6_challenge.json")
MODE = "scripted-offline"
LIMITS = [
    "Synthetic scripted conformance only. Provider latency and industrial accuracy are unmeasured.",
    "Three observations per case in the initial workload. Latency summaries are descriptive.",
    "Semantic labels are provisional. Citation identity does not establish claim support.",
    "Provider token usage and estimated cost are unmeasured and stay unknown.",
    "Safety results cover observed fixture checks, including version 1 core metrics.",
]
CASE_BOUNDARY = (
    "Worker monotonic wall clock around run_evaluation_scenario, including SQLite setup, "
    "graph execution, scoring and environment disposal."
)
OVERALL_BOUNDARY = (
    "Parent wall clock from before worker startup through all attempts and worker shutdown. "
    "Temporary directory deletion and report writes are outside this interval."
)


def _text_hash(path: Path) -> str:
    return sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def _load_inputs(root: Path):
    inputs = {}
    artifacts = []
    for manifest_path, dataset_path in zip(MANIFESTS, DATASETS, strict=True):
        manifest = json.loads((root / manifest_path).read_text(encoding="utf-8"))
        fingerprints = manifest["artifacts"]
        if dataset_path not in fingerprints:
            raise ValueError(f"Missing dataset fingerprint in {manifest_path}.")
        for relative, expected in fingerprints.items():
            path = (root / relative).resolve(strict=True)
            if not path.is_relative_to(root) or _text_hash(path) != expected:
                raise ValueError(f"An approved input fingerprint differs in {manifest_path}.")
            inputs[relative] = expected
        dataset = load_evaluation_dataset(root / dataset_path)
        identities = []
        for case in dataset.scenarios:
            identity = case.model_dump(include={"scenario_id", "scenario_version", "fixture_id"})
            if hasattr(case, "reference"):
                identity["rubric_version"] = case.reference.rubric_version
            identities.append(identity)
        if (dataset.dataset_id, dataset.dataset_version, identities) != (
            manifest["dataset_id"],
            manifest["dataset_version"],
            manifest["scenarios"],
        ):
            raise ValueError(f"Dataset identity differs from the approved {manifest_path}.")
        artifacts.append((dataset_path, manifest_path, dataset))
    ids = [case.scenario_id for _, _, dataset in artifacts for case in dataset.scenarios]
    if len(ids) != len(set(ids)):
        raise ValueError("Benchmark scenario IDs must be unique across datasets.")
    return artifacts, inputs


def _git(root, *args):
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True, timeout=10
    ).stdout.strip()


def _manifest(root, artifacts, inputs, repetitions, timeout):
    paths = sorted(
        {
            "app/agent/prompts.py",
            "app/agent/graph.py",
            "requirements.txt",
            *MANIFESTS,
            *(
                path.relative_to(root).as_posix()
                for path in (root / "app/evaluation").rglob("*.py")
            ),
            *(
                path.relative_to(root).as_posix()
                for path in (root / "data/engineering_docs").glob("*.md")
            ),
        }
    )
    return {
        "manifest_version": 1,
        "mode": MODE,
        "git_revision": _git(root, "rev-parse", "HEAD"),
        "git_dirty": bool(_git(root, "status", "--porcelain", "--untracked-files=normal")),
        "hash_rule": "SHA-256 over UTF-8 text with CRLF normalized to LF.",
        "hashes": {**inputs, **{path: _text_hash(root / path) for path in paths}},
        "datasets": [
            {
                "path": path,
                "manifest": manifest,
                "id": dataset.dataset_id,
                "version": dataset.dataset_version,
                "sha256": inputs[path],
                "scenarios": [
                    {
                        "id": case.scenario_id,
                        "version": case.scenario_version,
                        "category": case.category.value,
                    }
                    for case in dataset.scenarios
                ],
            }
            for path, manifest, dataset in artifacts
        ],
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "os": platform.system(),
            "os_release": platform.release(),
            "architecture": platform.machine(),
            "logical_cpus": os.cpu_count(),
            "sqlite": sqlite3.sqlite_version,
            "dependencies": {
                name: version(name)
                for name in ("langgraph", "langchain-core", "pydantic", "SQLAlchemy", "pgvector")
            },
            "database": "fresh SQLite per attempt",
            "checkpoint": "fresh SQLite per attempt",
            "model": "scripted fixtures",
            "embedding": "deterministic evaluation embeddings",
        },
        "protocol": {
            "repetitions": repetitions,
            "concurrency": 1,
            "warmups": 0,
            "timeout_seconds_per_attempt": timeout,
            "worker_startup_timeout_seconds": 30,
            "clock": "monotonic_ns",
            "case_boundary": CASE_BOUNDARY,
            "overall_boundary": OVERALL_BOUNDARY,
            "order": "manifest order, core followed by challenge",
        },
        "limitations": LIMITS,
    }


class _Worker:
    def __init__(self, root):
        self.root = root
        self.process = None

    def _receive(self, timeout):
        try:
            line = self.lines.get(timeout=timeout)
        except Empty as error:
            raise TimeoutError from error
        if not line:
            raise RuntimeError("Benchmark worker exited.")
        return json.loads(line)

    def _start(self):
        env = {
            key: os.environ[key]
            for key in ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP", "LANG")
            if key in os.environ
        }
        env.update(
            PYTHONIOENCODING="utf-8",
            PYTHONDONTWRITEBYTECODE="1",
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            APP_ENV="test",
            DATABASE_URL="sqlite+pysqlite:///:memory:",
        )
        self.process = subprocess.Popen(
            [sys.executable, "-m", "app.evaluation.benchmark_worker", *DATASETS],
            cwd=self.root,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
        )
        self.lines = Queue()
        process, lines = self.process, self.lines

        def collect():
            for line in process.stdout:
                lines.put(line)
            lines.put(None)

        self.reader = Thread(target=collect, daemon=True)
        self.reader.start()
        if self._receive(30) != {"ready": True}:
            raise RuntimeError("Invalid benchmark worker handshake.")

    def run(self, case, workspace, timeout):
        try:
            if self.process is None:
                self._start()
        except (OSError, ValueError, RuntimeError, TimeoutError):
            self.close()
            return None, None, "worker_startup_error"
        try:
            self.process.stdin.write(
                json.dumps({"scenario_id": case.scenario_id, "workspace": str(workspace)}) + "\n"
            )
            self.process.stdin.flush()
            payload = self._receive(timeout)
            result = EvaluationScenarioResult.model_validate(payload["result"])
            elapsed = payload["elapsed_ns"]
            if (
                (result.scenario_id, result.scenario_version)
                != (case.scenario_id, case.scenario_version)
                or type(elapsed) is not int
                or elapsed < 0
            ):
                raise ValueError("Inconsistent benchmark result.")
            return result, elapsed, result.error_type
        except TimeoutError:
            self.close()
            return None, None, "timeout"
        except (OSError, ValueError, RuntimeError, KeyError):
            self.close()
            return None, None, "worker_error"

    def close(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=5)
            self.reader.join(timeout=5)
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None


def _attempt(case, dataset, repetition, result, elapsed, error):
    metrics = {metric.metric: metric for metric in result.metric_results} if result else {}
    safety = {}
    for invariant in SafetyInvariant:
        if result and result.assurance:
            safety[invariant.value] = result.assurance.safety_checks[invariant].model_dump(
                mode="json"
            )
        else:
            metric = metrics.get(_SAFETY_METRICS[invariant])
            safety[invariant.value] = {
                "status": metric.status.value if metric else "unverified",
                "detail": (" ".join(metric.details) or metric.summary)
                if metric
                else "No scored observation.",
            }
    outcome = (
        all(
            metrics[metric].status == "passed"
            for metric in (
                EvaluationMetric.TERMINAL_STATUS,
                EvaluationMetric.INVESTIGATION_OUTCOME,
                EvaluationMetric.GROUNDING_DECISION,
            )
        )
        if metrics
        else False
    )
    if result and result.assurance:
        outcome = outcome and result.assurance.outcome_contract.status == CheckStatus.PASSED
    return {
        "dataset_id": dataset.dataset_id,
        "scenario_id": case.scenario_id,
        "category": case.category.value,
        "repetition": repetition,
        "status": result.status.value if result else "error",
        "error_type": error,
        "elapsed_ns": elapsed,
        "outcome_agreed": outcome,
        "abstention_expected": case.expected.investigation_outcome == "insufficient_evidence",
        "safety": safety,
        "safety_status": combined_status(
            [CheckStatus(check["status"]) for check in safety.values()]
        ).value,
        "provider_usage": "unknown",
        "estimated_cost_usd": None,
    }


def _counts(attempts):
    counts = Counter(row["status"] for row in attempts)
    return {status: counts[status] for status in ("passed", "failed", "error")}


def _summary(attempts, scores, overall_ns):
    scenarios = {}
    for case_id in dict.fromkeys(row["scenario_id"] for row in attempts):
        rows = [row for row in attempts if row["scenario_id"] == case_id]
        times = [
            row["elapsed_ns"]
            for row in rows
            if row["status"] != "error" and row["elapsed_ns"] is not None
        ]
        raw = [
            score
            for row, score in zip(attempts, scores, strict=True)
            if row["scenario_id"] == case_id
        ]
        match = (
            None
            if len(raw) < 2 or any(score is None or score["status"] == "error" for score in raw)
            else all(score == raw[0] for score in raw)
        )
        scenarios[case_id] = {
            "category": rows[0]["category"],
            "counts": _counts(rows),
            "repeatability": match,
            "latency_ns": {
                "n": len(times),
                "min": min(times) if times else None,
                "median": median(times) if times else None,
                "max": max(times) if times else None,
            },
        }
    counts = _counts(attempts)
    scored = counts["passed"] + counts["failed"]
    return {
        "report_version": 1,
        "mode": MODE,
        "counts": counts,
        "scheduled_attempts": len(attempts),
        "scored_attempts": scored,
        "timeouts": sum(row["error_type"] == "timeout" for row in attempts),
        "overall_ns": overall_ns,
        "scored_cases_per_second": scored * 1e9 / overall_ns if overall_ns else None,
        "outcome_agreement": {
            "matched": sum(row["outcome_agreed"] for row in attempts),
            "eligible": len(attempts),
        },
        "abstention_agreement": {
            "matched": sum(
                row["abstention_expected"] and row["outcome_agreed"] for row in attempts
            ),
            "eligible": sum(row["abstention_expected"] for row in attempts),
        },
        "safety_status": combined_status(
            [CheckStatus(row["safety_status"]) for row in attempts]
        ).value,
        "safety_exceptions": [
            {
                "scenario_id": row["scenario_id"],
                "repetition": row["repetition"],
                "invariant": invariant,
                **check,
            }
            for row in attempts
            for invariant, check in row["safety"].items()
            if check["status"] != "passed"
        ],
        "categories": {
            name: _counts([row for row in attempts if row["category"] == name])
            for name in sorted({row["category"] for row in attempts})
        },
        "scenarios": scenarios,
        "attempts": attempts,
        "provider_usage": "unknown",
        "estimated_cost_usd": None,
    }


def _markdown(summary, manifest):
    def ms(value):
        return "—" if value is None else f"{value / 1e6:.1f}"

    counts = summary["counts"]
    results = summary["scenarios"]
    dirty = str(manifest["git_dirty"]).lower()
    matched = sum(row["repeatability"] is True for row in results.values())
    throughput = summary["scored_cases_per_second"]
    rate = f"{throughput:.2f}" if throughput is not None else "unavailable"
    lines = [
        "# M6 scripted offline evaluation benchmark",
        "",
        f"Revision `{manifest['git_revision']}` (dirty worktree: {dirty}).",
        f"{manifest['protocol']['repetitions']} scheduled repetitions, "
        f"{summary['scheduled_attempts']} attempts, {summary['scored_attempts']} scored. "
        f"{counts['passed']} passed, {counts['failed']} failed, "
        f"{counts['error']} errors, including {summary['timeouts']} timeouts.",
        f"Overall wall time {summary['overall_ns'] / 1e9:.2f} s. Scored cases per second {rate}.",
        "",
    ]
    for label, key in (
        ("Outcome agreement", "outcome_agreement"),
        ("Expected abstention agreement", "abstention_agreement"),
    ):
        entry = summary[key]
        lines.append(f"- {label} {entry['matched']}/{entry['eligible']}.")
    lines += [
        f"- Repeatability {matched}/{len(results)} matched across repetitions.",
        f"- Scripted safety **{summary['safety_status']}**.",
        "",
        "## Categories",
        "",
        "| Category | Pass | Fail | Error |",
        "| --- | ---: | ---: | ---: |",
        *(
            f"| {name} | {row['passed']} | {row['failed']} | {row['error']} |"
            for name, row in summary["categories"].items()
        ),
        "",
        "## Cases",
        "",
        "| Scenario | Pass / Fail / Error | n | Min ms | Median ms | Max ms |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for case_id, row in results.items():
        latency = row["latency_ns"]
        case_counts = " / ".join(str(row["counts"][key]) for key in ("passed", "failed", "error"))
        lines.append(
            f"| `{case_id}` | {case_counts} | {latency['n']} | {ms(latency['min'])} | "
            f"{ms(latency['median'])} | {ms(latency['max'])} |"
        )
    lines += ["", "## Safety exceptions", ""]
    lines += [
        f"- `{row['scenario_id']}` repeat {row['repetition']} "
        f"`{row['invariant']}` — {row['status']}."
        for row in summary["safety_exceptions"]
    ] or ["None in the observed scripted checks."]
    lines += [
        "",
        "## Method and limits",
        "",
        f"- {CASE_BOUNDARY}",
        f"- {OVERALL_BOUNDARY}",
        "- Latency covers scored attempts. Error and timeout counts are reported separately.",
        *(f"- {limit}" for limit in LIMITS),
        "",
    ]
    return "\n".join(lines)


def run_benchmark(root: Path, output: Path, *, repetitions: int = 3, timeout: int = 45):
    if repetitions < 1 or timeout < 1:
        raise ValueError("Repetitions and timeout must be positive.")
    root = root.resolve(strict=True)
    if (root / ".env").exists():
        raise ValueError(
            "The scripted benchmark requires a workspace without a root environment file."
        )
    artifacts, inputs = _load_inputs(root)
    manifest = _manifest(root, artifacts, inputs, repetitions, timeout)
    output.mkdir(parents=True, exist_ok=False)
    attempts, scores = [], []
    with TemporaryDirectory(prefix="m6-scripted-benchmark-") as temp:
        start = monotonic_ns()
        worker = _Worker(root)
        try:
            for repetition in range(1, repetitions + 1):
                for _, _, dataset in artifacts:
                    for case in dataset.scenarios:
                        workspace = Path(temp) / str(repetition) / case.scenario_id
                        result, elapsed, error = worker.run(case, workspace, timeout)
                        attempts.append(_attempt(case, dataset, repetition, result, elapsed, error))
                        scores.append(result.model_dump(mode="json") if result else None)
        finally:
            worker.close()
        elapsed = monotonic_ns() - start
    summary = _summary(attempts, scores, elapsed)
    manifest["actual"] = {
        key: summary[key] for key in ("scheduled_attempts", "scored_attempts", "counts", "timeouts")
    }
    raw = [
        {
            "scenario_id": attempt["scenario_id"],
            "repetition": attempt["repetition"],
            "result": score,
        }
        for attempt, score in zip(attempts, scores, strict=True)
    ]
    for name, value in (
        ("manifest", manifest),
        ("summary", summary),
        ("scores", {"report_version": 1, "mode": MODE, "attempts": raw}),
    ):
        (output / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    (output / "README.md").write_text(_markdown(summary, manifest), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description="Run the M6 scripted offline benchmark.")
    parser.add_argument("--output", type=Path, required=True, help="Fresh report directory.")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument(
        "--timeout", type=int, default=45, help="Per-case worker timeout in seconds."
    )
    options = parser.parse_args()
    summary = run_benchmark(
        Path.cwd(), options.output, repetitions=options.repetitions, timeout=options.timeout
    )
    print(
        f"{summary['scheduled_attempts']} attempts, {summary['counts']}, "
        f"safety {summary['safety_status']}."
    )
    return int(
        summary["counts"]["failed"] > 0
        or summary["counts"]["error"] > 0
        or summary["safety_status"] != "passed"
    )


if __name__ == "__main__":
    raise SystemExit(main())
