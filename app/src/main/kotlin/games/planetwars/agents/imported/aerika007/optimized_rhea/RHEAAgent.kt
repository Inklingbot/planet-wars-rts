// Imported from aerika007/planet-wars-rts@f0fa14d736220c9a3a2f73c273223539176aec4e; original: third_party/guide_agents/aerika007/f0fa14d7/app/src/main/kotlin/games/planetwars/agents/random/RHEAAgent.kt

package games.planetwars.agents.imported.aerika007.optimized_rhea

import games.planetwars.agents.Action
import games.planetwars.agents.PlanetWarsPlayer
import games.planetwars.agents.guide.rhea.RheaRollout
import games.planetwars.core.*
import kotlin.random.Random

class RHEAAgent(
    private val sequenceLength: Int = 200,
    private val populationSize: Int = 80,
    private val generations: Int = 50,
    private val initialMutationRate: Double = 0.25,
    private val eliteCount: Int = 8,
    private val useShiftBuffer: Boolean = true,
    private val useParallelEval: Boolean = true
) : PlanetWarsPlayer() {

    internal var bestSolution: FloatArray? = null
        private set
    internal var mutationRate: Double = initialMutationRate
        private set
    private val epsilon = 1e-7f
    internal var random: Random = Random.Default

    init {
        require(sequenceLength > 0)
        require(populationSize >= 2)
        require(generations >= 0)
        require(eliteCount in 1..populationSize)
        require(initialMutationRate in 0.0..1.0)
    }

    override fun prepareToPlayAs(player: Player, params: GameParams, opponent: String?): String {
        bestSolution = null
        mutationRate = initialMutationRate
        return super.prepareToPlayAs(player, params, opponent)
    }

    override fun getAction(gameState: GameState): Action {
        val myPlanets = gameState.planets.filter { it.owner == player && it.transporter == null }
        val targetPlanets = gameState.planets.filter { it.owner != player }

        if (myPlanets.isEmpty() || targetPlanets.isEmpty()) return Action.doNothing()

        // Seed/shift the solution
        bestSolution = when {
            bestSolution == null || !useShiftBuffer -> smartSeedSequence(myPlanets, targetPlanets, sequenceLength)
            else -> shiftAndMutate(bestSolution!!, mutationRate)
        }

        var topSolution = bestSolution!!

        // Main evolutionary loop
        repeat(generations) {
            val population = Array(populationSize) { mutateFloatSequence(topSolution, mutationRate) }
            // Elitism: include previous best & a greedy seed
            population[0] = topSolution
            population[1] = smartSeedSequence(myPlanets, targetPlanets, sequenceLength)
            // Optionally: parallel evaluation
            val evaluated = if (useParallelEval) {
                population.asList().parallelStream().map { it to evaluateFloatSequence(it, gameState.deepCopy()) }.toList()
            } else {
                population.map { it to evaluateFloatSequence(it, gameState.deepCopy()) }
            }
            val sorted = evaluated.sortedByDescending { it.second }
            val elites = sorted.take(eliteCount).map { it.first.copyOf() }
            topSolution = elites.first()
            // Adaptive mutation: reduce as we converge
            mutationRate = (mutationRate * 0.98).coerceAtLeast(0.05)
        }

        bestSolution = topSolution.copyOf()
        return RheaRollout.decode(gameState, player, topSolution[0], topSolution[1])
    }

    private fun randomFloatSequence(length: Int): FloatArray = FloatArray(length) { random.nextFloat() }

    private fun mutateFloatSequence(seq: FloatArray, mutRate: Double): FloatArray {
        val out = FloatArray(seq.size)
        for (i in seq.indices) {
            out[i] = if (random.nextDouble() < mutRate) random.nextFloat() else seq[i]
        }
        return out
    }

    private fun shiftAndMutate(seq: FloatArray, mutRate: Double): FloatArray {
        val shifted = FloatArray(seq.size)
        // Shift the sequence, but keep the last two random
        for (i in 0 until seq.size - 2) {
            shifted[i] = seq[i + 2]
        }
        shifted[seq.size - 2] = random.nextFloat()
        shifted[seq.size - 1] = random.nextFloat()
        // Mutate
        for (i in shifted.indices) {
            if (random.nextDouble() < mutRate) shifted[i] = random.nextFloat()
        }
        return shifted
    }

    private fun smartSeedSequence(myPlanets: List<Planet>, targetPlanets: List<Planet>, length: Int): FloatArray {
        val fromIndex = myPlanets.indexOf(myPlanets.maxByOrNull { it.nShips } ?: myPlanets.random(random))
        val toIndex = targetPlanets.indexOf(targetPlanets.minByOrNull { it.nShips } ?: targetPlanets.random(random))
        val arr = FloatArray(length * 2)
        for (i in arr.indices step 2) {
            arr[i] = fromIndex / myPlanets.size.toFloat() + epsilon // avoid exact 0/1
            arr[i + 1] = toIndex / targetPlanets.size.toFloat() + epsilon
        }
        // Some diversity: sprinkle in some randomness in the last third
        for (i in arr.size * 2 / 3 until arr.size) {
            arr[i] = random.nextFloat()
        }
        return arr
    }

    internal fun evaluateFloatSequence(seq: FloatArray, state: GameState): Double {
        // Encourage planet ownership and penalize inaction
        return RheaRollout.score(state, params, player, seq) + 0.01 * seq.count { it > 0.5 }
    }

    override fun getAgentType(): String = "RHEA Agent (Optimized)"
}

fun main() {
    val agent = RHEAAgent()
    agent.prepareToPlayAs(Player.Player1, GameParams())
    val gameState = GameStateFactory(GameParams()).createGame()
    val action = agent.getAction(gameState)
    println(action)
}

