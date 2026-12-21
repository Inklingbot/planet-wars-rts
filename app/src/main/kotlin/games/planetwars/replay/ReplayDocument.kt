package games.planetwars.replay

import games.planetwars.agents.Action
import games.planetwars.core.*
import kotlinx.serialization.json.*
import java.io.File
import java.security.MessageDigest

/** Actions belong to the transition INTO this snapshot, never to the next tick. */
data class ReplayFrame(val state: GameState, val actions: Map<Player, Action>? = null)

data class ReplayEvaluation(val metadata: JsonObject?, val scores: Map<Int, JsonObject>) {
    fun label(slot: String): String = metadata?.get("evaluators")?.jsonObject?.get(slot)
        ?.jsonObject?.get("label")?.jsonPrimitive?.content ?: "Heuristic $slot"

    fun value(tick: Int, player: Player, slot: String): Double? =
        scores[tick]?.get(player.name)?.jsonObject?.get(slot)?.jsonPrimitive?.doubleOrNull

    fun advantage(tick: Int, slot: String): Double? {
        val red = value(tick, Player.Player1, slot) ?: return null
        val blue = value(tick, Player.Player2, slot) ?: return null
        return red - blue
    }
}

data class ReplayDocument(
    val source: File,
    val digest: String,
    val params: GameParams,
    val frames: List<ReplayFrame>,
    val players: Map<String, String>,
    val evaluation: ReplayEvaluation,
    val notice: String = "",
    val evaluationKey: String? = null,
) {
    init { require(evaluationKey == null || evaluationKey.matches(Regex("[A-Za-z0-9_-]{1,80}"))) }
    val cacheFile get() = File(source.parentFile, if (evaluationKey == null) source.name + ".scores.json" else
        source.nameWithoutExtension.take(80) + ".${digest.take(16)}.heuristic-$evaluationKey.scores.json")

    fun forHeuristic(metadata: JsonObject): ReplayDocument = loadCache(copy(
        evaluation = ReplayEvaluation(metadata, emptyMap()),
        evaluationKey = metadata.getValue("configHash").jsonPrimitive.content.take(24),
    ))

    companion object {
        private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }

        fun load(file: File): ReplayDocument {
            val bytes = file.readBytes()
            val digest = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
            val text = bytes.toString(Charsets.UTF_8).removePrefix("\uFEFF").trim()
            require(text.isNotEmpty()) { "Replay is empty" }
            val whole = runCatching { json.parseToJsonElement(text).jsonObject }.getOrNull()
            val document = if (whole?.containsKey("initialState") == true) {
                require(whole["schemaVersion"]?.jsonPrimitive?.int == 1) { "Unsupported replay version" }
                val frames = mutableListOf(ReplayFrame(state(whole.getValue("initialState"))))
                whole.getValue("ticks").jsonArray.forEach { entry ->
                    val row = entry.jsonObject
                    require(row.getValue("tick").jsonPrimitive.int == frames.last().state.gameTick) {
                        "Action tick does not match preceding snapshot"
                    }
                    frames.add(ReplayFrame(state(row.getValue("state")), actions(row["actions"])))
                }
                ReplayDocument(file, digest, params(whole.getValue("params")), frames,
                    names(whole["agents"]), ReplayEvaluation(null, emptyMap()))
            } else {
                val rows = text.lineSequence().filter(String::isNotBlank).mapIndexed { index, line ->
                    try { json.parseToJsonElement(line).jsonObject }
                    catch (error: Exception) { throw IllegalArgumentException("Invalid history line ${index + 1}", error) }
                }.toList()
                val start = rows.singleOrNull { it["event"]?.jsonPrimitive?.content == "game_start" }
                    ?: error("History must contain one game_start record")
                require(start["schemaVersion"]?.jsonPrimitive?.int == 1) { "Unsupported history version" }
                val id = start.getValue("gameId")
                require(rows.all { it["gameId"] == id }) { "History mixes different games" }
                var metadata: JsonObject? = null
                rows.filter { it["event"]?.jsonPrimitive?.content == "metadata" }.forEach {
                    val next = it.getValue("metadata").jsonObject
                    require(metadata == null || metadata?.get("configHash") == next["configHash"]) {
                        "History mixes evaluator configurations"
                    }
                    metadata = next
                }
                val frames = rows.filter { it["event"]?.jsonPrimitive?.content == "tick" }.map {
                    val snapshot = state(it.getValue("state"))
                    require(it.getValue("tick").jsonPrimitive.int == snapshot.gameTick) { "Snapshot tick mismatch" }
                    if (it.containsKey("actions")) require(it["actionTick"]?.jsonPrimitive?.int == snapshot.gameTick - 1) {
                        "Recorded action tick mismatch"
                    }
                    ReplayFrame(snapshot, actions(it["actions"]))
                }
                val scores = rows.filter { it["event"]?.jsonPrimitive?.content == "scores" }.associate {
                    require(metadata != null && it["configHash"] == metadata?.get("configHash")) {
                        "Scores do not match evaluator metadata"
                    }
                    it.getValue("tick").jsonPrimitive.int to checkedScores(it.getValue("scores"))
                }
                ReplayDocument(file, digest, params(start.getValue("params")), frames,
                    names(start["players"]), ReplayEvaluation(metadata, scores),
                    if (rows.none { it["event"]?.jsonPrimitive?.content == "game_end" }) "Partial game" else "")
            }
            require(document.frames.isNotEmpty()) { "Replay contains no snapshots" }
            document.frames.zipWithNext().forEach { (before, after) ->
                require(after.state.gameTick == before.state.gameTick + 1) { "Replay has missing or unordered ticks" }
            }
            require(document.params.width > 0 && document.params.height > 0) { "Invalid board dimensions" }
            val ticks = document.frames.map { it.state.gameTick }.toSet()
            require(document.evaluation.scores.keys.all { it in ticks }) { "Score refers to an absent snapshot" }
            return loadCache(document)
        }

        private fun loadCache(document: ReplayDocument): ReplayDocument {
            if (!document.cacheFile.exists()) return document
            return try {
                val cache = json.parseToJsonElement(document.cacheFile.readText()).jsonObject
                require(cache["schemaVersion"]?.jsonPrimitive?.int == 1 &&
                    cache["sourceDigest"]?.jsonPrimitive?.content == document.digest) { "Replay changed" }
                val metadata = cache.getValue("metadata").jsonObject
                require(document.evaluation.metadata == null ||
                    document.evaluation.metadata["configHash"] == metadata["configHash"]) { "Evaluator mismatch" }
                val scores = cache.getValue("scores").jsonObject.mapKeys { it.key.toInt() }
                    .mapValues { checkedScores(it.value) }
                val ticks = document.frames.map { it.state.gameTick }.toSet()
                require(scores.keys.all { it in ticks }) { "Cache tick mismatch" }
                document.copy(evaluation = ReplayEvaluation(metadata, scores + document.evaluation.scores))
            } catch (_: Exception) {
                document.copy(notice = listOf(document.notice, "Ignored outdated or invalid score cache").filter(String::isNotEmpty).joinToString("; "))
            }
        }

        fun checkedScores(value: JsonElement): JsonObject = value.jsonObject.also { scores ->
            for (player in listOf("Player1", "Player2")) for (slot in listOf("A", "B")) {
                val number = scores.getValue(player).jsonObject.getValue(slot).jsonPrimitive.double
                require(number.isFinite() && number in 0.0..1.0) { "Invalid heuristic score" }
            }
        }

        private fun state(value: JsonElement) = json.decodeFromJsonElement(GameState.serializer(), value)
        private fun params(value: JsonElement) = json.decodeFromJsonElement(GameParams.serializer(), value)
        private fun names(value: JsonElement?) = value?.jsonObject?.mapValues { it.value.jsonPrimitive.content } ?: emptyMap()
        private fun actions(value: JsonElement?): Map<Player, Action>? = value?.jsonObject?.map { (key, action) ->
            Player.valueOf(key) to json.decodeFromJsonElement(Action.serializer(), action)
        }?.toMap()?.also {
            require(it.keys == setOf(Player.Player1, Player.Player2)) { "Both simultaneous actions must be recorded" }
        }
    }
}

/** Selection owns only an index; navigation never runs the simulation or an agent. */
class ReplayCursor(val document: ReplayDocument) {
    var index: Int = 0
        private set
    val frame get() = document.frames[index]
    fun seek(index: Int) { this.index = index.coerceIn(0, document.frames.lastIndex) }
    fun step(delta: Int) = seek(index + delta)
    fun seekTick(tick: Int) = seek(tick - document.frames.first().state.gameTick)
}
