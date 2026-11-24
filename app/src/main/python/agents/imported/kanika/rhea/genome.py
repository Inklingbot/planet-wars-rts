# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/rhea/genome.py
import random
# A genome is a proposed future strategy
class Genome:

    def __init__(self, actions):

        self.actions = actions
        self.fitness = float("-inf") # to store how good is future

    def mutate(self, action_generator):
    #to change aone strategic decision like Expand Attack Defend -> Expand Expand Defend
        index = random.randint(0, len(self.actions) - 1) # mutate exactly one action
        self.actions[index] = action_generator.random_macro_action()

    def copy(self):

        copied_actions = self.actions[:]
        genome = Genome(copied_actions)
        genome.fitness = self.fitness

        return genome
    
    @staticmethod
    def crossover(parent1, parent2):
        length = len(parent1.actions)
        crossover_point = random.randint(1, length -1)
        child_actions = parent1.actions[:crossover_point] + parent2.actions[crossover_point:]

        return Genome(child_actions)