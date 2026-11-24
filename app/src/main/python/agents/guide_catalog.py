"""Selectable guide bots. Imports are lazy so optional neural dependencies stay optional."""
from importlib import import_module
from agents.planet_wars_agent import PlanetWarsPlayer
from core.game_state import Player

AGENTS = {
    'careful-random': ('agents.random_agents', 'CarefulRandomAgent'),
    'greedy': ('agents.greedy_heuristic_agent', 'GreedyHeuristicAgent'),
    'one-trick': ('agents.one_trick_agent', 'OneTrickAgent'),
    'aggressive': ('agents.imported.priwinn.aggressive_greedy_heuristic_agent', 'AggressiveGreedyHeuristicAgent'),
    'better-greedy': ('agents.imported.priwinn.better_greedy_heuristic_agent', 'BetterGreedyHeuristicAgent'),
    'careful-greedy': ('agents.imported.priwinn.careful_greedy_heuristic_agent', 'CarefulGreedyHeuristicAgent'),
    'armada': ('agents.imported.priwinn.GalacticArmada', 'GalacticArmada'),
    'passive': ('agents.imported.priwinn.passive_agent', 'PassiveAgent'),
    'genetic': ('agents.imported.likang03.genetic_agent', 'GeneticAgent'),
    'python-titan': ('agents.imported.jonovincent_proai.team_titans_v3', 'TeamTitan'),
    'kanika-rhea': ('agents.imported.kanika.agent', 'RHEAAgent'),
}
POLICIES = ('RandomPolicy', 'GreedyPolicy', 'DefensivePolicy')


def to_policy_state(state):
    """Convert the repo's typed state to the original Gym policy schema."""
    owners = {Player.Neutral: 0, Player.Player1: 1, Player.Player2: 2}
    planets = []
    for p in state.planets:
        t = p.transporter
        planets.append(dict(id=p.id, owner=owners[p.owner], numShips=p.n_ships,
                            x=p.position.x, y=p.position.y, growthRate=p.growth_rate,
                            radius=p.radius, transporter=None if t is None else dict(
                                owner=owners[t.owner], numShips=t.n_ships,
                                sourceIndex=t.source_index, destinationIndex=t.destination_index)))
    return dict(planets=planets, gameTick=state.game_tick)


class PolicyAgent(PlanetWarsPlayer):
    def __init__(self, policy_name):
        super().__init__()
        self.policy_name = policy_name
        self.policy = None

    def get_agent_type(self):
        return self.policy_name

    def prepare_to_play_as(self, player, params, opponent=None):
        super().prepare_to_play_as(player, params, opponent)
        policy_class = getattr(import_module('agents.imported.priwinn.baseline_policies'), self.policy_name)
        self.policy = policy_class(params.model_dump(by_alias=True), player)
        return self.get_agent_type()

    def get_action(self, game_state):
        return self.policy(to_policy_state(game_state))


def agent_ids():
    return sorted([*AGENTS, *POLICIES])


def create_agent(agent_id):
    if agent_id in POLICIES:
        return PolicyAgent(agent_id)
    if agent_id not in AGENTS:
        raise ValueError(f'Unknown guide agent {agent_id!r}; choose from {agent_ids()}')
    module, name = AGENTS[agent_id]
    return getattr(import_module(module), name)()
