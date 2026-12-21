package games.planetwars.view

import games.planetwars.core.GameParams
import games.planetwars.core.GameState
import games.planetwars.replay.*
import kotlinx.serialization.json.*
import org.junit.jupiter.api.Test
import java.awt.event.MouseEvent
import java.awt.event.MouseWheelEvent
import java.awt.image.BufferedImage
import java.io.File
import javax.swing.SwingUtilities
import kotlin.test.*

class ReplayChartZoomTest {
    @Test fun `zoom preserves pointer anchor and panning stays inside the game`() {
        val window = ReplayChartViewport(100, 1100)
        window.zoom(.5, 350)
        assertEquals(225, window.start)
        assertEquals(725, window.end)
        assertEquals(350, window.tickAt(.25))
        window.panTo(-1000)
        assertEquals(100, window.start)
        assertEquals(600, window.end)
        window.panTo(5000)
        assertEquals(600, window.start)
        assertEquals(1100, window.end)
        window.follow(150)
        assertTrue(150 in window.start..window.end)
        repeat(20) { window.zoom(.5, 150) }
        assertEquals(1, window.span)
        window.fit()
        assertEquals(100, window.start)
        assertEquals(1100, window.end)
    }

    @Test fun `single tick game remains navigable when zoomed`() {
        val window = ReplayChartViewport(42, 42)
        window.zoom(.5, 42)
        window.panTo(0)
        assertEquals(42, window.tickAt(.75))
        assertEquals(0, window.span)
    }

    @Test fun `zoomed chart maps clicks to visible ticks and follows playback`() {
        SwingUtilities.invokeAndWait {
            val document = ReplayDocument(File("unused.json"), "test", GameParams(),
                (0..100).map { ReplayFrame(GameState(emptyList(), it)) }, emptyMap(), ReplayEvaluation(null, emptyMap()))
            var selected = -1
            var updates = 0
            val chart = ReplayHistoryChart { selected = it }.apply {
                setSize(900, 175)
                onViewportChanged = { updates++ }
                this.document = document
                selectedTick = 50
            }
            chart.zoom(.5)
            assertEquals(25, chart.viewport!!.start)
            assertEquals(75, chart.viewport!!.end)
            chart.dispatchEvent(MouseEvent(chart, MouseEvent.MOUSE_PRESSED, 0, 0, 50, 40, 1, false))
            assertEquals(25, selected)
            chart.dispatchEvent(MouseEvent(chart, MouseEvent.MOUSE_PRESSED, 0, 0, 880, 40, 1, false))
            assertEquals(75, selected)
            chart.dispatchEvent(MouseWheelEvent(chart, MouseEvent.MOUSE_WHEEL, 0, 0, 465, 40, 0, false,
                MouseWheelEvent.WHEEL_UNIT_SCROLL, 1, -1))
            assertTrue(chart.viewport!!.span < 50)
            chart.selectedTick = 100
            assertEquals(100, chart.viewport!!.end)
            assertTrue(updates > 3)
            chart.fit()
            assertEquals(0, chart.viewport!!.start)
            assertEquals(100, chart.viewport!!.end)
            chart.zoom(.5)
            chart.document = document
            assertEquals(100, chart.viewport!!.span, "Opening a replay restores the full-game range")
        }
    }

    @Test fun `vertical auto scale uses only visible scores and handles missing evaluations`() {
        SwingUtilities.invokeAndWait {
            val document = ReplayDocument(File("unused.json"), "test", GameParams(),
                (0..100).map { ReplayFrame(GameState(emptyList(), it)) }, emptyMap(), ReplayEvaluation(null, emptyMap()))
            fun scores(red: Double, blue: Double) = buildJsonObject {
                put("Player1", buildJsonObject { put("A", red) })
                put("Player2", buildJsonObject { put("A", blue) })
            }
            val chart = ReplayHistoryChart {}.apply {
                setSize(900, 175)
                this.document = document
                evaluation = ReplayEvaluation(null, mapOf(0 to scores(1.0, 0.0), 50 to scores(.51, .50)))
                selectedTick = 50
            }
            assertEquals(0.0 to 1.0, chart.scoreRange)
            chart.autoScale = true
            chart.zoom(.5)
            val (low, high) = chart.scoreRange
            assertTrue(low < .50 && high > .51)
            assertTrue(high - low < .05, "Out-of-view extremes must not flatten small visible trends")
            val image = BufferedImage(900, 175, BufferedImage.TYPE_INT_RGB)
            val graphics = image.createGraphics()
            try { chart.paint(graphics) } finally { graphics.dispose() }
            chart.evaluation = ReplayEvaluation(null, emptyMap())
            assertEquals(0.0 to 1.0, chart.scoreRange)
        }
    }
}
