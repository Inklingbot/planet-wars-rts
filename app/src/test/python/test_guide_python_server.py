import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
SPEC = importlib.util.spec_from_file_location('guide_python_server', ROOT / 'tools/guide_python_server.py')
server = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(server)


class GuidePythonServerTest(unittest.TestCase):
    def test_local_mcts_requires_the_frozen_configuration(self):
        with self.assertRaisesRegex(ValueError, 'frozen --mcts-config'):
            server.agent_factory('local-mcts')

    def test_local_mcts_factory_uses_requested_budget_and_fresh_instances(self):
        from agents.mcts_agent import MCTSAgent
        configuration = dict(iterations=128, tree_depth=20, rollout_depth=20,
                             time_limit_seconds=.2, seed=42)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'config.json'
            path.write_text(json.dumps(configuration), encoding='utf-8')
            factory = server.agent_factory('local-mcts', path)
            first, second = factory(), factory()
        self.assertIsInstance(first, MCTSAgent)
        self.assertIsNot(first, second)
        self.assertIsNot(first.search_engine, second.search_engine)
        for key, value in configuration.items():
            self.assertEqual(getattr(first.search_engine.config, key), value)

    def test_existing_guide_factories_still_work(self):
        self.assertEqual(server.agent_factory('greedy')().get_agent_type(),
                         server.create_agent('greedy').get_agent_type())


if __name__ == '__main__':
    unittest.main()
