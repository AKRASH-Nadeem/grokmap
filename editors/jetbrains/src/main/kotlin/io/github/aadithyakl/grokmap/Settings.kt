package io.github.aadithyakl.grokmap

import com.intellij.openapi.application.ApplicationManager
import com.intellij.openapi.components.PersistentStateComponent
import com.intellij.openapi.components.Service
import com.intellij.openapi.components.State
import com.intellij.openapi.components.Storage
import com.intellij.openapi.options.Configurable
import com.intellij.ui.components.JBCheckBox
import com.intellij.ui.components.JBTextField
import com.intellij.util.ui.FormBuilder
import javax.swing.JComponent
import javax.swing.JPanel

@Service(Service.Level.APP)
@State(name = "GrokmapSettings", storages = [Storage("grokmap.xml")])
class GrokmapSettings : PersistentStateComponent<GrokmapSettings.State> {
    class State {
        var command: String = "grokmap"
        var gutter: Boolean = true
    }

    private var state = State()

    var command: String
        get() = state.command.ifBlank { "grokmap" }
        set(value) { state.command = value }

    var gutter: Boolean
        get() = state.gutter
        set(value) { state.gutter = value }

    override fun getState(): State = state
    override fun loadState(s: State) { state = s }

    companion object {
        fun get(): GrokmapSettings = ApplicationManager.getApplication().getService(GrokmapSettings::class.java)
    }
}

class GrokmapConfigurable : Configurable {
    private val command = JBTextField()
    private val gutter = JBCheckBox("Color AI-written lines in the gutter")
    private var panel: JPanel? = null

    override fun getDisplayName() = "Grok-map"

    override fun createComponent(): JComponent {
        val p = FormBuilder.createFormBuilder()
            .addLabeledComponent("grokmap command:", command)
            .addTooltip("A path, or a command such as \"uvx grokmap\". Needs grokmap $MIN_CLI or newer.")
            .addComponent(gutter)
            .addComponentFillVertically(JPanel(), 0)
            .panel
        panel = p
        reset()
        return p
    }

    override fun isModified(): Boolean {
        val s = GrokmapSettings.get()
        return command.text.trim() != s.command || gutter.isSelected != s.gutter
    }

    override fun apply() {
        val s = GrokmapSettings.get()
        s.command = command.text.trim()
        s.gutter = gutter.isSelected
        ApplicationManager.getApplication().messageBus.syncPublisher(GrokmapTopics.SETTINGS).changed()
    }

    override fun reset() {
        val s = GrokmapSettings.get()
        command.text = s.command
        gutter.isSelected = s.gutter
    }

    override fun disposeUIResources() { panel = null }
}
