package io.github.aadithyakl.grokmap;

import com.intellij.openapi.project.DumbAware;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.wm.ToolWindow;
import com.intellij.openapi.wm.ToolWindowFactory;
import com.intellij.ui.content.Content;
import com.intellij.ui.content.ContentFactory;
import org.jetbrains.annotations.NotNull;

/**
 * Java on purpose: a Kotlin class implementing ToolWindowFactory gets compiler-generated overrides of
 * its optional methods (isApplicable, getIcon, manage, ...), which the Plugin Verifier reports as uses
 * of deprecated and experimental API. A Java class only overrides what it declares.
 */
public final class GrokmapToolWindowFactory implements ToolWindowFactory, DumbAware {
    @Override
    public void createToolWindowContent(@NotNull Project project, @NotNull ToolWindow toolWindow) {
        GrokmapPanel panel = new GrokmapPanel(project);
        Content content = ContentFactory.getInstance().createContent(panel, "", false);
        toolWindow.getContentManager().addContent(content);
        panel.load();
    }
}
