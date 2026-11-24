package games.planetwars.runners

import games.planetwars.agents.Action
import games.planetwars.agents.guide.GuideAgentCatalog
import games.planetwars.core.*
import kotlinx.serialization.json.*
import java.io.File
import kotlin.system.exitProcess

/** Short real forward-model games for one/all guide agents, with JSON results. */
fun main(args: Array<String>) {
    if (args.contains("--list")) {
        println(GuideAgentCatalog.ids.joinToString("\n"))
        return
    }
    fun option(key: String, default: String): String = args.indexOf(key).let {
        if (it >= 0) args.getOrElse(it + 1) { error("Missing value for $key") } else default
    }
    val ids = option("--agent", "all").let { if (it == "all") GuideAgentCatalog.ids else setOf(it) }
    val ticks = option("--ticks", "12").toInt()
    require(ticks > 0)
    val results = ids.map { id ->
        var calls = 0
        var invalid = 0
        var launches = 0
        val rejections = mutableListOf<JsonObject>()
        val start = System.nanoTime()
        var failure: String? = null
        try {
            val agent = GuideAgentCatalog.create(id)
            // Reuse the instance to exercise lifecycle reset and player switching.
            for (player in listOf(Player.Player1, Player.Player2)) {
                val params = GameParams(numPlanets = 6, maxTicks = 1000)
                agent.prepareToPlayAs(player, params, "guide-smoke")
                val state = GameStateFactory(params, 2026L + player.ordinal).createGame()
                state.planets.forEach { it.nShips = if (it.owner == player) 150.0 else if (it.owner == Player.Neutral) 4.0 else 30.0 }
                val model = ForwardModel(state, params) { event ->
                    invalid++
                    val source = state.planets.getOrNull(event.action.sourcePlanetId)
                    rejections.add(buildJsonObject {
                        put("tick", event.gameTick)
                        put("player", event.player.name)
                        put("observation", if (player == Player.Player1) "full" else "partial")
                        put("reason", event.reason)
                        put("action", Json.encodeToJsonElement(Action.serializer(), event.action))
                        source?.let {
                            put("sourceOwner", it.owner.name)
                            put("sourceShips", it.nShips)
                            put("sourceTransporterActive", it.transporter != null)
                            it.transporter?.let { fleet ->
                                put("activeFleetOwner", fleet.owner.name)
                                put("activeFleetDestination", fleet.destinationIndex)
                            }
                        }
                    })
                }
                repeat(ticks) {
                    val observers = if (player == Player.Player1) setOf(Player.Player1, Player.Player2, Player.Neutral) else setOf(player)
                    val observation = ObservationFactory.create(state, observers)
                    val before = state.deepCopy()
                    val action = agent.getAction(observation)
                    check(state == before) { "Agent changed the live game state" }
                    check(action.numShips.isFinite()) { "Non-finite action" }
                    calls++
                    val previousActions = ForwardModel.nActions
                    val enemyAction = if (state.gameTick == 0) {
                        val enemy = state.planets.first { it.owner == player.opponent() }
                        val target = state.planets.first { it.owner == player }
                        Action(player.opponent(), enemy.id, target.id, 10.0)
                    } else Action.doNothing()
                    model.step(mapOf(player to action, player.opponent() to enemyAction))
                    launches += ForwardModel.nActions - previousActions - if (enemyAction != Action.DO_NOTHING) 1 else 0
                    check(state.planets.all { it.nShips.isFinite() && it.nShips >= 0.0 })
                }
                // Exercise phase gates separately from the short game.
                for (phase in listOf(350, 850)) {
                    val copy = state.deepCopy()
                    copy.gameTick = phase
                    val action = agent.getAction(ObservationFactory.create(copy, setOf(player)))
                    check(action.numShips.isFinite())
                    calls++
                }
                agent.processGameOver(state.deepCopy())
            }
        } catch (e: Throwable) {
            failure = "${e::class.simpleName}: ${e.message}"
            e.printStackTrace()
        }
        buildJsonObject {
            put("id", id)
            put("status", if (failure == null) "passed" else "failed")
            put("calls", calls)
            put("launches", launches)
            put("rejectedOrders", invalid)
            put("rejectionReasons", buildJsonObject {
                rejections.groupingBy { it.getValue("reason").jsonPrimitive.content }.eachCount().forEach { (reason, count) -> put(reason, count) }
            })
            put("rejections", JsonArray(rejections))
            put("seconds", (System.nanoTime() - start) / 1e9)
            failure?.let { put("error", it) }
        }.also { println(it) }
    }
    val report = File(option("--report", "build/guide-smoke-jvm.json"))
    report.parentFile?.mkdirs()
    report.writeText(Json { prettyPrint = true }.encodeToString(JsonArray.serializer(), JsonArray(results)))
    if (results.any { it["status"]?.jsonPrimitive?.content == "failed" }) exitProcess(1)
}
