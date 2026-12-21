"""Private JSON-lines scoring worker used by the desktop replay viewer."""

import json
import sys
import yaml

from .evaluators import Comparison, DEFAULT_CONFIG, EVALUATOR_FACTORIES
from .server import ScoringService


def heuristic_catalog():
    """Every registered type's default plus all user-defined YAML profiles."""
    with DEFAULT_CONFIG.open(encoding="utf-8") as source:
        configured = yaml.safe_load(source)["evaluators"]
    profiles = {kind: {"type": kind, "label": kind.replace("_", " ").title().replace("Mcts", "MCTS")}
                for kind in EVALUATOR_FACTORIES}
    profiles.update(configured)
    catalog = []
    for name, spec in profiles.items():
        try:
            comparison = Comparison({"comparison": {"A": name, "B": name}, "evaluators": {name: spec}})
        except (ValueError, TypeError):
            if name in configured:
                raise
            # A new type may require explicit options supplied by a named YAML profile.
            continue
        catalog.append({"id": name, "label": comparison.metadata["evaluators"]["A"]["label"],
                        "metadata": comparison.metadata})
    return catalog


def run(source, destination):
    service = None
    for line in source:
        try:
            request = json.loads(line)
            if request.get("type") == "catalog":
                response = {"status": "ok", "profiles": heuristic_catalog()}
            elif request.get("type") == "initialize":
                metadata = request.get("metadata")
                if metadata is None:
                    comparison = Comparison.load(DEFAULT_CONFIG)
                else:
                    comparison = Comparison(metadata["config"], restore=True)
                    if comparison.metadata["configHash"] != metadata["configHash"]:
                        raise ValueError("Recorded evaluator settings do not match their configuration hash")
                    # Preserve the provenance of restored historical evaluations.
                    comparison.metadata = metadata
                service = ScoringService(comparison)
                response = {"status": "ok", "metadata": comparison.metadata}
            else:
                if service is None:
                    raise ValueError("Initialize the replay scorer first")
                response = service.respond(request)
        except Exception as error:
            response = {"status": "error", "error": str(error)}
        destination.write(json.dumps(response, allow_nan=False) + "\n")
        destination.flush()


if __name__ == "__main__":
    run(sys.stdin, sys.stdout)
