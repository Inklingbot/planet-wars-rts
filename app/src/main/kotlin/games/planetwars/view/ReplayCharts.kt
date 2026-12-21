package games.planetwars.view

import games.planetwars.core.Player
import games.planetwars.replay.ReplayDocument
import games.planetwars.replay.ReplayEvaluation
import java.awt.*
import java.awt.event.MouseAdapter
import java.awt.event.MouseEvent
import java.awt.event.MouseWheelEvent
import java.util.Locale
import javax.swing.JPanel
import kotlin.math.roundToInt

internal val replayRed = Color(185, 48, 48)
internal val replayBlue = Color(45, 100, 195)
internal fun scoreNumber(value: Double?) = value?.let { String.format(Locale.ROOT, "%.3f", it) } ?: "Pending"

/** Difference-based balance: equal scores stay centered even if their sum is not one. */
class HeuristicAdvantageBar : JPanel() {
    var red: Double? = null
    var blue: Double? = null
    init {
        preferredSize = Dimension(120, 320)
        getAccessibleContext().accessibleName = "Heuristic advantage"
    }
    override fun paintComponent(graphics: Graphics) {
        super.paintComponent(graphics)
        val g = graphics.create() as Graphics2D
        try {
            val top = 48
            val bottom = height - 48
            val barHeight = (bottom - top).coerceAtLeast(1)
            val r = red
            val b = blue
            g.color = foreground
            g.drawString("Advantage", 12, 20)
            g.drawString("Red ${scoreNumber(r)}", 12, 39)
            if (r == null || b == null) {
                g.color = Color.LIGHT_GRAY
                g.fillRect(25, top, (width - 50).coerceAtLeast(1), barHeight)
            } else {
                val redShare = ((1.0 + r - b) / 2.0).coerceIn(0.0, 1.0)
                val split = top + (barHeight * redShare).roundToInt()
                g.color = replayRed
                g.fillRect(25, top, width - 50, split - top)
                g.color = replayBlue
                g.fillRect(25, split, width - 50, bottom - split)
            }
            g.color = Color.DARK_GRAY
            g.drawLine(18, top + barHeight / 2, width - 18, top + barHeight / 2)
            g.drawString("Blue ${scoreNumber(b)}", 12, height - 26)
        } finally { g.dispose() }
    }
}

/** Actual ticks on X, independent Red/Blue heuristic scores on Y. Missing scores leave gaps. */
class ReplayHistoryChart(private val seek: (Int) -> Unit) : JPanel() {
    var document: ReplayDocument? = null
        set(value) {
            field = value
            viewport = value?.frames?.let { ReplayChartViewport(it.first().state.gameTick, it.last().state.gameTick) }
            changed()
        }
    var viewport: ReplayChartViewport? = null
        private set
    var onViewportChanged: () -> Unit = {}
    var evaluation = ReplayEvaluation(null, emptyMap())
    var slot = "A"
    var autoScale = false
    var selectedTick = 0
        set(value) {
            if (field != value) { viewport?.follow(value); changed() }
            field = value
        }
    val scoreRange: Pair<Double, Double>
        get() {
            val window = viewport ?: return 0.0 to 1.0
            if (!autoScale) return 0.0 to 1.0
            val values = (window.start..window.end).flatMap { tick ->
                listOfNotNull(evaluation.value(tick, Player.Player1, slot), evaluation.value(tick, Player.Player2, slot))
            }
            if (values.isEmpty()) return 0.0 to 1.0
            val pad = ((values.max() - values.min()) * .1).coerceAtLeast(.01)
            return (values.min() - pad).coerceAtLeast(0.0) to (values.max() + pad).coerceAtMost(1.0)
        }
    fun zoom(factor: Double, anchor: Int = selectedTick) { viewport?.zoom(factor, anchor); changed() }
    fun fit() { viewport?.fit(); changed() }
    fun panTo(tick: Int) { viewport?.panTo(tick); changed() }
    private fun changed() { onViewportChanged(); repaint() }
    private fun fractionAt(x: Int) = ((x - 50).toDouble() / (width - 70).coerceAtLeast(1)).coerceIn(0.0, 1.0)
    init {
        preferredSize = Dimension(900, 175)
        background = Color.WHITE
        toolTipText = "Click or drag to seek. Scroll to zoom."
        val mouse = object : MouseAdapter() {
            override fun mousePressed(event: MouseEvent) = navigate(event.x)
            override fun mouseDragged(event: MouseEvent) = navigate(event.x)
            override fun mouseWheelMoved(event: MouseWheelEvent) {
                val window = viewport ?: return
                zoom(Math.pow(1.25, event.preciseWheelRotation), window.tickAt(fractionAt(event.x)))
            }
        }
        addMouseListener(mouse)
        addMouseMotionListener(mouse)
        addMouseWheelListener(mouse)
    }
    private fun navigate(x: Int) {
        val window = viewport ?: return
        seek(window.tickAt(fractionAt(x)))
    }
    override fun paintComponent(graphics: Graphics) {
        super.paintComponent(graphics)
        val replay = document ?: return
        val window = viewport ?: return
        val g = graphics.create() as Graphics2D
        try {
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
            val first = window.start
            val last = window.end
            val plotWidth = (width - 70).coerceAtLeast(1)
            val plotHeight = (height - 50).coerceAtLeast(1)
            val (low, high) = scoreRange
            fun x(tick: Int) = 50 + ((tick - first).toDouble() / (last - first).coerceAtLeast(1) * plotWidth).roundToInt()
            fun y(score: Double) = 20 + ((high - score) / (high - low) * plotHeight).roundToInt()
            for (value in listOf(low, (low + high) / 2, high)) {
                g.color = Color(225, 225, 225)
                g.drawLine(50, y(value), width - 20, y(value))
                g.color = Color.DARK_GRAY
                g.drawString(scoreNumber(value), 4, y(value) + 4)
            }
            g.drawString("Tick $first", 50, height - 8)
            g.drawString("Tick $last", (width - 95).coerceAtLeast(100), height - 8)
            g.drawString("${evaluation.label(slot)} · Red / Blue${if (autoScale) " · Auto scale" else ""}", 100, 14)
            g.stroke = BasicStroke(2f)
            for ((player, color) in listOf(Player.Player1 to replayRed, Player.Player2 to replayBlue)) {
                g.color = color
                var previous: Pair<Int, Int>? = null
                val startIndex = first - replay.frames.first().state.gameTick
                val endIndex = last - replay.frames.first().state.gameTick
                for (frame in replay.frames.subList(startIndex, endIndex + 1)) {
                    val tick = frame.state.gameTick
                    val value = evaluation.value(tick, player, slot)
                    if (value == null) { previous = null; continue }
                    val point = x(tick) to y(value)
                    previous?.let { g.drawLine(it.first, it.second, point.first, point.second) }
                    g.fillOval(point.first - 2, point.second - 2, 4, 4)
                    previous = point
                }
            }
            g.color = Color.DARK_GRAY
            g.stroke = BasicStroke(1f)
            if (selectedTick in first..last) g.drawLine(x(selectedTick), 20, x(selectedTick), height - 30)
        } finally { g.dispose() }
    }
}
