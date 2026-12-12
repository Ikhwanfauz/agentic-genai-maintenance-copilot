"""Process-isolated scripted evaluator for the offline benchmark."""

import json
import sys
from pathlib import Path
from time import monotonic_ns


def _deny_network(event, _args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"}:
        raise PermissionError("Offline evaluation prohibits network requests.")


def main():
    sys.addaudithook(_deny_network)
    from app.evaluation.execution import EvaluationResultStatus
    from app.evaluation.loader import load_evaluation_dataset
    from app.evaluation.runner import run_evaluation_scenario

    cases = {
        case.scenario_id: case
        for dataset_path in sys.argv[1:]
        for case in load_evaluation_dataset(dataset_path).scenarios
    }
    print('{"ready":true}', flush=True)
    for line in sys.stdin:
        request = json.loads(line)
        case = cases[request["scenario_id"]]
        start = monotonic_ns()
        result = run_evaluation_scenario(case, Path(request["workspace"]))
        elapsed_ns = monotonic_ns() - start
        if result.status == EvaluationResultStatus.ERROR:
            # Exception messages can contain machine paths or configuration values.
            result = result.model_copy(
                update={"error_message": "Scripted evaluation raised an error."}
            )
        print(
            json.dumps({"elapsed_ns": elapsed_ns, "result": result.model_dump(mode="json")}),
            flush=True,
        )


if __name__ == "__main__":
    main()
