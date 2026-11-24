# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/agent.py
from agents.planet_wars_agent import PlanetWarsPlayer
from core.game_state import GameState, GameParams,Player, Action
from .evaluation.evaluator import StateEvaluator
from .macro.generator import MacroActionGenerator
from .rhea.rollout import RolloutSimulator
from .rhea.planner import RHEAPlanner


class RHEAAgent(PlanetWarsPlayer):

    def __init__(self):
        self.player_id = None
        self.enemy_id = None
        self.game_params = None
        self.evaluator = None
        self.action_generator = None
        self.rollout_simulator = None
        self.planner = None

    def get_agent_type(self):
        return "RHEA Agent"
    # when game starts prepare the agent to play 
    def prepare_to_play_as(self, player_id: Player, game_params: GameParams, opponent=None):

        self.player_id = player_id
        self.enemy_id = player_id.opponent()
        self.game_params = game_params
        self.evaluator = StateEvaluator(player_id)
        self.action_generator = MacroActionGenerator(player_id)
        self.rollout_simulator = RolloutSimulator(self.evaluator, game_params, player_id)
        self.planner = RHEAPlanner(self.rollout_simulator, self.action_generator)
    # when our turn arrives
    def get_action(self, game_state: GameState) -> Action:
        # we ask planner to find the best future
        macro_action = self.planner.search(game_state) # planner returns Attack, Expand, Reinforce

        return macro_action.execute(game_state)# agent executes it