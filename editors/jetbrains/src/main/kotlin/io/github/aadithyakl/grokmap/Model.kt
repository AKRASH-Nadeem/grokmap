package io.github.aadithyakl.grokmap

import com.google.gson.JsonElement
import com.google.gson.JsonObject
import com.google.gson.JsonParser

/** Who stands behind a line: the states `grokmap lines --json` reports. */
enum class LineState(val json: String) {
    HUMAN("human"),
    UNDERSTOOD("understood"),
    FADING("fading"),
    SKIMMED("skimmed"),
    UNREAD("unread");

    /** Words shown to people. JSON keeps "unread"; everything a person reads says "not verified". */
    val label: String
        get() = when (this) {
            HUMAN -> "Written by a person"
            UNDERSTOOD -> "AI-written, understood"
            FADING -> "AI-written, understanding is fading"
            SKIMMED -> "AI-written, skimmed"
            UNREAD -> "AI-written, not verified by anyone"
        }

    companion object {
        fun of(text: String?): LineState? = entries.firstOrNull { it.json == text }
    }
}

data class LineInfo(
    val line: Int,
    val sha: String?,
    val state: LineState,
    val agent: String?,
    val understoodBy: List<String>,
)

data class CommitInfo(val author: String?, val date: String?, val summary: String?, val agent: String?)

data class Summary(
    val lines: Int,
    val ai: Int,
    val understood: Int,
    val fading: Int,
    val skimmed: Int,
    val unread: Int,
    val debtPct: Double,
)

data class FileData(
    val path: String,
    val tracked: Boolean,
    val critical: Boolean,
    val summary: Summary?,
    val commits: Map<String, CommitInfo>,
    val lines: List<LineInfo>,
)

data class FileRisk(val path: String, val lines: Int, val ai: Int, val unread: Int, val debtPct: Double, val debtLines: Double)

data class StatusData(val repo: String, val head: String?, val total: Summary, val files: List<FileRisk>) {
    /** Files with debt, worst first: what the tool window lists. */
    fun riskiest(limit: Int = 50): List<FileRisk> =
        files.filter { it.debtLines > 0 }.sortedWith(compareByDescending<FileRisk> { it.debtLines }.thenBy { it.path }).take(limit)
}

/** Parses the CLI's JSON by hand, so a field the CLI adds later never breaks the plugin. */
object Json {
    fun fileData(text: String): FileData {
        val o = JsonParser.parseString(text).asJsonObject
        val commits = o.obj("commits")?.entrySet()?.associate { (sha, c) ->
            val co = c.asJsonObject
            sha to CommitInfo(co.str("author"), co.str("date"), co.str("summary"), co.str("agent"))
        } ?: emptyMap()
        val lines = o.arr("lines").mapNotNull { e ->
            val l = e.asJsonObject
            val state = LineState.of(l.str("state")) ?: return@mapNotNull null
            LineInfo(
                line = l.int("line"),
                sha = l.str("sha"),
                state = state,
                agent = l.str("agent"),
                understoodBy = l.arr("understood_by").mapNotNull { if (it.isJsonNull) null else it.asString },
            )
        }
        return FileData(
            path = o.str("path") ?: "",
            tracked = o.bool("tracked"),
            critical = o.bool("critical"),
            summary = o.obj("summary")?.let(::summary),
            commits = commits,
            lines = lines,
        )
    }

    fun status(text: String): StatusData {
        val o = JsonParser.parseString(text).asJsonObject
        val files = o.obj("files")?.entrySet()?.map { (path, f) ->
            val fo = f.asJsonObject
            FileRisk(path, fo.int("lines"), fo.int("ai"), fo.int("unread"), fo.dbl("debt_pct"), fo.dbl("debt_lines"))
        } ?: emptyList()
        return StatusData(
            repo = o.str("repo") ?: "",
            head = o.str("head"),
            total = o.obj("total")?.let(::summary) ?: Summary(0, 0, 0, 0, 0, 0, 0.0),
            files = files,
        )
    }

    private fun summary(s: JsonObject) = Summary(
        lines = s.int("lines"),
        ai = s.int("ai"),
        understood = s.int("understood"),
        fading = s.int("fading"),
        skimmed = s.int("skimmed"),
        unread = s.int("unread"),
        debtPct = s.dbl("debt_pct"),
    )

    private fun JsonObject.field(name: String): JsonElement? = get(name)?.takeUnless { it.isJsonNull }
    private fun JsonObject.str(name: String): String? = field(name)?.asString
    private fun JsonObject.int(name: String): Int = field(name)?.asInt ?: 0
    private fun JsonObject.dbl(name: String): Double = field(name)?.asDouble ?: 0.0
    private fun JsonObject.bool(name: String): Boolean = field(name)?.asBoolean ?: false
    private fun JsonObject.obj(name: String): JsonObject? = field(name)?.takeIf { it.isJsonObject }?.asJsonObject
    private fun JsonObject.arr(name: String): List<JsonElement> = field(name)?.takeIf { it.isJsonArray }?.asJsonArray?.toList() ?: emptyList()
}
