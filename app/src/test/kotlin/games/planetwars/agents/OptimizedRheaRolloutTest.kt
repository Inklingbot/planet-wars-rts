package games.planetwars.agents

import games.planetwars.agents.guide.rhea.RheaRollout
import games.planetwars.agents.imported.aerika007.optimized_rhea.RHEAAgent
import games.planetwars.core.*
import org.junit.jupiter.api.Test
import util.Vec2d
import kotlin.random.Random
import kotlin.test.*

class OptimizedRheaRolloutTest {
    private fun planet(id: Int, owner: Player, ships: Double, x: Double, growth: Double = 0.0) =
        Planet(owner, ships, Vec2d(x, 0.0), growth, 1.0, id = id)

    private fun busySourceState() = GameState(listOf(
        planet(0, Player.Player1, 8.0, 0.0),
        planet(1, Player.Player1, 20.0, 30.0),
        planet(2, Player.Player2, 3.0, 300.0),
        planet(3, Player.Player2, 4.0, 350.0),
    ))

    private fun captureState() = GameState(listOf(
        planet(0, Player.Player1, 10.0, 0.0),
        planet(1, Player.Neutral, 1.0, 3.0),
        planet(2, Player.Player2, 20.0, 100.0),
    ))

    @Test
    fun `rollout decodes subsequent moves using current transporter availability`() {
        val initial = busySourceState()
        val before = initial.deepCopy()
        val params = GameParams(numPlanets = 4, transporterSpeed = 1.0)
        val reference = ForwardModel(initial.deepCopy(), params)
        reference.step(mapOf(Player.Player1 to Action(Player.Player1, 0, 2, 4.0)))
        reference.step(mapOf(Player.Player1 to Action(Player.Player1, 1, 2, 10.0)))

        val result = RheaRollout.simulate(initial, params, Player.Player1, floatArrayOf(0f, 0f, 0f, 0f))

        assertEquals(reference.state, result)
        assertEquals(4.0, result.planets[0].transporter?.nShips)
        assertEquals(10.0, result.planets[1].transporter?.nShips)
        assertEquals(before, initial)
    }

    @Test
    fun `a captured planet joins the source pool and leaves the target pool`() {
        val initial = captureState()
        val params = GameParams(numPlanets = 3, transporterSpeed = 3.0)
        val reference = ForwardModel(initial.deepCopy(), params)
        reference.step(mapOf(Player.Player1 to Action(Player.Player1, 0, 1, 5.0)))
        reference.step(emptyMap())
        assertEquals(Player.Player1, reference.state.planets[1].owner)
        reference.step(mapOf(Player.Player1 to Action(Player.Player1, 1, 2, 2.0)))

        val sequence = floatArrayOf(0f, 0f, 0f, 0f, 0.9f, 0f)
        val result = RheaRollout.simulate(initial, params, Player.Player1, sequence)

        assertEquals(reference.state, result)
        assertEquals(2, result.planets[1].transporter?.destinationIndex)
        assertEquals(Player.Neutral, initial.planets[1].owner)
    }

    @Test
    fun `agent evaluation honors match speed and tick limit`() {
        val state = busySourceState()
        val params = GameParams(numPlanets = 4, transporterSpeed = 7.0, maxTicks = 0)
        val sequence = floatArrayOf(0f, 0f, 0f, 0f, 0f, 0f)
        val reference = ForwardModel(state.deepCopy(), params)
        reference.step(mapOf(Player.Player1 to Action(Player.Player1, 0, 2, 4.0)))
        val agent = RHEAAgent()
        agent.prepareToPlayAs(Player.Player1, params)

        val result = RheaRollout.simulate(state, params, Player.Player1, sequence)

        assertEquals(reference.state, result)
        assertEquals(1, result.gameTick)
        assertEquals(7.0, result.planets[0].transporter?.s?.x)
        // 4 + 20 friendly ships, minus 3 + 4 enemy ships. All genes are zero: no bonus.
        assertEquals(17.0, agent.evaluateFloatSequence(sequence, state))
    }

    @Test
    fun `decoder uses truncation consistently and clamps boundary genes`() {
        val state = GameState((0..3).map { planet(it, Player.Player1, 10.0, it * 10.0) } +
            listOf(planet(4, Player.Player2, 10.0, 100.0), planet(5, Player.Player2, 10.0, 110.0)))
        assertEquals(Action(Player.Player1, 1, 5, 5.0), RheaRollout.decode(state, Player.Player1, 0.4f, 0.9f))
        assertEquals(Action(Player.Player1, 3, 5, 5.0), RheaRollout.decode(state, Player.Player1, 1f, 1f))
        assertEquals(Action(Player.Player1, 0, 4, 5.0), RheaRollout.decode(state, Player.Player1, 0f, 0f))
    }

    @Test
    fun `parallel and repeated candidate evaluations have independent states`() {
        val initial = captureState()
        val before = initial.deepCopy()
        val params = GameParams(numPlanets = 3)
        val candidates = List(32) { i ->
            if (i % 2 == 0) floatArrayOf(0f, 0f, 0f, 0f, 0.9f, 0f)
            else floatArrayOf(0f, 0.9f, 0f, 0f, 0f, 0f)
        }
        val expected = candidates.map { RheaRollout.simulate(initial, params, Player.Player1, it) }
        val parallel = candidates.parallelStream().map { RheaRollout.simulate(initial, params, Player.Player1, it) }.toList()
        assertEquals(expected, parallel)
        assertEquals(expected, candidates.map { RheaRollout.simulate(initial, params, Player.Player1, it) })
        assertEquals(before, initial)
    }

    @Test
    fun `search saves the improved winner and returns its decoded action`() {
        val initial = GameState(listOf(
            planet(0, Player.Player1, 100.0, 0.0),
            planet(1, Player.Neutral, 0.0, 100.0),
            planet(2, Player.Player2, 1.0, 3.0, growth = 1.0),
        ))
        val before = initial.deepCopy()
        val agent = RHEAAgent(sequenceLength = 3, populationSize = 16, generations = 1,
            initialMutationRate = 1.0, eliteCount = 1, useParallelEval = false)
        agent.random = Random(42)
        agent.prepareToPlayAs(Player.Player1, GameParams(numPlanets = 3))

        val action = agent.getAction(initial)
        val saved = assertNotNull(agent.bestSolution)

        // The greedy seed attacks the distant empty neutral. Search must prefer the nearby enemy.
        assertEquals(2, action.destinationPlanetId)
        assertEquals(action, RheaRollout.decode(initial, Player.Player1, saved[0], saved[1]))
        assertEquals(before, initial)
    }

    @Test
    fun `the next turn shifts the saved sequence without mutating the old buffer`() {
        val agent = RHEAAgent(sequenceLength = 3, generations = 0, initialMutationRate = 0.0)
        agent.random = Random(42)
        agent.prepareToPlayAs(Player.Player1, GameParams(numPlanets = 4))
        val state = busySourceState()
        agent.getAction(state)
        val first = assertNotNull(agent.bestSolution)
        val snapshot = first.copyOf()
        agent.getAction(state)
        val second = assertNotNull(agent.bestSolution)
        assertContentEquals(snapshot.drop(2).toFloatArray(), second.take(4).toFloatArray())
        assertContentEquals(snapshot, first)
        assertNotSame(first, second)
    }

    @Test
    fun `preparing a new game clears the sequence and restores mutation rate`() {
        val agent = RHEAAgent(sequenceLength = 3, populationSize = 4, generations = 1,
            initialMutationRate = 0.25, eliteCount = 1, useParallelEval = false)
        val params = GameParams(numPlanets = 4)
        agent.prepareToPlayAs(Player.Player1, params)
        agent.getAction(busySourceState())
        assertNotNull(agent.bestSolution)
        assertTrue(agent.mutationRate < 0.25)
        agent.prepareToPlayAs(Player.Player2, params)
        assertNull(agent.bestSolution)
        assertEquals(0.25, agent.mutationRate)
    }

    @Test
    fun `seeded serial and parallel searches choose the same action and winner`() {
        fun agent(parallel: Boolean) = RHEAAgent(sequenceLength = 4, populationSize = 8, generations = 2,
            eliteCount = 2, useParallelEval = parallel).apply {
            random = Random(24)
            prepareToPlayAs(Player.Player1, GameParams(numPlanets = 3))
        }
        val serial = agent(false)
        val parallel = agent(true)
        val state = captureState()
        assertEquals(serial.getAction(state), parallel.getAction(state))
        assertContentEquals(serial.bestSolution, parallel.bestSolution)
    }
}
