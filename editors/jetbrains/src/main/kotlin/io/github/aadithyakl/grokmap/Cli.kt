package io.github.aadithyakl.grokmap

import com.intellij.execution.ExecutionException
import com.intellij.execution.configurations.GeneralCommandLine
import com.intellij.execution.process.CapturingProcessHandler
import java.io.File
import java.nio.charset.StandardCharsets

/** The oldest CLI whose JSON this plugin reads (`lines --stdin`, `quiz`, `status --json`). */
const val MIN_CLI = "0.8.0"

class CliMissingException(command: String) :
    Exception("Can't run \"$command\". Install the CLI (pipx install grokmap) or set its path in Settings > Tools > Grok-map.")

class CliFailedException(message: String) : Exception(message)

object Cli {
    /** Split a command setting into program and arguments, honouring quotes ("uvx grokmap" works). */
    fun parseCommand(command: String, exists: (String) -> Boolean = { File(it).exists() }): List<String> {
        val text = command.trim().ifEmpty { "grokmap" }
        if (exists(text)) return listOf(text) // a path with spaces, unquoted
        val out = mutableListOf<String>()
        val cur = StringBuilder()
        var quote: Char? = null
        var started = false
        for (ch in text) {
            when {
                quote != null -> if (ch == quote) quote = null else cur.append(ch)
                ch == '"' || ch == '\'' -> { quote = ch; started = true }
                ch.isWhitespace() -> {
                    if (started || cur.isNotEmpty()) out += cur.toString()
                    cur.clear(); started = false
                }
                else -> cur.append(ch)
            }
        }
        if (started || cur.isNotEmpty()) out += cur.toString()
        return out.ifEmpty { listOf("grokmap") }
    }

    /** Run the CLI and return stdout. Call off the UI thread. */
    fun run(args: List<String>, cwd: File, stdin: String? = null, timeoutMs: Int = 60_000): String {
        val command = GrokmapSettings.get().command
        val argv = parseCommand(command) + args
        val line = GeneralCommandLine(argv)
            .withWorkDirectory(cwd)
            .withCharset(StandardCharsets.UTF_8)
            .withEnvironment("PYTHONIOENCODING", "utf-8")
            .withEnvironment("NO_COLOR", "1")
            .withParentEnvironmentType(GeneralCommandLine.ParentEnvironmentType.CONSOLE)
        val handler = try {
            CapturingProcessHandler(line)
        } catch (e: ExecutionException) {
            throw CliMissingException(command)
        }
        if (stdin != null) {
            handler.processInput.use { it.write(stdin.toByteArray(StandardCharsets.UTF_8)) }
        }
        val out = handler.runProcess(timeoutMs)
        if (out.isTimeout) throw CliFailedException("grokmap ${args.firstOrNull() ?: ""} took longer than ${timeoutMs / 1000} s")
        if (out.exitCode != 0) {
            val msg = out.stderr.trim().ifEmpty { out.stdout.trim() }.ifEmpty { "exit code ${out.exitCode}" }
            throw CliFailedException(msg.lines().takeLast(5).joinToString("\n"))
        }
        return out.stdout
    }

    /** "grokmap 0.8.1" -> true when it is at least [MIN_CLI]. */
    fun isNewEnough(versionOutput: String): Boolean {
        val found = Regex("""(\d+)\.(\d+)\.(\d+)""").find(versionOutput) ?: return false
        val have = found.groupValues.drop(1).map { it.toInt() }
        val need = MIN_CLI.split('.').map { it.toInt() }
        for (i in 0..2) if (have[i] != need[i]) return have[i] > need[i]
        return true
    }
}
