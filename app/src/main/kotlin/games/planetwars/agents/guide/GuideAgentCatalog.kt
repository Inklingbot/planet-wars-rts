package games.planetwars.agents.guide

import games.planetwars.agents.*
import games.planetwars.core.*
import kotlin.reflect.full.createInstance

/** Named, isolated copies of the guide's public agents, including full/partial adapters. */
object GuideAgentCatalog {
    val ids: Set<String> get() = guideAgentClasses.keys

    fun create(id: String): UnifiedPlanetWarsAgent {
        val className = guideAgentClasses[id] ?: error("Unknown guide agent '$id': $ids")
        val raw = if (id == "rl-agent") {
            // Keep upstream learning artifacts out of source directories.
            games.planetwars.agents.imported.abuzar_rasool.rl.RLAgent(modelDirectory = "build/guide-rl")
        } else if (id == "heavy-random") {
            games.planetwars.agents.random.HeavyRandomAgent(1)
        } else if (id == "slow-random") {
            games.planetwars.agents.random.SlowRandomAgent(1)
        } else Class.forName(className).kotlin.createInstance()
        return when (raw) {
            is PlanetWarsAgent -> raw.asUnified()
            is RemotePartialObservationAgent -> object : UnifiedPlanetWarsAgent {
                override fun getAgentType() = raw.getAgentType()
                override fun prepareToPlayAs(player: Player, params: GameParams, opponent: String?) =
                    raw.prepareToPlayAs(player, params, opponent)
                override fun getAction(observation: Observation) = raw.getAction(observation)
                override fun processGameOver(finalState: GameState) = raw.processGameOver(finalState)
            }
            is PartialObservationAgent -> object : UnifiedPlanetWarsAgent {
                override fun getAgentType() = raw.getAgentType()
                override fun prepareToPlayAs(player: Player, params: GameParams, opponent: String?): String {
                    raw.prepareToPlayAs(player, params)
                    return raw.getAgentType()
                }
                override fun getAction(observation: Observation) = raw.getAction(observation)
                override fun processGameOver(finalState: GameState) = raw.processGameOver(finalState)
            }
            else -> error("Unsupported guide agent: $className")
        }
    }
}
