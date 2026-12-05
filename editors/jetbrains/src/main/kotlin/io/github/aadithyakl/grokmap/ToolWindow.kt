package io.github.aadithyakl.grokmap

import com.intellij.openapi.actionSystem.ActionManager
import com.intellij.openapi.actionSystem.ActionUpdateThread
import com.intellij.openapi.actionSystem.AnAction
import com.intellij.openapi.actionSystem.AnActionEvent
import com.intellij.openapi.actionSystem.DefaultActionGroup
import com.intellij.openapi.application.ApplicationManager
import com.intellij.openapi.fileEditor.OpenFileDescriptor
import com.intellij.openapi.progress.ProgressIndicator
import com.intellij.openapi.progress.Task
import com.intellij.openapi.project.DumbAware
import com.intellij.openapi.project.Project
import com.intellij.openapi.vfs.LocalFileSystem
import com.intellij.openapi.wm.ToolWindow
import com.intellij.openapi.wm.ToolWindowFactory
import com.intellij.icons.AllIcons
import com.intellij.ui.ColoredListCellRenderer
import com.intellij.ui.SimpleTextAttributes
import com.intellij.ui.components.JBLabel
import com.intellij.ui.components.JBList
import com.intellij.ui.components.JBScrollPane
import com.intellij.ui.content.ContentFactory
import com.intellij.util.ui.JBUI
import java.awt.BorderLayout
import java.awt.event.KeyAdapter
import java.awt.event.KeyEvent
import java.awt.event.MouseAdapter
import java.awt.event.MouseEvent
import java.io.File
import javax.swing.DefaultListModel
import javax.swing.JList
import javax.swing.JPanel

class GrokmapToolWindowFactory : ToolWindowFactory, DumbAware {
    override fun createToolWindowContent(project: Project, toolWindow: ToolWindow) {
        val panel = GrokmapPanel(project)
        val content = ContentFactory.getInstance().createContent(panel, "", false)
        toolWindow.contentManager.addContent(content)
        panel.load()
    }
}

/** The repository's debt and its riskiest files; double-click (or Enter) opens one. */
class GrokmapPanel(private val project: Project) : JPanel(BorderLayout()) {
    private val header = JBLabel()
    private val model = DefaultListModel<FileRisk>()
    private val list = JBList(model)
    private var root: File? = null

    init {
        header.border = JBUI.Borders.empty(8)
        list.emptyText.text = "Loading…"
        list.cellRenderer = object : ColoredListCellRenderer<FileRisk>() {
            override fun customizeCellRenderer(l: JList<out FileRisk>, f: FileRisk, index: Int, selected: Boolean, focus: Boolean) {
                append(f.path)
                append("   ${f.unread} not verified · ${"%.0f".format(f.debtPct)}% debt", SimpleTextAttributes.GRAYED_ATTRIBUTES)
            }
        }
        list.addMouseListener(object : MouseAdapter() {
            override fun mouseClicked(e: MouseEvent) {
                if (e.clickCount == 2) openSelected()
            }
        })
        list.addKeyListener(object : KeyAdapter() {
            override fun keyPressed(e: KeyEvent) {
                if (e.keyCode == KeyEvent.VK_ENTER) openSelected()
            }
        })
        val refresh = object : AnAction("Refresh", "Scan the repository again", AllIcons.Actions.Refresh), DumbAware {
            override fun actionPerformed(e: AnActionEvent) = load()
            override fun getActionUpdateThread() = ActionUpdateThread.BGT
        }
        val toolbar = ActionManager.getInstance().createActionToolbar("GrokmapPanel", DefaultActionGroup(refresh), true)
        toolbar.targetComponent = this
        val top = JPanel(BorderLayout())
        top.add(toolbar.component, BorderLayout.EAST)
        top.add(header, BorderLayout.CENTER)
        add(top, BorderLayout.NORTH)
        add(JBScrollPane(list), BorderLayout.CENTER)
    }

    fun load() {
        val base = project.basePath ?: return
        list.emptyText.text = "Scanning…"
        object : Task.Backgroundable(project, "Grok-map: scanning the repository", true) {
            override fun run(indicator: ProgressIndicator) {
                val result = runCatching { Json.status(Cli.run(listOf("status", "--json"), File(base), timeoutMs = 600_000)) }
                ApplicationManager.getApplication().invokeLater({ show(File(base), result) }, project.disposed)
            }
        }.queue()
    }

    private fun show(base: File, result: Result<StatusData>) {
        model.clear()
        result.onFailure {
            header.text = "<html><b>Grok-map</b><br>${it.message?.replace("<", "&lt;") ?: "Scan failed"}</html>"
            list.emptyText.text = "Nothing to show"
            return
        }
        val s = result.getOrThrow()
        root = base
        val t = s.total
        header.text = if (t.ai == 0) {
            "<html><b>${s.repo}</b>: no AI-written code found.</html>"
        } else {
            "<html><b>${s.repo}</b>: comprehension debt <b>${"%.1f".format(t.debtPct)}%</b><br>" +
                "${t.ai} AI-written lines · ${t.understood} understood · ${t.unread} not verified</html>"
        }
        s.riskiest().forEach(model::addElement)
        list.emptyText.text = if (t.ai == 0) "Nothing to check" else "Every AI-written line is understood"
        // the gutter may be showing older data (a quiz was just recorded): repaint it too
        GrokmapGutter.get(project).refreshAll()
    }

    private fun openSelected() {
        val f = list.selectedValue ?: return
        val base = root ?: return
        // status paths are relative to the repository root, which can sit above the project folder
        val repoRoot = gitRoot(base) ?: base
        val vf = LocalFileSystem.getInstance().refreshAndFindFileByIoFile(File(repoRoot, f.path)) ?: return
        OpenFileDescriptor(project, vf).navigate(true)
    }

    private fun gitRoot(start: File): File? {
        var d: File? = start.absoluteFile
        while (d != null) {
            if (File(d, ".git").exists()) return d
            d = d.parentFile
        }
        return null
    }
}
