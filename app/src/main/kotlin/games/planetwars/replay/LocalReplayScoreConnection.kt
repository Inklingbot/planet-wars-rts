package games.planetwars.replay

import games.planetwars.scoring.ScoreConnection
import kotlinx.serialization.json.*
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/** One private local Python process per calculation; no listening port or separate server. */
class LocalReplayScoreConnection(
    metadata: JsonObject? = null,
    root: File = findRoot(),
    python: String = pythonExecutable(root),
) : ScoreConnection {
    private val process = try {
        ProcessBuilder(python, "-u", "-m", "scoring.replay_worker").apply {
            directory(root)
            environment()["PYTHONPATH"] = File(root, "app/src/main/python").absolutePath
            environment()["PYTHONIOENCODING"] = "utf-8"
        }.start()
    } catch (error: Exception) {
        throw IllegalStateException("Could not start Python for replay scoring. Set PYTHON_BIN to your Python executable. ${error.message}", error)
    }
    private val input = process.inputStream.bufferedReader(Charsets.UTF_8)
    private val output = process.outputStream.bufferedWriter(Charsets.UTF_8)
    private val errors = StringBuffer()
    private val reader = Executors.newSingleThreadExecutor { Thread(it, "local-replay-scorer").apply { isDaemon = true } }

    init {
        Thread({
            runCatching {
                process.errorStream.bufferedReader(Charsets.UTF_8).useLines { lines ->
                    lines.forEach { line -> synchronized(errors) {
                        errors.appendLine(line)
                        if (errors.length > 4096) errors.delete(0, errors.length - 4096)
                    } }
                }
            }
        }, "local-replay-scorer-errors").apply { isDaemon = true; start() }
        try {
            exchange(buildJsonObject { put("type", "initialize"); put("metadata", metadata ?: JsonNull) })
        } catch (error: Exception) { close(); throw error }
    }

    override fun exchange(request: JsonObject): JsonObject {
        val result = reader.submit<JsonObject> {
            output.write(request.toString()); output.newLine(); output.flush()
            val line = input.readLine() ?: error("Python scorer exited. ${synchronized(errors) { errors.toString().trim() }}")
            Json.parseToJsonElement(line).jsonObject.also {
                check(it["status"]?.jsonPrimitive?.content == "ok") {
                    it["error"]?.jsonPrimitive?.content ?: "Invalid local scorer response"
                }
            }
        }
        return try { result.get(30, TimeUnit.SECONDS) }
        catch (error: java.util.concurrent.TimeoutException) {
            close()
            throw IllegalStateException("Local replay scoring timed out after 30 seconds", error)
        } catch (error: java.util.concurrent.ExecutionException) {
            throw IllegalStateException(error.cause?.message ?: "Local replay scoring failed", error.cause)
        }
    }

    override fun close() {
        process.destroyForcibly()
        reader.shutdownNow()
        runCatching { output.close() }
        runCatching { input.close() }
    }

    companion object {
        private fun findRoot(): File = generateSequence(File(".").absoluteFile) { it.parentFile }
            .firstOrNull { File(it, "app/src/main/python/scoring/replay_worker.py").isFile }
            ?: error("Cannot locate replay scoring sources. Launch the reviewer from the repository.")

        private fun pythonExecutable(root: File): String = System.getenv("PYTHON_BIN")?.takeIf { it.isNotBlank() }
            ?: listOf(".venv/Scripts/python.exe", ".venv/bin/python").map { File(root, it) }
                .firstOrNull { it.isFile }?.absolutePath
            ?: if (System.getProperty("os.name").startsWith("Windows")) "python" else "python3"
    }
}
