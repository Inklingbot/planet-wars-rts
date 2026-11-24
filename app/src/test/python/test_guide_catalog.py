import hashlib
import json
from pathlib import Path
import unittest

from agents.guide_catalog import agent_ids, create_agent
from core.game_state import Action, GameParams, GameState, Planet, Player, Transporter, Vec2d


class GuideCatalogRegressionTest(unittest.TestCase):
    def test_catalog_contains_only_audited_entries(self):
        root = Path(__file__).resolve().parents[4]
        selection = json.loads((root / 'tools/guide-agent-selection.json').read_text())
        reports = json.loads((root / 'docs/guide-agent-smoke.json').read_text())
        self.assertEqual(agent_ids(), selection['python'])
        self.assertEqual({(r['runtime'], r['id']) for r in reports},
                         {(runtime, name) for runtime, names in selection.items() for name in names})
        for report in reports:
            with self.subTest(runtime=report['runtime'], agent=report['id']):
                self.assertEqual(report['status'], 'passed')
                self.assertEqual(report['rejectedOrders'], 0)
                if (report['runtime'], report['id']) not in {('python', 'passive'), ('jvm', 'do-nothing')}:
                    self.assertGreater(report['launches'], 0)
        excluded = json.loads((root / 'docs/guide-agent-exclusions.json').read_text())
        for report in excluded:
            if report['runtime'] == 'python':
                with self.subTest(excluded=report['id']), self.assertRaises(ValueError):
                    create_agent(report['id'])

    def planet(self, index, owner, ships=100):
        return Planet(id=index, owner=owner, n_ships=ships, position=Vec2d(x=index * 80, y=100),
                      growth_rate=0.05, radius=10)

    def test_defense_uses_fleet_owner_destination_and_ship_count(self):
        # The departure planet has since been captured. The fleet is still hostile.
        planets = [self.planet(0, Player.Player1), self.planet(1, Player.Player1),
                   self.planet(2, Player.Player1, ships=1)]
        planets[2].transporter = Transporter(s=Vec2d(x=160, y=100), v=Vec2d(x=-3),
                                            owner=Player.Player2, source_index=2,
                                            destination_index=0, n_ships=50)
        agent = create_agent('DefensivePolicy')
        agent.prepare_to_play_as(Player.Player1, GameParams(num_planets=3))
        action = agent.get_action(GameState(planets=planets))
        self.assertEqual((action.source_planet_id, action.destination_planet_id), (1, 0))
        self.assertEqual(action.num_ships, 50)

    def test_defense_without_an_available_donor_does_nothing(self):
        planets = [self.planet(0, Player.Player1), self.planet(1, Player.Player2)]
        planets[1].transporter = Transporter(s=Vec2d(x=80, y=100), v=Vec2d(x=-3),
                                            owner=Player.Player2, source_index=1,
                                            destination_index=0, n_ships=50)
        agent = create_agent('DefensivePolicy')
        agent.prepare_to_play_as(Player.Player1, GameParams(num_planets=2))
        self.assertEqual(agent.get_action(GameState(planets=planets)), Action.do_nothing())

    def test_vendored_sources_match_pinned_hashes_and_python_parses(self):
        root = Path(__file__).resolve().parents[4]
        sources = json.loads((root / 'third_party/guide_agents/sources.json').read_text())
        for source in sources:
            with self.subTest(path=source['local']):
                path = root / source['local']
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), source['sha256'])
                if path.suffix == '.py':
                    compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec')


if __name__ == '__main__':
    unittest.main()
