# Imported from Priwinn/planet-wars-rts@b5c8f0cf3125087320ec92eac2b319fc183f4f7a; original: third_party/guide_agents/Priwinn/b5c8f0cf/app/src/main/python/agents/passive_agent.py
from agents.planet_wars_agent import PlanetWarsPlayer
from core.game_state import GameState, Action

class PassiveAgent(PlanetWarsPlayer):
    """
    An agent that does nothing.
    """
    def get_action(self, game_state: GameState) -> Action:
        return Action.do_nothing()

    def get_agent_type(self) -> str:
        return "Passive Agent"
