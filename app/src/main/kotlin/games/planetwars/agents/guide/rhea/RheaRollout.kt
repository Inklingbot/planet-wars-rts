package games.planetwars.agents.guide.rhea

import games.planetwars.agents.Action
import games.planetwars.core.*

/** Action semantics and isolated rollouts for the imported optimized RHEA bot. */
internal object RheaRollout {
    fun decode(state: GameState, player: Player, from: Float, to: Float): Action {
        require(from.isFinite() && to.isFinite()) { "RHEA genes must be finite" }
        val sources = state.planets.filter { it.owner == player && it.transporter == null }
        val targets = state.planets.filter { it.owner != player }
        if (sources.isEmpty() || targets.isEmpty()) return Action.doNothing()
        val source = sources[(from * sources.size).toInt().coerceIn(0, sources.lastIndex)]
        val target = targets[(to * targets.size).toInt().coerceIn(0, targets.lastIndex)]
        if (source.nShips < 1.0) return Action.doNothing()
        return Action(player, source.id, target.id, (source.nShips * 0.5).coerceAtLeast(1.0))
    }

    fun simulate(initial: GameState, params: GameParams, player: Player, sequence: FloatArray): GameState {
        require(sequence.size % 2 == 0) { "Each RHEA action needs a source and target gene" }
        val model = ForwardModel(initial.deepCopy(), params)
        var index = 0
        while (index < sequence.size && !model.isTerminal()) {
            val action = decode(model.state, player, sequence[index], sequence[index + 1])
            model.step(mapOf(player to action, player.opponent() to Action.doNothing()))
            index += 2
        }
        return model.state
    }

    fun score(initial: GameState, params: GameParams, player: Player, sequence: FloatArray): Double {
        val finalState = simulate(initial, params, player, sequence)
        return finalState.planets.filter { it.owner == player }.sumOf { it.nShips } -
            finalState.planets.filter { it.owner == player.opponent() }.sumOf { it.nShips }
    }
}
