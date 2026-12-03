package games.planetwars.runners

import games.planetwars.agents.*
import games.planetwars.agents.guide.GuideAgentCatalog
import games.planetwars.core.*
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.*
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.*
import java.util.zip.GZIPOutputStream
import kotlin.system.exitProcess

/** One disposable game process. The Python supervisor owns scheduling and publication. */
fun main(args: Array<String>) {
    if (args.contentEquals(arrayOf("--list"))) {
        println(GuideAgentCatalog.ids.joinToString("\n"))
        return
    }
    val json = Json { prettyPrint = false }
    val spec = json.parseToJsonElement(File(args[0]).readText()).jsonObject
    val game = spec.getValue("game").jsonObject
    val settings = spec.getValue("settings").jsonObject
    fun setting(name: String) = settings.getValue(name).jsonPrimitive
    val ids = listOf(game.getValue("p1").jsonPrimitive.content, game.getValue("p2").jsonPrimitive.content)
    val players = listOf(Player.Player1, Player.Player2)
    val params = GameParams(numPlanets = setting("planets").int, maxTicks = setting("maxTicks").int)
    val seed = game.getValue("seed").jsonPrimitive.long
    val state = GameStateFactory(params, seed).createGame()
    val initial = json.encodeToString(state)
    val initialHash = MessageDigest.getInstance("SHA-256").digest(initial.toByteArray()).joinToString("") { "%02x".format(it) }
    val rejected = IntArray(2)
    val calls = IntArray(2)
    val millis = DoubleArray(2)
    val rejectionReasons = mutableMapOf<String, Int>()
    val remotes = mutableListOf<RemoteAgent>()
    val agents = mutableListOf<UnifiedPlanetWarsAgent>()
    val hooks = mutableListOf<String>()
    val executor = Executors.newSingleThreadExecutor { r -> Thread(r, "bot-call").apply { isDaemon = true } }
    val start = System.nanoTime()
    var status = "completed"
    var reason = ""
    var fault: Int? = null
    var winner: String? = null
    var phase = "engine"
    val replay = if (setting("replay").boolean) GZIPOutputStream(File("replay.jsonl.gz").outputStream()).bufferedWriter() else null
    fun record(value: JsonObject) { replay?.apply { write(value.toString()); newLine() } }
    class BotFailure(val slot: Int, cause: Throwable) : RuntimeException(cause)
    fun <T> invoke(slot: Int, limit: Long, block: () -> T): T {
        phase = "bot"
        val future = executor.submit(Callable { block() })
        try { return future.get(limit, TimeUnit.MILLISECONDS) }
        catch (e: Exception) { future.cancel(true); throw BotFailure(slot, e.cause ?: e) }
        finally { phase = "engine" }
    }
    val model = ForwardModel(state, params) { event ->
        val slot = players.indexOf(event.player)
        if (slot >= 0) rejected[slot]++
        val key = "${event.player}:${event.reason}"
        rejectionReasons[key] = (rejectionReasons[key] ?: 0) + 1
    }
    try {
        record(buildJsonObject {
            put("type", "initial"); put("game", game); put("manifestHash", spec.getValue("manifestHash"))
            put("params", json.encodeToJsonElement(params)); put("state", json.parseToJsonElement(initial))
        })
        for (slot in 0..1) {
            val agent = invoke(slot, setting("startupMillis").long) {
                val (runtime, id) = ids[slot].split(':', limit = 2)
                when (runtime) {
                    "jvm" -> GuideAgentCatalog.create(id)
                    "python" -> {
                        val port = spec.getValue("ports").jsonObject.getValue(slot.toString()).jsonPrimitive.int
                        RemoteAgent(id, port, requestTimeoutMillis = setting("startupMillis").long,
                            strictResponses = true).also { remotes.add(it) }.asUnified()
                    }
                    else -> error("Unknown runtime $runtime")
                }
            }
            agents.add(agent)
            invoke(slot, setting("startupMillis").long) { agent.prepareToPlayAs(players[slot], params, ids[1 - slot]) }
        }
        while (!model.isTerminal()) {
            val actions = linkedMapOf<Player, Action>()
            for (slot in 0..1) {
                val observers = if (setting("partial").boolean) setOf(players[slot]) else players.toSet() + Player.Neutral
                val observation = ObservationFactory.create(state.deepCopy(), observers)
                val t = System.nanoTime()
                val action = invoke(slot, setting("actionMillis").long) {
                    agents[slot].getAction(observation).also {
                        require(it.numShips.isFinite()) { "Non-finite action" }
                        require(it == Action.DO_NOTHING || it.playerId == players[slot]) { "Wrong action player" }
                    }
                }
                millis[slot] += (System.nanoTime() - t) / 1e6
                calls[slot]++
                actions[players[slot]] = action
            }
            record(buildJsonObject {
                put("type", "actions"); put("tick", state.gameTick)
                put("p1", json.encodeToJsonElement(actions.getValue(Player.Player1)))
                put("p2", json.encodeToJsonElement(actions.getValue(Player.Player2)))
            })
            model.step(actions)
            check(state.planets.all { it.nShips.isFinite() && it.nShips >= 0 }) { "Invalid engine state" }
        }
        winner = players.indexOf(model.getLeader()).takeIf { it >= 0 }?.let { ids[it] }
        reason = if (state.gameTick > params.maxTicks) "tick_limit" else "elimination"
        for (slot in 0..1) {
            try { invoke(slot, setting("startupMillis").long) { agents[slot].processGameOver(state.deepCopy()) } }
            catch (e: BotFailure) { hooks.add("${ids[slot]}: ${e.cause}") }
        }
    } catch (e: BotFailure) {
        status = "forfeit"; fault = e.slot; winner = ids[1 - e.slot]
        reason = "${e.cause?.javaClass?.simpleName}: ${e.cause?.message}"
        e.printStackTrace()
    } catch (e: Throwable) {
        status = "infra_error"; reason = "$phase: ${e.javaClass.simpleName}: ${e.message}"
        e.printStackTrace()
    } finally {
        executor.shutdownNow()
        remotes.forEach { runCatching { it.close() } }
    }
    val result = buildJsonObject {
        put("game", game); put("manifestHash", spec.getValue("manifestHash")); put("status", status)
        put("winner", winner?.let(::JsonPrimitive) ?: JsonNull); put("reason", reason)
        put("faultPlayer", fault?.let { JsonPrimitive(ids[it]) } ?: JsonNull)
        put("ticks", state.gameTick); put("initialStateHash", initialHash)
        put("seconds", (System.nanoTime() - start) / 1e9)
        put("javaVersion", System.getProperty("java.version"))
        put("rejectedOrders", buildJsonObject { ids.indices.forEach { put(ids[it], rejected[it]) } })
        put("rejectionReasons", buildJsonObject { rejectionReasons.forEach { (k, v) -> put(k, v) } })
        put("actionCalls", buildJsonObject { ids.indices.forEach { put(ids[it], calls[it]) } })
        put("actionMillis", buildJsonObject { ids.indices.forEach { put(ids[it], millis[it]) } })
        put("hookErrors", JsonArray(hooks.map(::JsonPrimitive)))
    }
    record(buildJsonObject { put("type", "final"); put("state", json.encodeToJsonElement(state)); put("result", result) })
    replay?.close()
    File(args[1]).writeText(result.toString() + "\n")
    // Exit even if a timed-out bot ignored interruption or created non-daemon threads.
    exitProcess(if (status == "infra_error") 1 else 0)
}
