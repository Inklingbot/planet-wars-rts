import io
import json
import unittest
from unittest.mock import patch

from core.game_state import GameParams
from scoring.evaluators import Comparison
from scoring.replay_worker import run, heuristic_catalog
from test_scoring import config, state


class TestReplayWorker(unittest.TestCase):
    def exchange(self, *requests):
        source = io.StringIO("".join(json.dumps(request) + "\n" for request in requests))
        destination = io.StringIO()
        run(source, destination)
        return [json.loads(line) for line in destination.getvalue().splitlines()]

    def test_scores_without_a_server_and_restores_historical_settings(self):
        settings = config()
        settings["evaluators"]["ships"]["version"] = 1
        comparison = Comparison(settings)
        request = {"type": "score", "gameId": "game", "requestId": "request", "tick": 0,
                   "configHash": comparison.metadata["configHash"],
                   "state": state().model_dump(by_alias=True),
                   "params": GameParams().model_dump(by_alias=True)}
        responses = self.exchange({"type": "initialize", "metadata": comparison.metadata},
                                  {"type": "describe"}, request)
        self.assertTrue(all(response["status"] == "ok" for response in responses))
        self.assertEqual(responses[1]["metadata"], comparison.metadata)
        self.assertEqual(responses[2]["scores"], comparison.score(state(), GameParams())["scores"])
        self.assertEqual(responses[2]["requestId"], "request")

    def test_default_configuration_initializes_without_recorded_metadata(self):
        responses = self.exchange({"type": "initialize", "metadata": None}, {"type": "describe"})
        self.assertEqual(responses[0]["status"], "ok")
        self.assertEqual(responses[1]["metadata"]["evaluators"]["A"]["id"], "ship_advantage")

    def test_bad_configuration_and_requests_produce_visible_errors(self):
        metadata = Comparison(config()).metadata
        metadata["configHash"] = "wrong"
        responses = self.exchange({"type": "initialize", "metadata": metadata}, {"type": "describe"})
        self.assertEqual(responses[0]["status"], "error")
        self.assertIn("configuration hash", responses[0]["error"])
        self.assertEqual(responses[1]["status"], "error")

    def test_catalog_includes_all_registered_types_and_custom_profiles(self):
        settings = config()
        settings["evaluators"]["growth_first"] = {
            "type": "board_strength", "label": "Growth First", "weights": {"growth": 5}}
        with patch("scoring.replay_worker.DEFAULT_CONFIG") as path:
            path.open.return_value.__enter__.return_value = io.StringIO(json.dumps(settings))
            profiles = {profile["id"]: profile for profile in heuristic_catalog()}
        self.assertTrue({"ship_advantage", "three_factor_advantage", "board_strength", "mcts_board_strength", "growth_first"} <= profiles.keys())
        self.assertEqual(profiles["growth_first"]["label"], "Growth First")
        metadata = profiles["growth_first"]["metadata"]
        responses = self.exchange({"type": "initialize", "metadata": metadata}, {
            "type": "score", "gameId": "game", "requestId": "request", "tick": 0,
            "configHash": metadata["configHash"], "state": state().model_dump(by_alias=True),
            "params": GameParams().model_dump(by_alias=True)})
        self.assertEqual(responses[1]["status"], "ok")
        expected = Comparison(metadata["config"], restore=True).score(state(), GameParams())
        self.assertEqual(responses[1]["scores"], expected["scores"])
        self.assertNotEqual(metadata["configHash"], profiles["board_strength"]["metadata"]["configHash"])

    def test_catalog_rereads_profiles_after_configuration_changes(self):
        with patch("scoring.replay_worker.DEFAULT_CONFIG") as path:
            path.open.return_value.__enter__.return_value = io.StringIO(json.dumps(config()))
            before = {profile["id"] for profile in heuristic_catalog()}
            updated = config()
            updated["evaluators"]["another"] = {"type": "ship_advantage", "label": "Another heuristic"}
            path.open.return_value.__enter__.return_value = io.StringIO(json.dumps(updated))
            after = {profile["id"] for profile in heuristic_catalog()}
        self.assertNotIn("another", before)
        self.assertIn("another", after)


if __name__ == "__main__":
    unittest.main()
