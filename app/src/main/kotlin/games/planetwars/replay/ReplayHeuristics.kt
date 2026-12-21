package games.planetwars.replay

import games.planetwars.scoring.ScoreConnection
import kotlinx.serialization.json.*

data class ReplayHeuristic(val id: String, val label: String, val slot: String, val document: ReplayDocument) {
    val key get() = "$id:${document.evaluation.metadata?.get("configHash")}:$slot"
    override fun toString() = label

    companion object {
        fun recorded(document: ReplayDocument): List<ReplayHeuristic> = document.evaluation.metadata
            ?.get("evaluators")?.jsonObject?.map { (slot, definition) ->
                ReplayHeuristic("recorded-$slot", "Recorded: " + definition.jsonObject.getValue("label").jsonPrimitive.content,
                    slot, document)
            } ?: emptyList()

        fun available(document: ReplayDocument, connection: ScoreConnection): List<ReplayHeuristic> =
            connection.exchange(buildJsonObject { put("type", "catalog") }).getValue("profiles").jsonArray.map {
                val profile = it.jsonObject
                ReplayHeuristic(profile.getValue("id").jsonPrimitive.content, profile.getValue("label").jsonPrimitive.content,
                    "A", document.forHeuristic(profile.getValue("metadata").jsonObject))
            } + recorded(document)
    }
}
