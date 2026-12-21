package games.planetwars.view

import games.planetwars.agents.Action
import games.planetwars.agents.PlanetWarsPlayer
import games.planetwars.core.*
import games.planetwars.replay.*
import games.planetwars.scoring.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import util.Vec2d
import java.awt.Color
import java.awt.image.BufferedImage
import java.awt.event.MouseEvent
import java.io.File
import java.util.concurrent.TimeUnit
import javax.swing.SwingUtilities
import kotlin.test.*

class ReplayReviewTest {
    @TempDir lateinit var directory: File
    private val json = Json { encodeDefaults = true }
    private fun state(tick: Int = 0) = GameState(listOf(
        Planet(Player.Player1, 20.25, Vec2d(100.0, 100.0), .1, 10.0, id = 0),
        Planet(Player.Player2, 10.0, Vec2d(300.0, 100.0), .1, 10.0, id = 1),
    ), tick)
    private fun scores(red: Double = .7, blue: Double = .4) = buildJsonObject {
        put("Player1", buildJsonObject { put("A", red); put("B", red) })
        put("Player2", buildJsonObject { put("A", blue); put("B", blue) })
    }
    private fun metadata(hash: String = "config-1") = buildJsonObject {
        put("configHash", hash)
        put("evaluators", buildJsonObject {
            for (slot in listOf("A", "B")) put(slot, buildJsonObject { put("label", "Test $slot") })
        })
    }
    private fun replay(): File = File(directory, "game.json").apply {
        writeText(buildJsonObject {
            put("schemaVersion", 1)
            put("params", json.encodeToJsonElement(GameParams.serializer(), GameParams()))
            put("initialState", json.encodeToJsonElement(GameState.serializer(), state()))
            put("ticks", buildJsonArray {
                for (tick in 0..1) add(buildJsonObject {
                    put("tick", tick)
                    put("state", json.encodeToJsonElement(GameState.serializer(), state(tick + 1)))
                    put("actions", buildJsonObject {
                        for (player in listOf(Player.Player1, Player.Player2))
                            put(player.name, json.encodeToJsonElement(Action.serializer(), Action.DO_NOTHING))
                    })
                })
            })
        }.toString())
    }
    private class FakeScorer(val meta: JsonObject, val values: JsonObject, val wrongTick: Boolean = false) : ScoreConnection {
        var calls = 0
        override fun exchange(request: JsonObject): JsonObject {
            if (request["type"]?.jsonPrimitive?.content == "describe") return buildJsonObject { put("metadata", meta) }
            calls++
            return buildJsonObject {
                for (key in listOf("gameId", "requestId", "tick", "configHash")) put(key, request.getValue(key))
                if (wrongTick) put("tick", -1)
                put("scores", values)
            }
        }
        override fun close() {}
    }

    @Test fun `local Python calculation fills scores without a websocket service`() {
        org.junit.jupiter.api.Assumptions.assumeTrue(System.getenv("REPLAY_PYTHON_TESTS") == "true",
            "Set REPLAY_PYTHON_TESTS=true to exercise the local Python worker")
        val source = System.getenv("REPLAY_SOURCE_TEST_FILE")?.let { File(it).copyTo(File(directory, "real-game.jsonl")) }
            ?: replay()
        val document = ReplayDocument.load(source)
        LocalReplayScoreConnection(document.evaluation.metadata).use {
            val result = ReplayScorer.calculate(document, it)
            assertEquals(document.frames.size, result.scores.size)
        }
        val cached = ReplayDocument.load(source)
        assertEquals(document.frames.size, cached.evaluation.scores.size)
        LocalReplayScoreConnection(cached.evaluation.metadata).use {
            assertEquals(cached.evaluation.metadata, it.exchange(buildJsonObject { put("type", "describe") })["metadata"])
        }
    }

    @Test fun `missing Python executable produces an actionable failure`() {
        val error = assertFailsWith<IllegalStateException> {
            LocalReplayScoreConnection(python = File(directory, "nonexistent-python").absolutePath)
        }
        assertTrue(error.message!!.contains("PYTHON_BIN"))
    }

    @Test fun `heuristic caches stay separate and reload without replacing original evaluations`() {
        val source = replay()
        val original = source.readBytes()
        val document = ReplayDocument.load(source)
        val firstMeta = metadata("a".repeat(64))
        val secondMeta = metadata("b".repeat(64))
        val first = document.forHeuristic(firstMeta)
        val second = document.forHeuristic(secondMeta)
        assertNotEquals(first.cacheFile, second.cacheFile)
        ReplayScorer.calculate(first, FakeScorer(firstMeta, scores(.8, .2)))
        ReplayScorer.calculate(second, FakeScorer(secondMeta, scores(.3, .7)))
        assertEquals(.8, document.forHeuristic(firstMeta).evaluation.value(1, Player.Player1, "A"))
        assertEquals(.3, document.forHeuristic(secondMeta).evaluation.value(1, Player.Player1, "A"))
        assertTrue(ReplayDocument.load(source).evaluation.scores.isEmpty())
        assertContentEquals(original, source.readBytes())
        assertFalse(document.cacheFile.exists())
    }

    @Test fun `local catalog offers board strength and evaluates selected profile`() {
        org.junit.jupiter.api.Assumptions.assumeTrue(System.getenv("REPLAY_PYTHON_TESTS") == "true")
        val document = ReplayDocument.load(replay())
        val choices = LocalReplayScoreConnection().use { ReplayHeuristic.available(document, it) }
        assertTrue(choices.any { it.id == "ship_advantage" })
        val board = choices.single { it.id == "board_strength" }
        assertEquals("Board Strength", board.label)
        LocalReplayScoreConnection(board.document.evaluation.metadata).use {
            val evaluated = ReplayScorer.calculate(board.document, it)
            assertEquals(document.frames.size, evaluated.scores.size)
            assertNotNull(evaluated.value(1, Player.Player1, board.slot))
        }
        assertEquals(document.frames.size, document.forHeuristic(board.document.evaluation.metadata!!).evaluation.scores.size)
    }

    @Test fun `snapshot navigation clamps without mutating recorded states`() {
        val document = ReplayDocument.load(replay())
        val cursor = ReplayCursor(document)
        cursor.seekTick(2)
        assertEquals(2, cursor.frame.state.gameTick)
        assertEquals(Action.DO_NOTHING, cursor.frame.actions?.get(Player.Player2))
        cursor.step(-1)
        assertEquals(1, cursor.index)
        cursor.seek(-100)
        assertEquals(0, cursor.index)
        cursor.seek(100)
        assertEquals(2, cursor.index)
        assertEquals(listOf(0, 1, 2), document.frames.map { it.state.gameTick })
        assertEquals(20.25, document.frames.first().state.planets.first().nShips)
    }

    @Test fun `human recording preserves simultaneous actions and fractional ships`() {
        val telemetry = ComparisonTelemetry(connectionFactory = { error("offline") }, logDirectory = directory,
            dispatch = { it() }, retryMillis = 10)
        val opponent = object : PlanetWarsPlayer() {
            override fun getAgentType() = "Pass bot"
            override fun getAction(gameState: GameState) = Action.DO_NOTHING
        }
        val session = HumanMatchSession(GameParams(), { opponent }, { state() }, dispatch = { it() }, observer = telemetry)
        session.newGame().get(5, TimeUnit.SECONDS)
        session.launch(0, 1, 5.25).get(5, TimeUnit.SECONDS)
        session.launch(0, 1, -1.0).get(5, TimeUnit.SECONDS) // rejected; not another recorded tick
        session.close()
        telemetry.close()
        val document = ReplayDocument.load(directory.listFiles()!!.single { it.extension == "jsonl" })
        assertEquals(2, document.frames.size)
        assertNull(document.frames.first().actions)
        assertEquals(5.25, document.frames[1].actions?.get(Player.Player1)?.numShips)
        assertEquals(Action.DO_NOTHING, document.frames[1].actions?.get(Player.Player2))
        assertTrue(document.evaluation.scores.isEmpty())
    }

    @Test fun `score cache supports offline reload without changing original and rejects stale cache`() {
        val source = replay()
        val original = source.readBytes()
        val document = ReplayDocument.load(source)
        val scorer = FakeScorer(metadata(), scores())
        ReplayScorer.calculate(document, scorer)
        assertEquals(3, scorer.calls)
        assertContentEquals(original, source.readBytes())
        val loaded = ReplayDocument.load(source)
        assertEquals(.7, loaded.evaluation.value(1, Player.Player1, "A"))
        assertEquals(.3, loaded.evaluation.advantage(1, "A")!!, .000001)
        assertEquals("Test A", loaded.evaluation.label("A"))
        val second = FakeScorer(metadata(), scores())
        ReplayScorer.calculate(loaded, second)
        assertEquals(0, second.calls)
        source.appendText(" ")
        val changed = ReplayDocument.load(source)
        assertTrue(changed.evaluation.scores.isEmpty())
        assertTrue(changed.notice.contains("Ignored"))
    }

    @Test fun `cancelled scoring saves completed positions and can resume`() {
        val document = ReplayDocument.load(replay())
        var stop = false
        ReplayScorer.calculate(document, FakeScorer(metadata(), scores()), { stop }) { stop = true }
        val partial = ReplayDocument.load(document.source)
        assertEquals(setOf(0), partial.evaluation.scores.keys)
        val resumed = FakeScorer(metadata(), scores())
        ReplayScorer.calculate(partial, resumed)
        assertEquals(2, resumed.calls)
    }

    @Test fun `mismatched scorer configuration and position cannot contaminate history`() {
        val document = ReplayDocument.load(replay())
        assertFailsWith<IllegalArgumentException> {
            ReplayScorer.calculate(document, FakeScorer(metadata(), scores(), wrongTick = true))
        }
        assertFalse(document.cacheFile.exists())
        val pinned = document.copy(evaluation = ReplayEvaluation(metadata("old"), emptyMap()))
        assertFailsWith<IllegalArgumentException> { ReplayScorer.calculate(pinned, FakeScorer(metadata(), scores())) }
        assertFalse(document.cacheFile.exists())
    }

    @Test fun `old histories remain viewable without inventing missing actions`() {
        val file = File(directory, "old.jsonl")
        val rows = mutableListOf(buildJsonObject {
            put("event", "game_start"); put("gameId", "old"); put("schemaVersion", 1)
            put("params", json.encodeToJsonElement(GameParams.serializer(), GameParams()))
        })
        for (tick in 0..1) rows.add(buildJsonObject {
            put("event", "tick"); put("gameId", "old"); put("tick", tick)
            put("state", json.encodeToJsonElement(GameState.serializer(), state(tick)))
        })
        rows.add(buildJsonObject { put("event", "metadata"); put("gameId", "old"); put("metadata", metadata()) })
        rows.add(buildJsonObject {
            put("event", "scores"); put("gameId", "old"); put("tick", 0)
            put("configHash", "config-1"); put("scores", scores())
        })
        file.writeText(rows.joinToString("\n"))
        val document = ReplayDocument.load(file)
        assertEquals(2, document.frames.size)
        assertTrue(document.frames.all { it.actions == null })
        assertEquals(.7, document.evaluation.value(0, Player.Player1, "A"))
        assertNull(document.evaluation.value(1, Player.Player1, "A"))
        assertEquals("Partial game", document.notice)
        file.appendText("\n" + rows.last().toMutableMap().let { JsonObject(it + ("configHash" to JsonPrimitive("wrong"))) })
        assertFailsWith<IllegalArgumentException> { ReplayDocument.load(file) }
    }

    @Test fun `advantage bar centers equal noncomplementary scores and renders missing scores neutrally`() {
        SwingUtilities.invokeAndWait {
            val bar = HeuristicAdvantageBar().apply { setSize(120, 320) }
            fun image(): BufferedImage = BufferedImage(120, 320, BufferedImage.TYPE_INT_RGB).also {
                val graphics = it.createGraphics()
                try { bar.paint(graphics) } finally { graphics.dispose() }
            }
            bar.red = .3; bar.blue = .3
            val equal = image()
            assertEquals(replayRed.rgb, equal.getRGB(40, 130))
            assertEquals(replayBlue.rgb, equal.getRGB(40, 190))
            bar.red = .9; bar.blue = .1
            assertEquals(replayRed.rgb, image().getRGB(40, 190))
            bar.red = null
            assertEquals(Color.LIGHT_GRAY.rgb, image().getRGB(40, 190))
        }
    }

    @Test fun `chart seeks actual ticks and leaves missing scores as gaps`() {
        val document = ReplayDocument.load(replay())
        SwingUtilities.invokeAndWait {
            var selected = -1
            val chart = ReplayHistoryChart { selected = it }.apply {
                this.document = document
                setSize(900, 175)
                evaluation = ReplayEvaluation(metadata(), mapOf(0 to scores(.8, .2), 2 to scores(.8, .2)))
            }
            chart.dispatchEvent(MouseEvent(chart, MouseEvent.MOUSE_PRESSED, 0, 0, 40, 50, 1, false))
            assertEquals(0, selected)
            chart.dispatchEvent(MouseEvent(chart, MouseEvent.MOUSE_DRAGGED, 0, 0, 460, 50, 1, false))
            assertEquals(1, selected)
            chart.dispatchEvent(MouseEvent(chart, MouseEvent.MOUSE_PRESSED, 0, 0, 880, 50, 1, false))
            assertEquals(2, selected)
            val image = BufferedImage(900, 175, BufferedImage.TYPE_INT_RGB)
            val graphics = image.createGraphics()
            try { chart.paint(graphics) } finally { graphics.dispose() }
            assertEquals(Color.WHITE.rgb, image.getRGB(460, 45), "Unscored tick must not connect scored neighbors")
        }
    }
}
