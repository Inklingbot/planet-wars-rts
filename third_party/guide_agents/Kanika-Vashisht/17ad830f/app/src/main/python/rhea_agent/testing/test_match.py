from core.game_state import GameParams
from core.unified_game_runner import UnifiedGameRunner
from agents.random_agents import PureRandomAgent
from agents.fully_observable_agent_adapter import as_unified
from rhea_agent.agent import RHEAAgent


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