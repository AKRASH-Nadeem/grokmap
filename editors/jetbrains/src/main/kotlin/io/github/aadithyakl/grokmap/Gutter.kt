package io.github.aadithyakl.grokmap

import com.intellij.openapi.Disposable
import com.intellij.openapi.application.ApplicationManager
import com.intellij.openapi.components.Service
import com.intellij.openapi.editor.Document
import com.intellij.openapi.editor.Editor
import com.intellij.openapi.editor.EditorFactory
import com.intellij.openapi.editor.event.DocumentEvent
import com.intellij.openapi.editor.event.DocumentListener
import com.intellij.openapi.editor.event.EditorFactoryEvent
import com.intellij.openapi.editor.event.EditorFactoryListener
import com.intellij.openapi.editor.markup.ActiveGutterRenderer
import com.intellij.openapi.editor.markup.HighlighterLayer
import com.intellij.openapi.editor.markup.HighlighterTargetArea
import com.intellij.openapi.editor.markup.LineMarkerRendererEx
import com.intellij.openapi.editor.markup.RangeHighlighter
import com.intellij.openapi.fileEditor.FileDocumentManager
import com.intellij.openapi.project.Project
import com.intellij.openapi.startup.ProjectActivity
import com.intellij.openapi.util.Key
import com.intellij.openapi.vfs.VirtualFile
import com.intellij.ui.JBColor
import com.intellij.util.Alarm
import com.intellij.util.messages.Topic
import java.awt.Color
import java.awt.Graphics
import java.awt.Rectangle
import java.awt.event.MouseEvent
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicLong

fun interface SettingsListener {
    fun changed()
}

object GrokmapTopics {
    @JvmField
    val SETTINGS: Topic<SettingsListener> = Topic.create("Grok-map settings", SettingsListener::class.java)
}

object Colors {
    val UNREAD = JBColor(Color(0xD6453A), Color(0xE5675C))
    val PARTIAL = JBColor(Color(0xC98A0B), Color(0xE0A93A))
    val UNDERSTOOD = JBColor(Color(0x2E9D5B), Color(0x4CB87A))

    fun of(state: LineState): Color? = when (state) {
        LineState.HUMAN -> null
        LineState.UNDERSTOOD -> UNDERSTOOD
        LineState.FADING, LineState.SKIMMED -> PARTIAL
        LineState.UNREAD -> UNREAD
    }
}

/** A run of consecutive lines with the same state and commit: one gutter strip, one tooltip. */
data class Run(val first: Int, val last: Int, val info: LineInfo)

object Runs {
    fun of(lines: List<LineInfo>): List<Run> {
        val out = mutableListOf<Run>()
        for (l in lines.sortedBy { it.line }) {
            if (l.state == LineState.HUMAN) continue
            val prev = out.lastOrNull()
            if (prev != null && prev.last + 1 == l.line && prev.info.state == l.state && prev.info.sha == l.sha &&
                prev.info.understoodBy == l.understoodBy
            ) {
                out[out.lastIndex] = prev.copy(last = l.line)
            } else {
                out += Run(l.line, l.line, l)
            }
        }
        return out
    }

    fun tooltip(run: Run, data: FileData): String {
        val i = run.info
        val c = i.sha?.let { data.commits[it] }
        val parts = mutableListOf("<b>Grok-map</b> · ${esc(i.state.label)}")
        val who = i.agent ?: c?.agent
        if (c != null) {
            val by = listOfNotNull(c.author, c.date).joinToString(", ")
            parts += "Written${if (who != null) " with ${esc(who)}" else ""} in ${esc(i.sha!!.take(10))}" +
                (if (by.isNotEmpty()) " ($by)" else "") + (c.summary?.let { ": ${esc(it)}" } ?: "")
        }
        if (i.understoodBy.isNotEmpty()) parts += "Understood by ${esc(i.understoodBy.joinToString(", "))}"
        if (i.state != LineState.UNDERSTOOD) parts += "Pay it down: Tools > Grok-map > Quiz Me on This File"
        return "<html>" + parts.joinToString("<br>") + "</html>"
    }

    private fun esc(s: String) = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
}

private class StripRenderer(private val color: Color, private val tip: String) : ActiveGutterRenderer, LineMarkerRendererEx {
    override fun paint(editor: Editor, g: Graphics, r: Rectangle) {
        g.color = color
        g.fillRect(r.x, r.y, 3, r.height)
    }

    override fun getPosition(): LineMarkerRendererEx.Position = LineMarkerRendererEx.Position.LEFT
    override fun getTooltipText(): String = tip
    override fun canDoAction(e: MouseEvent): Boolean = false
    override fun doAction(editor: Editor, e: MouseEvent) {}
    override fun getAccessibleName(): String = "Grok-map"
}

/** Colors AI-written lines in every open editor, following unsaved edits (`grokmap lines --stdin`). */
@Service(Service.Level.PROJECT)
class GrokmapGutter(private val project: Project) : Disposable {
    private val alarm = Alarm(Alarm.ThreadToUse.POOLED_THREAD, this)
    private val generation = ConcurrentHashMap<Document, AtomicLong>()

    fun start() {
        val factory = EditorFactory.getInstance()
        factory.addEditorFactoryListener(object : EditorFactoryListener {
            override fun editorCreated(event: EditorFactoryEvent) {
                if (event.editor.project == project) schedule(event.editor.document, 0)
            }
        }, this)
        factory.eventMulticaster.addDocumentListener(object : DocumentListener {
            override fun documentChanged(event: DocumentEvent) {
                if (editorsFor(event.document).isNotEmpty()) schedule(event.document, 700)
            }
        }, this)
        ApplicationManager.getApplication().messageBus.connect(this)
            .subscribe(GrokmapTopics.SETTINGS, SettingsListener { refreshAll() })
        refreshAll()
    }

    fun refreshAll() {
        for (editor in EditorFactory.getInstance().allEditors) {
            if (editor.project == project) schedule(editor.document, 0)
        }
    }

    private fun editorsFor(doc: Document): List<Editor> =
        EditorFactory.getInstance().getEditors(doc, project).toList()

    private fun schedule(doc: Document, delayMs: Int) {
        val gen = generation.computeIfAbsent(doc) { AtomicLong() }.incrementAndGet()
        alarm.addRequest({ update(doc, gen) }, delayMs)
    }

    private fun update(doc: Document, gen: Long) {
        if (project.isDisposed) return
        val file: VirtualFile = FileDocumentManager.getInstance().getFile(doc) ?: return
        if (!file.isInLocalFileSystem || file.isDirectory) return
        if (!GrokmapSettings.get().gutter) {
            ApplicationManager.getApplication().invokeLater({ clear(doc) }, project.disposed)
            return
        }
        // an immutable snapshot: safe to read off the UI thread without a read action
        val text = doc.immutableCharSequence.toString()
        val path = File(file.path)
        val data = try {
            Json.fileData(Cli.run(listOf("lines", path.path, "--json", "--stdin"), path.parentFile, text))
        } catch (e: Exception) {
            null // not a git repository, CLI missing, or an untracked file: no colors
        }
        if (generation[doc]?.get() != gen) return // a newer edit is already on its way
        ApplicationManager.getApplication().invokeLater({ paint(doc, data) }, project.disposed)
    }

    private fun clear(doc: Document) {
        for (editor in editorsFor(doc)) {
            editor.getUserData(KEY)?.forEach { editor.markupModel.removeHighlighter(it) }
            editor.putUserData(KEY, null)
        }
    }

    private fun paint(doc: Document, data: FileData?) {
        clear(doc)
        if (data == null || !GrokmapSettings.get().gutter) return
        val runs = Runs.of(data.lines)
        for (editor in editorsFor(doc)) {
            if (editor.isDisposed) continue
            val added = mutableListOf<RangeHighlighter>()
            for (run in runs) {
                val color = Colors.of(run.info.state) ?: continue
                val first = run.first - 1
                val last = run.last - 1
                if (first < 0 || last >= doc.lineCount) continue
                val tip = Runs.tooltip(run, data)
                val h = editor.markupModel.addRangeHighlighter(
                    doc.getLineStartOffset(first),
                    doc.getLineEndOffset(last),
                    HighlighterLayer.ADDITIONAL_SYNTAX,
                    null,
                    HighlighterTargetArea.LINES_IN_RANGE,
                )
                h.lineMarkerRenderer = StripRenderer(color, tip)
                h.setErrorStripeMarkColor(color)
                h.errorStripeTooltip = tip
                h.isThinErrorStripeMark = true
                added += h
            }
            editor.putUserData(KEY, added)
        }
    }

    override fun dispose() {}

    companion object {
        private val KEY = Key.create<List<RangeHighlighter>>("grokmap.highlighters")

        fun get(project: Project): GrokmapGutter = project.getService(GrokmapGutter::class.java)
    }
}

class GrokmapStartup : ProjectActivity {
    override suspend fun execute(project: Project) {
        GrokmapGutter.get(project).start()
    }
}
