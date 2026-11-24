# Imported from Kanika-Vashisht/planet-wars-rts@17ad830fd9bfdc5d159040bc676c8180e4a5ecb0; original: third_party/guide_agents/Kanika-Vashisht/17ad830f/app/src/main/python/rhea_agent/macro/actions.py
from core.game_state import Action, Player

# strategy formation
# evaluating which neutral planet gives best return on investments
class ExpandBestNeutral:

    def __init__(self, player_id):
        self.player_id = player_id

    def execute(self, game_state):
        my_planets = [
            p for p in game_state.planets
            if p.owner == self.player_id
        ]

        neutral_planets = [
            p for p in game_state.planets
            if p.owner == Player.Neutral
        ]

        if not my_planets or not neutral_planets:
            return Action.DO_NOTHING

        best_score = float("-inf")
        best_source = None
        best_target = None

        for source in my_planets:
            if source.transporter is not None:
                continue

            for target in neutral_planets:
                distance =source.position.distance(target.position) #distance cost
                value = 200 * target.growth_rate - distance - target.n_ships #growth benefit
                required_ships = target.n_ships + 1 # capture cost

                if source.n_ships <= required_ships:
                    continue

                if value > best_score:
                    best_score = value
                    best_source = source
                    best_target = target

        if best_source is None:
            return Action.DO_NOTHING

        ships_to_send = best_target.n_ships + 1

        return Action(
            player_id=self.player_id,
            source_planet_id=best_source.id,
            destination_planet_id=best_target.id,
            num_ships=ships_to_send
        )

#checking if an enemy planet can be conquerd profitably
class AttackWeakEnemy:

    def __init__(self, player_id):
        self.player_id = player_id
        self.enemy_id = player_id.opponent()

    def execute(self, game_state):
        my_planets = [
            p for p in game_state.planets
            if p.owner == self.player_id
        ]

        enemy_planets = [
            p for p in game_state.planets
            if p.owner == self.enemy_id
        ]

        if not my_planets or not enemy_planets:
            return Action.DO_NOTHING

        best_score = float("-inf")
        best_source = None
        best_target = None

        for source in my_planets:
            if source.transporter is not None:
                continue

            for target in enemy_planets:
                distance =source.position.distance(target.position)
                travel_time = distance / 3.0
                future_defense =target.n_ships + travel_time * target.growth_rate #since enemy grows while fleet travels 
                # because if enemy currently has 10 ships and travel takes 20 ticks then enemy will not have 10 ships when we arrive
                # it will have 10 + growth
                required_ships = future_defense + 1

                if source.n_ships <= required_ships:
                    continue

                value = 300 * target.growth_rate - future_defense - distance

                if value > best_score:
                    best_score = value
                    best_source = source
                    best_target = target

        if best_source is None:
            return Action.DO_NOTHING

        distance = best_source.position.distance(best_target.position)
        travel_time = distance / 3.0
        future_defense =best_target.n_ships + travel_time * best_target.growth_rate
        ships_to_send = future_defense + 1

        return Action(
            player_id=self.player_id,
            source_planet_id=best_source.id,
            destination_planet_id=best_target.id,
            num_ships=ships_to_send
        )

#Defense; evaluating which planet is the safest and which is most threatened then tranfer military power accordingly
class ReinforceFrontline:

    def __init__(self, player_id):
        self.player_id = player_id
        self.enemy_id = player_id.opponent()

    def execute(self, game_state):
        my_planets = [
            p for p in game_state.planets
            if p.owner == self.player_id
        ]

        if not my_planets:
            return Action.DO_NOTHING

        safest_planet = None
        weakest_frontline = None
        safest_score = float("-inf")
        danger_score = float("-inf")

        for planet in my_planets:
            if planet.transporter is not None:
                continue

            nearest_enemy = self.nearest_enemy_distance(planet, game_state)
            score = nearest_enemy + planet.n_ships

            if score > safest_score:
                safest_score = score
                safest_planet = planet

        for planet in my_planets:
            threat = self.compute_threat(planet, game_state)

            if threat > danger_score:
                danger_score = threat
                weakest_frontline = planet

        if (safest_planet is None or weakest_frontline is None):
            return Action.DO_NOTHING

        if safest_planet.id == weakest_frontline.id:
            return Action.DO_NOTHING

        ships_to_send = safest_planet.n_ships * 0.5

        if ships_to_send < 5:
            return Action.DO_NOTHING

        return Action(
            player_id=self.player_id,
            source_planet_id=safest_planet.id,
            destination_planet_id=weakest_frontline.id,
            num_ships=ships_to_send
        )
    def nearest_enemy_distance(self, planet, game_state):
        min_distance = float("inf")

        for other in game_state.planets:
            if other.owner != self.enemy_id:
                continue

            distance = planet.position.distance(other.position)
            min_distance = min(min_distance, distance)

        return min_distance
    def compute_threat(self, planet, game_state):
        threat = 0.0

        for other in game_state.planets:
            if other.owner != self.enemy_id:
                continue

            distance = planet.position.distance(other.position)
            pressure = other.n_ships / (distance + 1)
            threat += pressure

        return threat

class AttackHighestGrowthEnemy:

    def __init__(self, player_id):
        self.player_id = player_id
        self.enemy_id = player_id.opponent()
    def execute(self, game_state):
        my_planets = [
            p for p in game_state.planets
            if p.owner == self.player_id and p.transporter is None
        ]

        enemy_planets = [
            p for p in game_state.planets
            if p.owner == self.enemy_id
        ]

        if not my_planets or not enemy_planets:
            return Action.DO_NOTHING

        source = max(my_planets, key=lambda p: p.n_ships)
        target = max(enemy_planets, key=lambda p: p.growth_rate)
        distance = source.position.distance(target.position)
        travel_time = distance / 3.0
        required_ships = target.n_ships + target.growth_rate * travel_time + 1

        if source.n_ships <= required_ships:
            return Action.DO_NOTHING

        return Action(
            player_id=self.player_id,
            source_planet_id=source.id,
            destination_planet_id=target.id,
            num_ships=required_ships
        )

class AttackNearestEnemy:
    def __init__(self, player_id):
        self.player_id = player_id
        self.enemy_id = player_id.opponent()

    def execute(self, game_state):
        my_planets = [
            p for p in game_state.planets
            if p.owner == self.player_id and p.transporter is None
        ]

        enemy_planets = [
            p for p in game_state.planets
            if p.owner == self.enemy_id
        ]

        if not my_planets or not enemy_planets:
            return Action.DO_NOTHING

        best_distance = float("inf")
        best_source = None
        best_target = None

        for source in my_planets:

            for target in enemy_planets:
                distance =source.position.distance(target.position)

                if distance < best_distance:
                    future_defense =target.n_ships + target.growth_rate * (distance / 3.0)

                    if source.n_ships > (future_defense + 1):
                        best_distance = distance
                        best_source = source
                        best_target = target

        if best_source is None:
            return Action.DO_NOTHING
        
        distance = best_source.position.distance(best_target.position)
        travel_time = distance / 3.0
        future_defense =best_target.n_ships + travel_time * best_target.growth_rate
        ships_to_send = future_defense + 1

        return Action(
            player_id=self.player_id,
            source_planet_id=best_source.id,
            destination_planet_id=best_target.id,
            num_ships=ships_to_send
        )
    
class EmergencyDefense:

    def __init__(self, player_id):
        self.player_id = player_id
        self.enemy_id = player_id.opponent()

    def execute(self, game_state):
        my_planets = [
            p for p in game_state.planets
            if p.owner == self.player_id
        ]
        if len(my_planets) < 2 :
            return Action.DO_NOTHING
        threatened = max(my_planets, key=lambda p: self.compute_threat(p, game_state))
        candidates = [
            p for p in my_planets
            if p.id != threatened.id
            and p.transporter is None
        ]

        if not candidates:
            return Action.DO_NOTHING

        donor = max(candidates, key=lambda p: p.n_ships)
        if donor.n_ships < 5: return Action.DO_NOTHING

        return Action(
            player_id=self.player_id,
            source_planet_id=donor.id,
            destination_planet_id=threatened.id,
            num_ships=donor.n_ships * 0.5
        )

    def compute_threat(self, planet, game_state):
        threat = 0.0

        for other in game_state.planets:
            if other.owner != self.enemy_id:
                continue

            distance = planet.position.distance(other.position)
            pressure = other.n_ships / (distance + 1)
            threat += pressure

        return threat