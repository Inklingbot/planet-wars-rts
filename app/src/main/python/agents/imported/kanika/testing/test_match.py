# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/testing/test_match.py
from core.game_state import GameParams
from core.unified_game_runner import UnifiedGameRunner
from agents.random_agents import PureRandomAgent
from agents.fully_observable_agent_adapter import as_unified
from agents.imported.kanika.agent import RHEAAgent


if __name__ == "__main__":

    game_params = GameParams(num_planets=20)

    agent1 = as_unified(RHEAAgent())

    agent2 = as_unified(PureRandomAgent())

    runner = UnifiedGameRunner(
        agent1,
        agent2,
        game_params,
        partial_observability=False)

    result = runner.run_game()

    print(result.status_string())