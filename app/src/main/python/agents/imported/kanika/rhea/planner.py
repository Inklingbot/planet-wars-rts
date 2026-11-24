# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/rhea/planner.py
from agents.imported.kanika.rhea.genome import Genome
import random, time

class RHEAPlanner:

    def __init__(self, rollout_simulator, action_generator, population_size=10, horizon=4):

        self.rollout_simulator = rollout_simulator
        self.action_generator = action_generator
        self.population_size = population_size
        self.horizon = horizon
        self.time_budget_ms = 40

        # self.generations = 5
        self.elite_count = 4
        self.previous_best_genome = None

    def initialize_population(self):

        population = []

        # Shift Buffer
        if self.previous_best_genome is not None:
            shifted = self.shift_genome(self.previous_best_genome)
            population.append(shifted)

        # for _ in range(self.population_size):
        while len(population) < self.population_size:  
            actions = []

            for _ in range(self.horizon):
                action = self.action_generator.random_macro_action()
                actions.append(action)

            population.append(Genome(actions)) # generate population

        return population
    
    def evaluate_population(self, population, game_state):

        for genome in population:
            genome.fitness = self.rollout_simulator.rollout(game_state, genome)

        population.sort(key=lambda g: g.fitness,reverse=True)

    def shift_genome(self, genome):
        shifted_actions = genome.actions[1:].copy()
        shifted_actions.append(self.action_generator.random_macro_action())

        return Genome(shifted_actions)

    def search(self, game_state):
        population = self.initialize_population()

        
        start_time = time.perf_counter()
 
        generation = 0

        while True:
        # for generation in range(self.generations):
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            if elapsed_ms >= self.time_budget_ms: 
                break

            self.evaluate_population(population, game_state)

            # print(f"Generation {generation}: "f"Best Fitness = " f"{population[0].fitness:.2f}")
            
            elite_count = min(self.elite_count, len(population))# Keep best genomes
            elites = []

            for i in range(elite_count):
                elites.append(population[i].copy())

            new_population = elites.copy()
          

            while (len(new_population)<self.population_size):
                
                parent1, parent2 = random.sample(elites,2)
                # parent1 = random.choice(elites)
                # parent2 = random.choice(elites)

                child = Genome.crossover(parent1, parent2)
                child.mutate(self.action_generator)
                new_population.append(child)
            
            population = new_population
            generation += 1
        self.last_generation_count = generation
        
        # print(f"Generations completed: {generation}")
        self.evaluate_population(population, game_state)


        best_genome = population[0] # choose best genome
        self.previous_best_genome = best_genome.copy()
        # print(self.last_generation_count)
        return best_genome.actions[0] #execute first action