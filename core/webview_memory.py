"""Optional WinForms/WebView2 hints. All native callbacks run on the UI thread."""
import logging

log = logging.getLogger(__name__)


def follow_visibility(window, report=None):
    """Attach before webview.start. Keep JS state and pending operations intact."""
    def attach():
        form = window.native
        view = getattr(form, "webview", None)
        if view is None or not hasattr(view, "CoreWebView2InitializationCompleted"):
            return

        applied = None

        def update(*_):
            nonlocal applied
            try:
                hidden = not form.Visible or form.WindowState == type(form.WindowState).Minimized
                if hidden == applied:
                    return
                core = view.CoreWebView2
                if core is None or not hasattr(core, "MemoryUsageTargetLevel"):
                    return
                levels = type(core.MemoryUsageTargetLevel)
                target = levels.Low if hidden else levels.Normal
                if core.MemoryUsageTargetLevel != target:
                    core.MemoryUsageTargetLevel = target
                applied = hidden
                if report:
                    report(str(core.MemoryUsageTargetLevel))
            except Exception:
                log.debug("WebView2 memory hint unavailable", exc_info=True)

        view.CoreWebView2InitializationCompleted += update
        form.VisibleChanged += update
        form.Resize += update
        update()

    window.events.before_show += attach
