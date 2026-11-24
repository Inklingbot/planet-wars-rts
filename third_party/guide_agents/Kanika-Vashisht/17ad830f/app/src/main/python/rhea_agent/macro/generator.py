import random
from rhea_agent.macro.actions import ExpandBestNeutral, AttackWeakEnemy, ReinforceFrontline, AttackHighestGrowthEnemy, AttackNearestEnemy, EmergencyDefense

#inorder to create strategy
class MacroActionGenerator:

    def __init__(self, player_id):

        self.player_id = player_id

        self.macros = [
            ExpandBestNeutral,
            AttackWeakEnemy,
            ReinforceFrontline,
            AttackHighestGrowthEnemy,
            AttackNearestEnemy,
            EmergencyDefense
        ]

    def random_macro_action(self):
        #example: genome_1 = Expand Expand Attack, genome_2 = Attack defend Expand etc..
        macro_class = random.choice(self.macros)

        return macro_class(self.player_id)