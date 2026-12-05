package io.github.aadithyakl.grokmap

import com.intellij.notification.NotificationGroupManager
import com.intellij.notification.NotificationType
import com.intellij.openapi.actionSystem.ActionUpdateThread
import com.intellij.openapi.actionSystem.AnAction
import com.intellij.openapi.actionSystem.AnActionEvent
import com.intellij.openapi.actionSystem.CommonDataKeys
import com.intellij.openapi.application.ApplicationManager
import com.intellij.openapi.ide.CopyPasteManager
import com.intellij.openapi.progress.ProgressIndicator
import com.intellij.openapi.progress.Task
import com.intellij.openapi.project.DumbAware
import com.intellij.openapi.project.Project
import com.intellij.openapi.ui.DialogWrapper
import com.intellij.ui.components.JBScrollPane
import com.intellij.ui.components.JBTextArea
import com.intellij.util.ui.JBUI
import java.awt.Dimension
import java.awt.datatransfer.StringSelection
import java.io.File
import javax.swing.Action
import javax.swing.JComponent

private fun notify(project: Project?, text: String, type: NotificationType = NotificationType.INFORMATION) {
    NotificationGroupManager.getInstance().getNotificationGroup("Grok-map").createNotification(text, type).notify(project)
}

/**
 * Writes the quiz brief for the current file. The brief is what a coding agent (Claude Code, Copilot,
 * Junie, ...) reads to quiz you; the plugin copies it so you can paste it into the agent's chat.
 */
class QuizFileAction : AnAction(), DumbAware {
    override fun getActionUpdateThread() = ActionUpdateThread.BGT

    override fun update(e: AnActionEvent) {
        val f = e.getData(CommonDataKeys.VIRTUAL_FILE)
        e.presentation.isEnabledAndVisible = e.project != null && f != null && f.isInLocalFileSystem
    }

    override fun actionPerformed(e: AnActionEvent) {
        val project = e.project ?: return
        val file = e.getData(CommonDataKeys.VIRTUAL_FILE) ?: return
        val path = File(file.path)
        val cwd = if (file.isDirectory) path else path.parentFile
        object : Task.Backgroundable(project, "Grok-map: writing the quiz brief", true) {
            override fun run(indicator: ProgressIndicator) {
                val result = runCatching { Cli.run(listOf("quiz", path.path), cwd, timeoutMs = 300_000) }
                ApplicationManager.getApplication().invokeLater({
                    result.onSuccess { BriefDialog(project, it).show() }
                        .onFailure { notify(project, it.message ?: "grokmap quiz failed", NotificationType.ERROR) }
                }, project.disposed)
            }
        }.queue()
    }
}

class BriefDialog(project: Project, private val brief: String) : DialogWrapper(project) {
    init {
        title = "Grok-Map Quiz Brief"
        setOKButtonText("Copy for My Coding Agent")
        init()
    }

    override fun createCenterPanel(): JComponent {
        val text = JBTextArea(brief).apply {
            isEditable = false
            lineWrap = true
            wrapStyleWord = true
            border = JBUI.Borders.empty(8)
        }
        return JBScrollPane(text).apply { preferredSize = Dimension(JBUI.scale(720), JBUI.scale(480)) }
    }

    override fun createActions(): Array<Action> = arrayOf(okAction, cancelAction)

    override fun doOKAction() {
        CopyPasteManager.getInstance().setContents(StringSelection(brief))
        super.doOKAction()
    }
}

class RefreshAction : AnAction(), DumbAware {
    override fun getActionUpdateThread() = ActionUpdateThread.BGT
    override fun update(e: AnActionEvent) { e.presentation.isEnabled = e.project != null }
    override fun actionPerformed(e: AnActionEvent) {
        e.project?.let { GrokmapGutter.get(it).refreshAll() }
    }
}

class ToggleGutterAction : AnAction(), DumbAware {
    override fun getActionUpdateThread() = ActionUpdateThread.BGT
    override fun update(e: AnActionEvent) {
        e.presentation.text = if (GrokmapSettings.get().gutter) "Hide Gutter Colors" else "Show Gutter Colors"
    }

    override fun actionPerformed(e: AnActionEvent) {
        val s = GrokmapSettings.get()
        s.gutter = !s.gutter
        ApplicationManager.getApplication().messageBus.syncPublisher(GrokmapTopics.SETTINGS).changed()
    }
}

/** Tells you once, at startup, when the CLI is missing or too old (the gutter is silent otherwise). */
class CliCheck : com.intellij.openapi.startup.ProjectActivity {
    override suspend fun execute(project: Project) {
        val base = project.basePath ?: return
        if (!File(base).isDirectory) return
        try {
            val v = Cli.run(listOf("--version"), File(base), timeoutMs = 30_000)
            if (!Cli.isNewEnough(v)) {
                notify(project, "Grok-map needs grokmap $MIN_CLI or newer (found ${v.trim()}). Run: pipx upgrade grokmap", NotificationType.WARNING)
            }
        } catch (e: CliMissingException) {
            notify(project, e.message ?: "grokmap not found", NotificationType.WARNING)
        } catch (_: Exception) {
            // a slow or broken environment: the tool window shows the error when it is opened
        }
    }
}
