package games.planetwars.view

import kotlin.math.roundToInt

/** Inclusive tick bounds shared by graph painting, seeking, zooming, and panning. */
class ReplayChartViewport(val first: Int, val last: Int) {
    init { require(last >= first) }
    var start = first
        private set
    var end = last
        private set
    val span get() = end - start
    fun fit() { start = first; end = last }
    fun panTo(tick: Int) {
        val width = span
        start = tick.coerceIn(first, last - width)
        end = start + width
    }
    fun zoom(factor: Double, anchor: Int) {
        require(factor.isFinite() && factor > 0)
        if (first == last) return
        val width = (span * factor).roundToInt().coerceIn(1, last - first)
        val fraction = if (span == 0) .5 else (anchor.coerceIn(start, end) - start).toDouble() / span
        val left = (anchor.coerceIn(start, end) - width * fraction).roundToInt()
            .coerceIn(first, last - width)
        start = left; end = left + width
    }
    fun follow(tick: Int) {
        if (tick < start || tick > end) panTo(tick - span / 2)
    }
    fun tickAt(fraction: Double) = start + (span * fraction.coerceIn(0.0, 1.0)).roundToInt()
}
