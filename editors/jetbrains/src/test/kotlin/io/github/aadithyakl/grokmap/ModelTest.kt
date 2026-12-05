package io.github.aadithyakl.grokmap

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

// lines.json and status.json are real CLI output for the demo repository (scripts/make_demo.py --with-ledger)
class ModelTest {
    private fun resource(name: String) = javaClass.getResource("/$name")!!.readText()

    @Test
    fun parsesLines() {
        val d = Json.fileData(resource("lines.json"))
        assertEquals("src/shopcart/payments/client.py", d.path)
        assertTrue(d.tracked && d.critical)
        assertEquals(64, d.summary!!.ai)
        assertEquals(33, d.lines.count { it.state == LineState.UNREAD })
        assertNotNull(d.commits[d.lines.first().sha])
    }

    @Test
    fun groupsLinesIntoRuns() {
        val d = Json.fileData(resource("lines.json"))
        val runs = Runs.of(d.lines)
        assertEquals(11, runs.size)
        assertEquals(Run(1, 5, d.lines.first { it.line == 1 }), runs[0])
        val tip = Runs.tooltip(runs.first { it.info.state == LineState.UNREAD }, d)
        assertTrue(tip, tip.contains("not verified by anyone") && tip.contains("claude"))
    }

    @Test
    fun parsesStatusAndRanksFiles() {
        val s = Json.status(resource("status.json"))
        assertEquals(38.6, s.total.debtPct, 0.001)
        assertEquals(listOf("src/shopcart/payments/client.py", "src/shopcart/reports.py"), s.riskiest(2).map { it.path })
    }

    @Test
    fun unknownFieldsAndStatesAreIgnored() {
        val d = Json.fileData("""{"path":"a.py","tracked":true,"new_field":[1],"lines":[{"line":1,"state":"someday"},{"line":2,"state":"unread"}]}""")
        assertEquals(listOf(2), d.lines.map { it.line })
        assertFalse(d.critical)
    }

    @Test
    fun parsesCommands() {
        val none: (String) -> Boolean = { false }
        assertEquals(listOf("grokmap"), Cli.parseCommand("  ", none))
        assertEquals(listOf("uvx", "grokmap"), Cli.parseCommand("uvx grokmap", none))
        assertEquals(listOf("C:\\Program Files\\grokmap.exe", "x"), Cli.parseCommand("\"C:\\Program Files\\grokmap.exe\" x", none))
        assertEquals(listOf("/opt/my tools/grokmap"), Cli.parseCommand("/opt/my tools/grokmap") { true })
    }

    @Test
    fun checksTheCliVersion() {
        assertTrue(Cli.isNewEnough("grokmap 0.8.0"))
        assertTrue(Cli.isNewEnough("grokmap 1.0.0\n"))
        assertFalse(Cli.isNewEnough("grokmap 0.7.4"))
        assertFalse(Cli.isNewEnough("not a version"))
    }
}
