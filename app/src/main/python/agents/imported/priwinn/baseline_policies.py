# Imported from Priwinn/planet-wars-rts@b5c8f0cf3125087320ec92eac2b319fc183f4f7a; original: third_party/guide_agents/Priwinn/b5c8f0cf/app/src/main/python/agents/baseline_policies.py
from typing import Dict, Any
import numpy as np
from core.game_state import Player, Action

class gym_policy:
    """Base class for gym policies"""
    
    def __init__(self, game_params: Dict[str, Any], player: Player = Player.Player1):
        self.game_params = game_params
        self.player = player

    def __call__(self, game_state: Dict[str, Any]) -> Action:
        """Override this method in subclasses to implement specific policies"""
        raise NotImplementedError("Subclasses must implement __call__ method")

class RandomPolicy(gym_policy):
    """Random opponent policy"""
    
    def __call__(self, game_state: Dict[str, Any]) -> Action:
        planets = game_state['planets']
        player_int = 1 if self.player == Player.Player1 else 2

        # Find planets owned by the opponent that can send ships
        owned_planets = [
            p for p in planets 
            if (p['owner'] == player_int and 
                p['numShips'] > 0 and 
                p.get('transporter') is None)
        ]
        
        if not owned_planets:
            return Action.do_nothing()
        
        # Random source planet
        source = np.random.choice(owned_planets)
        
        # Find target planets (not owned by this player)
        target_candidates = [p for p in planets if p['owner'] != player_int]
        
        if not target_candidates:
            return Action.do_nothing()
        
        # Random target
        target = np.random.choice(target_candidates)
        
        # Send random portion of ships (10-80%)
        ship_ratio = np.random.uniform(0.1, 0.8)
        num_ships = source['numShips'] * ship_ratio
        
        return Action(
            player_id=self.player,
            source_planet_id=source['id'],
            destination_planet_id=target['id'],
            num_ships=num_ships
        )


class GreedyPolicy(gym_policy):
    """Greedy opponent policy - attacks weakest nearby targets"""
    def __call__(self, game_state: Dict[str, Any]) -> Action:
        planets = game_state['planets']
        player_int = 1 if self.player == Player.Player1 else 2

        # Find planets owned by the player that can send ships
        owned_planets = [
            p for p in planets 
            if (p['owner'] == player_int and 
                p['numShips'] > 10 and 
                p.get('transporter') is None)
        ]
        
        if not owned_planets:
            return Action.do_nothing()
        
        # Choose source planet with most ships
        source = max(owned_planets, key=lambda p: p['numShips'])
        
        # Find target planets (not owned by this player)
        target_candidates = [p for p in planets if p['owner'] != player_int]
        
        if not target_candidates:
            return Action.do_nothing()
        
        # Heuristic: prefer weak, nearby, fast-growing targets 
        def target_score(target):
            distance = np.sqrt((source['x'] - target['x'])**2 + (source['y'] - target['y'])**2)
            ship_strength = target['numShips'] if target['owner'] == 0 else target['numShips'] * 1.5
            return ship_strength + distance - 2 * target['growthRate']
        
        target = min(target_candidates, key=target_score)
        
        # Estimate whether the attack would succeed 
        distance = np.sqrt((source['x'] - target['x'])**2 + (source['y'] - target['y'])**2)
        eta = distance / self.game_params.get('transporterSpeed', 3.0)
        estimated_defense = target['numShips'] + target['growthRate'] * eta
        
        # Check if attack would succeed 
        if source['numShips'] <= estimated_defense:
            return Action.do_nothing()
        
        # Send half the ships
        num_ships = source['numShips'] / 2
        
        return Action(
            player_id=self.player,
            source_planet_id=source['id'],
            destination_planet_id=target['id'],
            num_ships=num_ships
        )
    
class DefensivePolicy(gym_policy):
    """Defensive policy that focuses on defending owned planets"""
    
    def __call__(self, game_state: Dict[str, Any]) -> Action:
        planets = game_state['planets']
        player_int = 1 if self.player == Player.Player1 else 2

        # Find owned planets
        owned_planets = [
            p for p in planets 
            if p['owner'] == player_int and p['numShips'] > 10 and p.get('transporter') is None
        ]
        
        if not owned_planets:
            return Action.do_nothing()
        
        # Looks for incoming threats
        threats = {planet['id']: 0 for planet in owned_planets}
        for i, p in enumerate(planets):
            t = p.get('transporter')
            if t and t['owner'] != player_int and t['destinationIndex'] in threats:
                threats[t['destinationIndex']] += t['numShips']

        # Find the planet with the highest threat
        target_planet = max(threats, key=threats.get)
        if threats[target_planet] == 0:
            return Action.do_nothing()
        donors = [p for p in owned_planets if p['id'] != target_planet]
        if not donors:
            return Action.do_nothing()
        source_planet = max(donors, key=lambda p: p['numShips'])
        # Send a portion of ships to defend
        num_ships = source_planet['numShips'] * 0.5

        return Action(
            player_id=self.player,
            source_planet_id=source_planet['id'],
            destination_planet_id=target_planet,
            num_ships=num_ships
        )
