package games.planetwars.view

import games.planetwars.agents.Action
import games.planetwars.core.GameState
import games.planetwars.core.Player
import games.planetwars.replay.*
import xkg.jvm.EasyComponent
import xkg.jvm.XGraphicsJVM
import java.awt.BorderLayout
import java.awt.Dimension
import java.awt.FlowLayout
import java.awt.event.WindowAdapter
import java.awt.event.WindowEvent
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean
import javax.swing.*
import javax.swing.border.EmptyBorder
import javax.swing.filechooser.FileNameExtensionFilter

fun main(args: Array<String>) {
    require(args.size <= 1) { "Usage: runReplayGame --args=\"path/to/game.json[l]\"" }
    SwingUtilities.invokeLater { ReplayWindow().show(args.firstOrNull()?.let(::File)) }
}

/** Replay-only window: no live match, agent calls, or simulation ticks. */
class ReplayWindow {
    private val frame = JFrame("Planet Wars · Game review")
    private val board = EasyComponent(900, 540)
    private val heading = JLabel("Open a game to review")
    private val status = JTextArea("", 2, 80).apply {
        isEditable = false; lineWrap = true; wrapStyleWord = true; isOpaque = false
    }
    private val scoreProgress = JProgressBar().apply { isStringPainted = true; string = "Open a replay" }
    private val actions = JTextArea(2, 70).apply { isEditable = false; lineWrap = true; wrapStyleWord = true }
    private val scorePanel = JLabel().apply { border = EmptyBorder(8, 12, 8, 12) }
    private val advantage = HeuristicAdvantageBar()
    private val slot = JComboBox<ReplayHeuristic>()
    private val reloadHeuristics = JButton("Reload heuristics")
    private val timeline = JSlider(0, 0, 0)
    private val tickInput = JSpinner(SpinnerNumberModel(0, 0, 0, 1))
    private val speed = JSpinner(SpinnerNumberModel(10, 1, 60, 1))
    private val play = JButton("Play")
    private val calculate = JButton("Calculate scores")
    private val cancel = JButton("Cancel scoring")
    private val chart = ReplayHistoryChart { tick -> pause(); cursor?.seekTick(tick); refresh() }
    private var cursor: ReplayCursor? = null
    private val evaluations = mutableMapOf<String, ReplayEvaluation>()
    private val selectedHeuristic get() = slot.selectedItem as? ReplayHeuristic
    private val evaluation get() = selectedHeuristic?.let { evaluations[it.key] ?: it.document.evaluation }
        ?: ReplayEvaluation(null, emptyMap())
    private var catalogLoading = false
    private var renderer: GameView? = null
    private var updating = false
    private var loading = false
    private var closed = false
    private var scoreCancellation: AtomicBoolean? = null
    private val timer = Timer(100) {
        val current = cursor
        if (current != null) {
            current.step(1)
            if (current.index == current.document.frames.lastIndex) pause()
            refresh()
        }
    }

    init {
        frame.defaultCloseOperation = WindowConstants.DISPOSE_ON_CLOSE
        val open = JButton("Open replay…").apply { addActionListener { chooseFile() } }
        val tools = JPanel(FlowLayout(FlowLayout.LEFT)).apply {
            add(open)
        }
        val north = JPanel(BorderLayout()).apply {
            add(heading, BorderLayout.NORTH); add(tools, BorderLayout.CENTER)
        }
        board.xg = XGraphicsJVM(board)
        board.xApp = object : xkg.gui.XApp {
            override fun paint(xg: xkg.gui.XGraphics) { renderer?.paint(xg) }
        }
        val center = JPanel(BorderLayout()).apply { add(board, BorderLayout.CENTER); add(advantage, BorderLayout.EAST) }
        val navigation = JPanel(FlowLayout(FlowLayout.LEFT)).apply {
            fun button(text: String, move: (ReplayCursor) -> Unit) {
                add(JButton(text).apply { addActionListener { pause(); this@ReplayWindow.cursor?.let(move); refresh() } })
            }
            button("First") { it.seek(0) }
            button("Previous") { it.step(-1) }
            add(play)
            button("Next") { it.step(1) }
            button("Last") { it.seek(it.document.frames.lastIndex) }
            add(JLabel("Tick:")); add(tickInput)
            add(JLabel("Ticks/s:")); add(speed)
        }
        val heuristicControls = JPanel(FlowLayout(FlowLayout.LEFT)).apply {
            add(JLabel("Heuristic:")); add(slot); add(reloadHeuristics); add(calculate); add(cancel)
        }
        val zoomIn = JButton("Zoom +").apply { addActionListener { chart.zoom(.5) } }
        val zoomOut = JButton("Zoom −").apply { addActionListener { chart.zoom(2.0) } }
        val fitGraph = JButton("Full game").apply { addActionListener { chart.fit() } }
        val autoScale = JCheckBox("Auto scale scores").apply {
            toolTipText = "Fit the score axis to the visible ticks."
            addActionListener { chart.autoScale = isSelected; chart.repaint() }
        }
        val visibleTicks = JLabel("No game loaded")
        val zoomControls = JPanel(FlowLayout(FlowLayout.LEFT)).apply {
            add(zoomIn); add(zoomOut); add(fitGraph); add(autoScale); add(visibleTicks)
        }
        val graphScroll = JScrollBar(JScrollBar.HORIZONTAL)
        var updatingGraphScroll = false
        chart.onViewportChanged = {
            val window = chart.viewport
            updatingGraphScroll = true
            if (window != null) {
                graphScroll.setValues(window.start, window.span + 1, window.first, window.last + 1)
                graphScroll.unitIncrement = (window.span / 10).coerceAtLeast(1)
                graphScroll.blockIncrement = (window.span / 2).coerceAtLeast(1)
                visibleTicks.text = "Ticks ${window.start}–${window.end}"
            }
            graphScroll.isEnabled = window != null && window.span < window.last - window.first
            zoomIn.isEnabled = window != null && window.span > 1
            zoomOut.isEnabled = graphScroll.isEnabled
            fitGraph.isEnabled = graphScroll.isEnabled
            updatingGraphScroll = false
        }
        graphScroll.addAdjustmentListener { if (!updatingGraphScroll) chart.panTo(graphScroll.value) }
        chart.onViewportChanged()
        val graphHeader = JPanel(BorderLayout()).apply {
            add(heuristicControls, BorderLayout.NORTH); add(zoomControls, BorderLayout.SOUTH)
        }
        val graphPlot = JPanel(BorderLayout()).apply {
            add(chart, BorderLayout.CENTER); add(graphScroll, BorderLayout.SOUTH)
        }
        val history = JPanel(BorderLayout()).apply {
            add(graphHeader, BorderLayout.NORTH)
            add(graphPlot, BorderLayout.CENTER)
            add(scoreProgress, BorderLayout.SOUTH)
        }
        val review = JPanel().apply {
            layout = BoxLayout(this, BoxLayout.Y_AXIS)
            add(actions); add(scorePanel); add(history); add(timeline); add(navigation); add(status)
        }
        frame.contentPane.layout = BorderLayout(8, 8)
        (frame.contentPane as JComponent).border = EmptyBorder(10, 12, 10, 12)
        frame.add(north, BorderLayout.NORTH); frame.add(center, BorderLayout.CENTER); frame.add(review, BorderLayout.SOUTH)
        play.addActionListener {
            val current = cursor ?: return@addActionListener
            if (timer.isRunning) pause() else if (current.index < current.document.frames.lastIndex) {
                timer.start(); play.text = "Pause"
            }
        }
        speed.addChangeListener { timer.delay = 1000 / (speed.value as Int) }
        timeline.addChangeListener { if (!updating) { pause(); cursor?.seek(timeline.value); refresh() } }
        tickInput.addChangeListener { if (!updating) { pause(); cursor?.seekTick(tickInput.value as Int); refresh() } }
        slot.addActionListener { refresh() }
        reloadHeuristics.addActionListener { reloadCatalog() }
        calculate.addActionListener { calculateScores() }
        cancel.addActionListener { scoreCancellation?.set(true); status.text = "Stopping scoring after the current position…" }
        frame.addWindowListener(object : WindowAdapter() {
            override fun windowClosed(event: WindowEvent) {
                closed = true; pause(); scoreCancellation?.set(true)
            }
        })
        frame.minimumSize = Dimension(950, 850)
        frame.pack(); frame.setLocationRelativeTo(null)
        refresh()
    }

    fun show(file: File? = null) {
        frame.isVisible = true
        if (file != null) load(file) else chooseFile()
    }

    private fun chooseFile() {
        val chooser = JFileChooser(File("log_data/heuristics")).apply {
            fileFilter = FileNameExtensionFilter("Planet Wars replay or history (*.json, *.jsonl)", "json", "jsonl")
            // Details view keeps one file per row with vertical scrolling.
            actionMap.get("viewTypeDetails")?.actionPerformed(
                java.awt.event.ActionEvent(this, java.awt.event.ActionEvent.ACTION_PERFORMED, "viewTypeDetails")
            )
        }
        if (chooser.showOpenDialog(frame) == JFileChooser.APPROVE_OPTION) load(chooser.selectedFile)
    }

    private fun load(file: File) {
        pause()
        scoreCancellation?.set(true)
        if (loading) return
        loading = true
        status.text = "Opening ${file.name}…"
        refresh()
        object : SwingWorker<ReplayDocument, Unit>() {
            override fun doInBackground() = ReplayDocument.load(file)
            override fun done() {
                if (closed) return
                loading = false
                try {
                    val document = get()
                    cursor = ReplayCursor(document)
                    evaluations.clear()
                    slot.model = DefaultComboBoxModel(ReplayHeuristic.recorded(document).toTypedArray())
                    renderer = GameView(GameState(emptyList()), document.params, paused = true)
                    chart.document = document
                    updating = true
                    timeline.maximum = document.frames.lastIndex
                    tickInput.model = SpinnerNumberModel(document.frames.first().state.gameTick,
                        document.frames.first().state.gameTick, document.frames.last().state.gameTick, 1)
                    updating = false
                    status.text = document.source.name
                    reloadCatalog()
                } catch (error: Exception) {
                    status.text = "Could not open replay: ${error.cause?.message ?: error.message}"
                }
                refresh()
            }
        }.execute()
    }

    private fun reloadCatalog() {
        val document = cursor?.document ?: return
        if (catalogLoading) return
        catalogLoading = true
        status.text = "Loading available heuristics…"
        refresh()
        object : SwingWorker<List<ReplayHeuristic>, Unit>() {
            override fun doInBackground() = LocalReplayScoreConnection().use { ReplayHeuristic.available(document, it) }
            override fun done() {
                catalogLoading = false
                if (closed) return
                if (cursor?.document === document) {
                    try {
                        val available = get()
                        val previous = selectedHeuristic?.key
                        slot.model = DefaultComboBoxModel(available.toTypedArray())
                        available.firstOrNull { it.key == previous }?.let { slot.selectedItem = it }
                        status.text = ""
                    } catch (error: Exception) {
                        status.text = "Could not load heuristics: ${error.cause?.message ?: error.message}"
                    }
                } else reloadCatalog()
                refresh()
            }
        }.execute()
    }

    private fun calculateScores() {
        val document = cursor?.document ?: return
        val heuristic = selectedHeuristic ?: return
        if (scoreCancellation != null) return
        val cancellation = AtomicBoolean(false)
        scoreCancellation = cancellation
        status.text = "Calculating scores…"
        refresh()
        val input = heuristic.document.copy(evaluation = evaluation)
        object : SwingWorker<ReplayEvaluation, ReplayEvaluation>() {
            override fun doInBackground(): ReplayEvaluation = LocalReplayScoreConnection(input.evaluation.metadata).use { connection ->
                ReplayScorer.calculate(input, connection, cancellation::get) { publish(it) }
            }
            override fun process(chunks: MutableList<ReplayEvaluation>) {
                if (!closed && cursor?.document === document) {
                    evaluations[heuristic.key] = chunks.last()
                    status.text = "${heuristic.label}: scored ${chunks.last().scores.size}/${document.frames.size} positions"
                    refresh()
                }
            }
            override fun done() {
                scoreCancellation = null
                if (closed) return
                if (cursor?.document === document) {
                    try {
                        evaluations[heuristic.key] = get()
                        status.text = "${if (cancellation.get()) "Stopped" else "Scores ready"} · ${heuristic.label}"
                    } catch (error: Exception) {
                        status.text = "Score calculation failed: ${error.cause?.message ?: error.message}"
                        JOptionPane.showMessageDialog(frame, status.text, "Could not calculate scores", JOptionPane.ERROR_MESSAGE)
                    }
                }
                refresh()
            }
        }.execute()
    }

    private fun pause() { timer.stop(); play.text = "Play" }

    private fun refresh() {
        val current = cursor
        status.isVisible = status.text.isNotBlank()
        play.isEnabled = current != null && !loading
        calculate.isEnabled = current != null && selectedHeuristic != null && !loading && !catalogLoading && scoreCancellation == null && evaluation.scores.size < current.document.frames.size
        slot.isEnabled = !loading && !catalogLoading && scoreCancellation == null && slot.itemCount > 0
        reloadHeuristics.isEnabled = current != null && !loading && !catalogLoading && scoreCancellation == null
        cancel.isEnabled = scoreCancellation != null
        timeline.isEnabled = current != null && !loading
        tickInput.isEnabled = current != null && !loading
        scoreProgress.maximum = current?.document?.frames?.size ?: 1
        scoreProgress.value = evaluation.scores.size
        scoreProgress.isIndeterminate = scoreCancellation != null && evaluation.scores.isEmpty()
        scoreProgress.string = if (current == null) "Open a replay" else
            "${evaluation.scores.size}/${current.document.frames.size} positions scored" + if (scoreCancellation != null) " · Calculating…" else ""
        calculate.toolTipText = if (current != null && evaluation.scores.size == current.document.frames.size)
            "All positions have scores" else "Calculate scores for the selected heuristic"
        if (current == null) return
        val document = current.document
        val tick = current.frame.state.gameTick
        val selectedSlot = selectedHeuristic?.slot ?: "A"
        renderer?.gameState = current.frame.state
        heading.text = "${document.players["Player1"] ?: "Red"} (red) vs ${document.players["Player2"] ?: "Blue"} (blue) · Tick $tick"
        val recorded = current.frame.actions
        actions.isVisible = current.index > 0 && recorded != null
        actions.text = if (actions.isVisible) "Red: ${describe(recorded?.get(Player.Player1))}   |   Blue: ${describe(recorded?.get(Player.Player2))}" else ""
        scorePanel.text = "${selectedHeuristic?.label ?: "No heuristic selected"} · Red: ${scoreNumber(evaluation.value(tick, Player.Player1, selectedSlot))}" +
            " · Blue: ${scoreNumber(evaluation.value(tick, Player.Player2, selectedSlot))} · Tick $tick"
        advantage.red = evaluation.value(tick, Player.Player1, selectedSlot)
        advantage.blue = evaluation.value(tick, Player.Player2, selectedSlot)
        val delta = evaluation.advantage(tick, selectedSlot)?.let { value ->
            evaluation.advantage(tick - 1, selectedSlot)?.let { value - it }
        }
        advantage.toolTipText = "${evaluation.label(selectedSlot)} · Red − Blue: ${scoreNumber(evaluation.advantage(tick, selectedSlot))} · Δ ${scoreNumber(delta)}"
        chart.evaluation = evaluation; chart.slot = selectedSlot; chart.selectedTick = tick
        updating = true
        timeline.value = current.index; tickInput.value = tick
        updating = false
        board.repaint(); advantage.repaint(); chart.repaint()
    }

    private fun describe(action: Action?): String = when {
        action == null -> "—"
        action == Action.DO_NOTHING -> "Pass"
        else -> "${action.numShips} ships · #${action.sourcePlanetId} → #${action.destinationPlanetId}"
    }
}
