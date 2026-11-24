# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/rhea/rollout.py
from core.forward_model import ForwardModel
from agents.imported.kanika.opponent.predictor import OpponentPredictor

class RolloutSimulator:

    def __init__(self, evaluator, game_params, player_id):

        self.evaluator = evaluator
        self.game_params = game_params
        self.player_id = player_id
        self.enemy_id = player_id.opponent()
        self.enemy_predictor = OpponentPredictor(game_params, self.enemy_id)
        

    def rollout(self, game_state, genome):

        sim_state = game_state.model_copy(deep=True) #copy state #because real world must remain untouched so we create an imaginary world to evaluate the effect of a genome
        sim_model = ForwardModel(sim_state, self.game_params) #create simulation
        enemy_model = self.enemy_predictor.choose_model()
        for macro in genome.actions:
            my_action = macro.execute(sim_model.state) #execute micro actions
            # enemy_action = Action.DO_NOTHING
            # enemy_action = self.enemy_predictor.predict_action(sim_model.state)
            enemy_action = enemy_model.get_action(sim_model.state)
            actions = {
                self.player_id: my_action,
                self.enemy_id: enemy_action
            }

            sim_model.step(actions) #advance world

        return self.evaluator.evaluate(sim_model.state)#evaluate future