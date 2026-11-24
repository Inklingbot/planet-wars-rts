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