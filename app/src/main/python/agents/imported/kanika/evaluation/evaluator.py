# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/evaluation/evaluator.py
from core.game_state import GameState, Player


class StateEvaluator:

    def __init__(self, player_id):
        self.player_id = player_id
        self.enemy_id = player_id.opponent()
        # Tunable weights
        self.SHIP_WEIGHT = 1.0
        self.GROWTH_WEIGHT = 250.0
        self.CENTRALITY_WEIGHT = 20.0
        self.VULNERABILITY_WEIGHT = 50.0
        self.EXPANSION_WEIGHT = 30.0
        self.PLANET_BONUS = 50.0

    def evaluate(self, game_state: GameState) -> float:
        my_score = 0.0
        enemy_score = 0.0

        my_planets = 0
        enemy_planets = 0

        for planet in game_state.planets:
            value = self.evaluate_planet(planet, game_state)

            if planet.owner == self.player_id:
                my_score += value
                my_planets += 1

            elif planet.owner == self.enemy_id:
                enemy_score += value
                enemy_planets += 1

         # Economy / territory bonus
        my_score += my_planets * self.PLANET_BONUS
        enemy_score += enemy_planets * self.PLANET_BONUS

        return my_score - enemy_score

    def evaluate_planet(self, planet, game_state):
        growth_value = self.GROWTH_WEIGHT * planet.growth_rate
        ship_value = self.SHIP_WEIGHT * planet.n_ships
        centrality = self.compute_centrality(planet, game_state) 
        vulnerability = self.compute_vulnerability(planet, game_state)
        expansion = self.compute_expansion_potential(planet, game_state)

        return (growth_value + ship_value + self.CENTRALITY_WEIGHT * centrality + self.EXPANSION_WEIGHT * expansion - self.VULNERABILITY_WEIGHT * vulnerability)

    def compute_centrality(self, planet, game_state):
        total_distance = 0.0

        for other in game_state.planets:
            if other.id == planet.id:
                continue

            total_distance += planet.position.distance(other.position)

        if total_distance == 0:
            return 0.0

        return 1.0 / total_distance  # small total distance means high centrality
    # important because a planet in centre can : attack and reinforce many planets


    def compute_vulnerability(self, planet, game_state):
        danger = 0.0

        if planet.owner == self.player_id:
            threatening_owner = self.enemy_id

        elif planet.owner == self.enemy_id:
            threatening_owner = self.player_id

        else:
            return 0.0

        for other in game_state.planets:

            if other.owner != threatening_owner:
                continue

            distance = planet.position.distance(other.position)

            threat = other.n_ships / (distance + 1.0)

            danger += threat

        return danger
    
    
    def compute_expansion_potential(self, planet, game_state):
        potential = 0.0

        for other in game_state.planets:
            if other.owner != Player.Neutral:
                continue

            distance = planet.position.distance(other.position)
            potential += other.growth_rate / (distance + 1.0)

        return potential
    


    # def compute_vulnerability(self, planet, game_state): #to measure danger
    #     danger = 0.0

    #     for other in game_state.planets:
    #         if other.owner != self.enemy_id:
    #             continue

    #         distance = planet.position.distance(other.position)
    #         threat = other.n_ships / (distance + 1.0) # large enemy army and less enemy distance means danger
    #         danger += threat

    #     return danger