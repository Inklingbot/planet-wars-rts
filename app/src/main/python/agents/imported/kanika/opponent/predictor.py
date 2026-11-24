# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/opponent/predictor.py
from agents.greedy_heuristic_agent import GreedyHeuristicAgent
from agents.random_agents import CarefulRandomAgent, PureRandomAgent
import random

class OpponentPredictor:

    def __init__(self, game_params, enemy_player):

        # self.agent = GreedyHeuristicAgent()
        self.greedy = GreedyHeuristicAgent()
        self.careful = CarefulRandomAgent()
        self.random_agent = PureRandomAgent()
        for agent in [self.greedy, self.careful, self.random_agent]:
            agent.prepare_to_play_as(enemy_player, game_params)
        # self.agent.prepare_to_play_as(enemy_player, game_params)

    def choose_model(self):
        r = random.random()

        if r < 0.6:
            return self.greedy
        elif r < 0.9:
            return self.careful

        return self.random_agent

    # def predict_action(self, game_state):

    #     # return self.agent.get_action(game_state)