// Imported from Roch-16/planet-wars-rts@24952be121ac01ec6ffe4fcfdc7cb2220fd8422b; original: third_party/guide_agents/Roch-16/24952be1/app/src/main/kotlin/games/planetwars/agents/choco/ChocoAgent.kt
package games.planetwars.agents.imported.roch_16.choco

import games.planetwars.agents.Action
import games.planetwars.agents.PlanetWarsPlayer
import games.planetwars.core.GameState

class ChocoAgent(val mctsParams: MCTSParams = MCTSParams()) : PlanetWarsPlayer()
{
    private val mcts = MonteCarloTreeSearch(mctsParams)

    override fun getAgentType() : String
    {
        return "ISILabAgent - MCTS"
    }

    override fun getAction(gameState : GameState): Action
    {
        val wrappedState = GameStateWrapper(gameState.deepCopy(), player, params, mctsParams)
        return mcts.run(wrappedState, player)
    }
}
