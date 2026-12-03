import unittest
from unittest.mock import patch

from agents.guide_catalog import create_agent
from core.forward_model import ForwardModel
from core.game_state import GameParams, GameState, Planet, Player, Vec2d


class PythonTitanLegalityTest(unittest.TestCase):
    def test_fractional_launch_candidates_stay_positive_and_can_be_selected(self):
        for ships in (1.0, 1.5, 2.5):
            with self.subTest(ships=ships):
                params = GameParams(num_planets=2)
                state = GameState(planets=[
                    Planet(id=0, owner=Player.Player1, n_ships=ships,
                           position=Vec2d(x=50, y=50), growth_rate=0, radius=1),
                    Planet(id=1, owner=Player.Player2, n_ships=10,
                           position=Vec2d(x=150, y=50), growth_rate=0, radius=1),
                ])
                agent = create_agent('python-titan')
                agent.prepare_to_play_as(Player.Player1, params)
                candidates = []

                def prefer_small_launch(game_state, source, target, count):
                    candidates.append(count)
                    return -count if source.id != target.id else -1000

                with patch.object(agent, 'eval_action', side_effect=prefer_small_launch):
                    action = agent.get_action(state)
                self.assertTrue(all(count > 0 for count in candidates))
                self.assertEqual(set(candidates), {ships, ships * 0.5, ships * 0.25})
                self.assertEqual(action.num_ships, ships * 0.25)
                self.assertEqual((action.source_planet_id, action.destination_planet_id), (0, 1))
                before = ForwardModel.n_failed_actions
                ForwardModel(state, params).step({Player.Player1: action})
                self.assertEqual(ForwardModel.n_failed_actions, before)
                self.assertAlmostEqual(state.planets[0].n_ships, ships * 0.75)


if __name__ == '__main__':
    unittest.main()
