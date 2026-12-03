package games.planetwars.agents

import games.planetwars.agents.imported.aerika007.optimized_rhea.RHEAAgent
import games.planetwars.core.*
import org.junit.jupiter.api.Test
import util.Vec2d
import kotlin.test.*

class GuideAgentLegalityTest {
    private fun actionFor(ships: Double): Pair<GameState, Action> {
        val params = GameParams(numPlanets = 2)
        val state = GameState(listOf(
            Planet(Player.Player1, ships, Vec2d(50.0, 50.0), 0.0, 1.0, id = 0),
            Planet(Player.Player2, 10.0, Vec2d(150.0, 50.0), 0.0, 1.0, id = 1),
        ))
        val agent = RHEAAgent(sequenceLength = 3, generations = 0, useShiftBuffer = false)
        agent.prepareToPlayAs(Player.Player1, params)
        return state to agent.getAction(state)
    }

    @Test
    fun `optimized rhea waits when selected source has less than one ship`() {
        for (ships in listOf(0.0, 0.4, 0.999)) {
            val (_, action) = actionFor(ships)
            assertEquals(Action.doNothing(), action, "source has $ships ships")
        }
    }

    @Test
    fun `optimized rhea launch remains affordable at and above one ship`() {
        for (ships in listOf(1.0, 1.5, 2.0, 2.5)) {
            val (state, action) = actionFor(ships)
            assertNotEquals(Action.doNothing(), action)
            assertEquals(maxOf(ships * 0.5, 1.0), action.numShips)
            val rejected = mutableListOf<FailedActionEvent>()
            ForwardModel(state, GameParams(numPlanets = 2)) { rejected.add(it) }
                .step(mapOf(Player.Player1 to action))
            assertTrue(rejected.isEmpty(), "source has $ships ships: $rejected")
        }
    }
}
