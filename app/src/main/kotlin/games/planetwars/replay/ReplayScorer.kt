package games.planetwars.replay

import games.planetwars.core.GameParams
import games.planetwars.core.GameState
import games.planetwars.scoring.ScoreConnection
import kotlinx.serialization.json.*
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.UUID

/** Called on a worker. Score caches never change the replay, and pin one evaluator configuration. */
object ReplayScorer {
    fun calculate(
        document: ReplayDocument,
        connection: ScoreConnection,
        cancelled: () -> Boolean = { false },
        progress: (ReplayEvaluation) -> Unit = {},
    ): ReplayEvaluation {
        val metadata = connection.exchange(buildJsonObject { put("type", "describe") }).getValue("metadata").jsonObject
        val hash = metadata.getValue("configHash")
        require(document.evaluation.metadata == null || document.evaluation.metadata["configHash"] == hash) {
            "Scoring settings differ from this replay. Restore its recorded evaluator settings before calculating missing scores."
        }
        val scores = document.evaluation.scores.toMutableMap()
        val gameId = UUID.randomUUID().toString()
        val json = Json { encodeDefaults = true }
        try {
            for (frame in document.frames) {
                if (cancelled() || Thread.currentThread().isInterrupted) break
                val tick = frame.state.gameTick
                if (tick in scores) continue
                val requestId = UUID.randomUUID().toString()
                val response = connection.exchange(buildJsonObject {
                    put("type", "score"); put("gameId", gameId); put("requestId", requestId)
                    put("tick", tick); put("configHash", hash)
                    put("params", json.encodeToJsonElement(GameParams.serializer(), document.params))
                    put("state", json.encodeToJsonElement(GameState.serializer(), frame.state))
                })
                require(response["gameId"]?.jsonPrimitive?.content == gameId &&
                    response["requestId"]?.jsonPrimitive?.content == requestId &&
                    response["tick"]?.jsonPrimitive?.int == tick && response["configHash"] == hash) {
                    "Scorer returned a mismatched position or configuration"
                }
                scores[tick] = ReplayDocument.checkedScores(response.getValue("scores"))
                progress(ReplayEvaluation(metadata, scores.toMap()))
            }
        } finally {
            if (scores.isNotEmpty()) {
                val cache = buildJsonObject {
                    put("schemaVersion", 1); put("sourceDigest", document.digest); put("metadata", metadata)
                    put("scores", buildJsonObject { scores.forEach { (tick, value) -> put(tick.toString(), value) } })
                }
                val target = document.cacheFile.toPath().toAbsolutePath()
                val temporary = Files.createTempFile(target.parent, ".replay-scores-", ".tmp")
                try {
                    Files.writeString(temporary, cache.toString())
                    Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING)
                } finally { Files.deleteIfExists(temporary) }
            }
        }
        return ReplayEvaluation(metadata, scores.toMap())
    }
}
